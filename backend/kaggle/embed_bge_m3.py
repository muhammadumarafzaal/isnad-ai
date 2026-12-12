"""Kaggle GPU job: embed every (hadith, language) unit with BAAI/bge-m3 (dense + sparse).

Pushed by isnad.index.kaggle_job; runs on a free Kaggle T4. Outputs in /kaggle/working:
  dense.npy        float16 [N, 1024], L2-normalised, row i == pid i
  sparse.jsonl     {"pid": i, "w": {token_id: weight}}
  meta.json        model + timing info
"""
import glob
import json

import subprocess
import sys
import time

subprocess.run([sys.executable, "-m", "pip", "install", "-q", "FlagEmbedding>=1.3"], check=True)

import numpy as np  # noqa: E402
from FlagEmbedding import BGEM3FlagModel  # noqa: E402

src = glob.glob("/kaggle/input/**/embed_input.jsonl", recursive=True)[0]
rows = [json.loads(line) for line in open(src, encoding="utf-8")]
rows.sort(key=lambda r: r["pid"])
assert [r["pid"] for r in rows] == list(range(len(rows))), "pids must be contiguous"
texts = [r["text"] for r in rows]
print(f"{len(texts)} texts from {src}", flush=True)

# Single GPU: the multi-GPU process pool breaks inside the Kaggle script runner.
model = BGEM3FlagModel("BAAI/bge-m3", use_fp16=True, devices="cuda:0")
t0 = time.time()
out = model.encode(texts, batch_size=64, max_length=1024, return_dense=True, return_sparse=True)
elapsed = time.time() - t0
print(f"encoded in {elapsed:.0f}s", flush=True)

np.save("/kaggle/working/dense.npy", np.asarray(out["dense_vecs"], dtype=np.float16))
with open("/kaggle/working/sparse.jsonl", "w") as f:
    for pid, w in enumerate(out["lexical_weights"]):
        f.write(json.dumps({"pid": pid, "w": {k: round(float(v), 4) for k, v in w.items()}}) + "\n")
json.dump({"model": "BAAI/bge-m3", "n": len(texts), "max_length": 1024, "seconds": elapsed},
          open("/kaggle/working/meta.json", "w"))
print("done", flush=True)
