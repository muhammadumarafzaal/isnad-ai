"""Load bge-m3 dense + sparse vectors (from the Kaggle job) into a Qdrant hybrid collection.

Usage: uv run python -m isnad.index.qdrant_load [--recreate]
Reads data/processed/kaggle_job/output/{dense.npy,sparse.jsonl} and embed_input.jsonl.
"""
from __future__ import annotations

import argparse
import json

import numpy as np
from qdrant_client import QdrantClient, models
from rich.progress import track

from isnad.config import get_settings
from isnad.index.prepare import EMBED_DIR
from isnad.ingest.build import OUT_DIR

COLLECTION = "hadith_units"
JOB_OUT = OUT_DIR / "kaggle_job" / "output"
BATCH = 512


def client() -> QdrantClient:
    s = get_settings()
    return QdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key, timeout=120)


def ensure_collection(qc: QdrantClient, recreate: bool) -> None:
    if qc.collection_exists(COLLECTION):
        if not recreate:
            return
        qc.delete_collection(COLLECTION)
    qc.create_collection(
        COLLECTION,
        vectors_config={"dense": models.VectorParams(size=1024, distance=models.Distance.COSINE)},
        sparse_vectors_config={"sparse": models.SparseVectorParams()},
        # int8 quantisation: ~4x less RAM, rescoring keeps accuracy (fits Qdrant Cloud free tier)
        quantization_config=models.ScalarQuantization(
            scalar=models.ScalarQuantizationConfig(type=models.ScalarType.INT8, always_ram=True)
        ),
    )
    for field in ("hadith_id", "lang", "book", "grade"):
        qc.create_payload_index(COLLECTION, field, models.PayloadSchemaType.KEYWORD)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--recreate", action="store_true")
    args = ap.parse_args()

    hadith = {}
    for line in (OUT_DIR / "hadith.jsonl").open(encoding="utf-8"):
        r = json.loads(line)
        hadith[r["id"]] = {"book": r["book"], "grade": r["grade"], "chapter_id": r["chapter_id"],
                           "narrator": r["companion"]}
    units = [json.loads(line) for line in (EMBED_DIR / "embed_input.jsonl").open(encoding="utf-8")]
    dense = np.load(JOB_OUT / "dense.npy").astype(np.float32)
    sparse = [json.loads(line)["w"] for line in (JOB_OUT / "sparse.jsonl").open()]
    assert len(units) == len(dense) == len(sparse), (len(units), len(dense), len(sparse))

    qc = client()
    ensure_collection(qc, args.recreate)
    for i in track(range(0, len(units), BATCH), description="Upserting to Qdrant"):
        points = []
        for u in units[i : i + BATCH]:
            pid, w = u["pid"], sparse[u["pid"]]
            points.append(
                models.PointStruct(
                    id=pid,
                    vector={
                        "dense": dense[pid].tolist(),
                        "sparse": models.SparseVector(indices=[int(k) for k in w], values=list(w.values())),
                    },
                    payload={"hadith_id": u["hadith_id"], "lang": u["lang"], **hadith[u["hadith_id"]]},
                )
            )
        qc.upsert(COLLECTION, points, wait=False)
    print(qc.get_collection(COLLECTION).points_count, "points in", COLLECTION)


if __name__ == "__main__":
    main()
