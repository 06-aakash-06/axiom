"""Run paired local requests using identical saved prompts and schemas."""
import json
from pathlib import Path
from time import perf_counter
from urllib.request import Request, urlopen

ROOT = Path("artifacts/phase7a")
CASES = {"S07", "S09", "S11", "C12", "C13", "C15", "S01", "C01"}
SOURCES = {
    "llama3.2:3b": Path("artifacts/phase7/stage-d-runs/llama3.2_3b.jsonl"),
    "qwen2.5:7b-instruct-q4_K_M": ROOT / "qwen-baseline.jsonl",
}

with (ROOT / "budget.jsonl").open("x") as output:
    for model, source in SOURCES.items():
        for i, row in enumerate(map(json.loads, source.read_text().splitlines())):
            if row.get("case") not in CASES or row.get("record_type", "factual") != "factual":
                continue
            original = row["provider_calls"][0]
            for cap in ((180, 320) if i % 2 else (320, 180)):
                body = dict(model=model, prompt=original["prompt"], format=original["schema"],
                            stream=False, options=dict(seed=719, temperature=0, num_ctx=4096, num_predict=cap))
                started = perf_counter()
                with urlopen(Request("http://127.0.0.1:11434/api/generate",
                                     json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=180) as response:
                    completion = json.load(response)
                print(json.dumps(dict(model=model, case=row["case"], cap=cap, completion=completion,
                                      elapsed_s=perf_counter()-started)), file=output, flush=True)
