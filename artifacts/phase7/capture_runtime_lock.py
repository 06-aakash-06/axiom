"""Record exact Ollama weights and freeze the Stage A runtime lock."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MANIFEST = HERE / "stage-a-manifest.json"
LOCK = HERE / "stage-a-runtime-lock.json"


def request_json(path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    request = Request("http://127.0.0.1:11434" + path, data=data,
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    manifest = json.loads(MANIFEST.read_text())
    tags = {row["name"]: row for row in request_json("/api/tags")["models"]}
    models = []
    for name in manifest["candidate_ids"]:
        if name not in tags:
            raise SystemExit(f"Frozen candidate is missing locally: {name}")
        row = tags[name]
        details = request_json("/api/show", {"model": name})
        metadata = details.get("model_info", {})
        context = next((value for key, value in metadata.items() if key.endswith(".context_length")), None)
        models.append({
            "name": name,
            "digest": row["digest"],
            "size_bytes": row["size"],
            "modified_at": row.get("modified_at"),
            "format": row.get("details", {}).get("format"),
            "family": row.get("details", {}).get("family"),
            "families": row.get("details", {}).get("families"),
            "parameter_size": row.get("details", {}).get("parameter_size"),
            "quantization_level": row.get("details", {}).get("quantization_level"),
            "context_length": context,
            "architecture_context_metadata": {
                key: value for key, value in metadata.items() if key.endswith(".context_length")
            },
        })
    lock = {
        "locked_at": datetime.now(timezone.utc).isoformat(),
        "ollama_version": subprocess.run(["ollama", "--version"], check=True,
                                           capture_output=True, text=True).stdout.strip(),
        "manifest_sha256": digest(MANIFEST),
        "api_base": "http://127.0.0.1:11434",
        "inference_route": "Ollama loopback /api/generate; no external fallback",
        "models": models,
    }
    encoded = json.dumps(lock, ensure_ascii=False, indent=2) + "\n"
    LOCK.write_text(encoded)
    lock_hash = digest(LOCK)
    LOCK.with_suffix(".sha256").write_text(f"{lock_hash}  {LOCK.name}\n")
    MANIFEST.with_suffix(".sha256").write_text(f"{digest(MANIFEST)}  {MANIFEST.name}\n")
    (HERE / "stage-a-ground-truth.sha256").write_text(
        f"{digest(HERE / 'stage-a-ground-truth.json')}  stage-a-ground-truth.json\n")
    new_names = {
        "qwen3:8b-q4_K_M": "download-qwen3.log",
        "phi4-mini:3.8b-q4_K_M": "download-phi4-mini.time.log",
        "ministral-3:8b-instruct-2512-q4_K_M": "download-ministral-3.time.log",
        "gemma4:e2b-it-q4_K_M": "download-gemma4.time.log",
    }
    new_records = []
    by_name = {model["name"]: model for model in models}
    for name, timing_log in new_names.items():
        model = by_name[name]
        timing_path = HERE / timing_log
        text = timing_path.read_text(errors="replace") if timing_path.exists() else ""
        match = re.search(r"(?:^|\n)real\s+([0-9.]+)", text)
        new_records.append({
            "model": name, "digest": model["digest"], "size_bytes": model["size_bytes"],
            "quantization": model["quantization_level"], "context_length": model["context_length"],
            "official_registry": "https://ollama.com/library/" + name.split(":", 1)[0],
            "pull_log": timing_log.replace(".time.log", ".log"),
            "timing_log": timing_log if match else None,
            "pull_wall_seconds": float(match.group(1)) if match else None,
            "timing_note": ("Measured with /usr/bin/time -p." if match else
                            "Elapsed time was not captured; do not infer a duration."),
        })
    usage = shutil.disk_usage(ROOT)
    downloads = {
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "source": "official Ollama registry; explicit versioned model tags",
        "new_models": new_records,
        "new_model_bytes_total": sum(row["size_bytes"] for row in new_records),
        "storage_after_pulls_bytes": {"total": usage.total, "used": usage.used, "free": usage.free},
        "zero_cost": True,
        "payments_or_accounts": "none",
    }
    downloads_path = HERE / "downloads.json"
    downloads_path.write_text(json.dumps(downloads, ensure_ascii=False, indent=2) + "\n")
    (HERE / "downloads.sha256").write_text(f"{digest(downloads_path)}  downloads.json\n")
    print(f"locked {len(models)} local models; lock sha256={lock_hash}")


if __name__ == "__main__":
    main()
