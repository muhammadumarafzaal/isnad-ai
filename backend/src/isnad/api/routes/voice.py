"""Real-time voice agent over WebSocket.

Client -> server
  binary frame              one complete utterance (webm/opus or wav), cut by client-side VAD
  {"type":"config","lang":"en|ur|ar","thread_id":...}
  {"type":"interrupt"}      barge-in: user started speaking, stop current answer
Server -> client
  {"type":"transcript","text"}         what we heard
  {"type":"status","label"}            pipeline progress
  {"type":"token","text"}              streaming answer text (for captions)
  binary frame                         MP3 audio for one sentence (play in order)
  {"type":"answer","text","hadith"}    final grounded answer + cards
  {"type":"done","first_audio_ms"}     latency for the voice-turn metric
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid

import edge_tts
import httpx
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage

from isnad.api.deps import client_ip
from isnad.api.runtime import astream_graph
from isnad.api.security import ACCESS_COOKIE, decode_access_token, rate_limit
from isnad.config import get_settings
from isnad.ingest.download import BOOKS

log = logging.getLogger(__name__)
router = APIRouter(tags=["voice"])

VOICES = {"en": "en-US-AndrewMultilingualNeural", "ur": "ur-PK-AsadNeural", "ar": "ar-SA-HamedNeural",
          "roman_ur": "ur-PK-AsadNeural"}
MAX_AUDIO_BYTES = 4 * 1024 * 1024  # ~4 min of opus; protects STT quota
_SENTENCE_END = re.compile(r"(?<=[.!?؟۔])\s+")
_TAG = re.compile(r"\[\[([a-z]+):([0-9.]+)\]\]")
_MD = re.compile(r"[*_#`>]+")


def speakable(text: str) -> str:
    """[[bukhari:1]] -> 'Sahih al-Bukhari, hadith 1'; strip markdown."""
    text = _TAG.sub(lambda m: f"({BOOKS.get(m.group(1), m.group(1))}, hadith {m.group(2)})", text)
    return _MD.sub("", text).strip()


async def transcribe(audio: bytes, lang: str) -> str:
    s = get_settings()
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {s.groq_api_key}"},
            files={"file": ("utterance.wav", audio, "audio/wav") if audio[:4] == b"RIFF"
                   else ("utterance.webm", audio, "audio/webm")},
            data={"model": s.stt_model, "language": "ur" if lang == "roman_ur" else lang,
                  "response_format": "json", "temperature": "0"},
        )
        r.raise_for_status()
        return r.json().get("text", "").strip()


async def synthesize(text: str, lang: str) -> bytes:
    audio = bytearray()
    async for chunk in edge_tts.Communicate(text, VOICES.get(lang, VOICES["en"]), rate="+5%").stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
    return bytes(audio)


@router.websocket("/api/voice")
async def voice(ws: WebSocket):
    await ws.accept()
    claims = decode_access_token(ws.cookies.get(ACCESS_COOKIE, "")) if ws.cookies.get(ACCESS_COOKIE) else None
    user_id = claims["sub"] if claims else None
    who = f"u:{user_id}" if user_id else f"ip:{client_ip(ws)}"  # type: ignore[arg-type]
    state = {"lang": "en", "thread_id": str(uuid.uuid4())}
    current: asyncio.Task | None = None

    async def answer_turn(audio: bytes) -> None:
        t0 = time.perf_counter()
        first_audio_ms = None
        await ws.send_json({"type": "status", "label": "Listening..."})
        text = await transcribe(audio, state["lang"])
        if not text:
            await ws.send_json({"type": "done", "empty": True})
            return
        await ws.send_json({"type": "transcript", "text": text})
        config = {"configurable": {"thread_id": state["thread_id"], "user_id": user_id or "anonymous",
                                   "voice": True}, "run_name": "isnad-voice", "tags": ["voice"]}
        buffer, tts_queue = "", asyncio.Queue()

        async def speaker() -> None:  # synthesise sentences in order, stream audio as each is ready
            nonlocal first_audio_ms
            while (sentence := await tts_queue.get()) is not None:
                audio_bytes = await synthesize(sentence, state["lang"])
                if audio_bytes:
                    first_audio_ms = first_audio_ms or round((time.perf_counter() - t0) * 1000)
                    await ws.send_bytes(audio_bytes)

        speaker_task = asyncio.create_task(speaker())
        try:
            async for mode, chunk in astream_graph({"messages": [HumanMessage(text)]}, config):
                if mode == "messages":
                    msg, meta = chunk
                    if isinstance(msg, AIMessageChunk) and meta.get("langgraph_node") in ("generate", "respond_direct"):
                        await ws.send_json({"type": "token", "text": msg.text})
                    continue
                if mode == "error":
                    raise chunk
                for node, update in chunk.items():
                    if node == "grounding" and (update or {}).get("grounding_issue"):
                        buffer = ""  # discard the unsupported draft; the regenerated one follows
                    if node in ("finalize", "not_found", "respond_direct") and update:
                        final = next((m for m in update.get("messages", []) if isinstance(m, AIMessage)), None)
                        buffer = final.content if final else ""
                        await ws.send_json({"type": "answer", "text": buffer, "hadith": update.get("hadith", [])})
            # Speak only the validated final answer (citations already enforced), sentence by sentence.
            for sentence in _SENTENCE_END.split(speakable(buffer)):
                if sentence.strip():
                    await tts_queue.put(sentence)
        finally:
            await tts_queue.put(None)
            await speaker_task
        await ws.send_json({"type": "done", "first_audio_ms": first_audio_ms,
                            "total_ms": round((time.perf_counter() - t0) * 1000)})

    try:
        while True:
            msg = await ws.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            if msg.get("text"):
                data = json.loads(msg["text"])
                if data.get("type") == "config":
                    state["lang"] = data.get("lang") if data.get("lang") in VOICES else "en"
                    if tid := data.get("thread_id"):
                        state["thread_id"] = str(tid)[:36]
                elif data.get("type") == "interrupt" and current and not current.done():
                    current.cancel()
                continue
            audio = msg.get("bytes") or b""
            if not audio or len(audio) > MAX_AUDIO_BYTES:
                await ws.send_json({"type": "error", "message": "Audio missing or too long"})
                continue
            ok, _ = rate_limit(f"voice:{who}", 30 if user_id else 8, 3600)
            if not ok:
                await ws.send_json({"type": "error", "message": "Voice limit reached, please try later."})
                continue
            if current and not current.done():
                current.cancel()
            current = asyncio.create_task(answer_turn(audio))
    except WebSocketDisconnect:
        pass
    finally:
        if current and not current.done():
            current.cancel()
