"""Prepare and verify tokenizer-only context assets; never downloads model weights."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.request import urlopen

from src.axiom.context_budget import CACHE, MODEL_SPECS, verify_local_model_manifest


REPOSITORY = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = REPOSITORY / "artifacts" / "phase9g2" / "context_budget.json"


def sha256(path):
    hasher = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def download_tokenizer(model, spec):
    target = CACHE / "tokenizers" / spec["slug"] / "tokenizer.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file():
        observed = sha256(target)
        if observed == spec["tokenizer_sha256"]:
            return target
        raise RuntimeError(f"Existing tokenizer hash mismatch: {target}")
    url = (
        f"https://huggingface.co/{spec['tokenizer_repo']}/resolve/"
        f"{spec['tokenizer_revision']}/tokenizer.json"
    )
    temporary = target.with_suffix(".json.part")
    with urlopen(url, timeout=60) as response, temporary.open("wb") as output:
        while True:
            block = response.read(1024 * 1024)
            if not block:
                break
            output.write(block)
    if sha256(temporary) != spec["tokenizer_sha256"]:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"Pinned public tokenizer checksum mismatch for {model}.")
    temporary.replace(target)
    return target


def verify_template(model, spec):
    output = subprocess.run(
        ["ollama", "show", "--template", model], check=True, capture_output=True, text=True,
    ).stdout
    target = CACHE / "model_templates" / f"{spec['slug']}.txt"
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".txt.part")
    temporary.write_text(output, encoding="utf-8")
    observed = sha256(temporary)
    if observed != spec["template_sha256"]:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"The installed Ollama template for {model} has changed.")
    temporary.replace(target)
    return observed


def verify_tokenizer_against_gguf(model, spec):
    try:
        from gguf import GGUFReader
    except ImportError as error:
        vendor = CACHE / "vendor"
        if vendor.is_dir():
            sys.path.insert(0, str(vendor))
            try:
                from gguf import GGUFReader
            except ImportError:
                raise RuntimeError("Install requirements-phase9g2.lock for GGUF verification.") from error
        else:
            raise RuntimeError("Install requirements-phase9g2.lock for GGUF verification.") from error

    models_root = Path(os.environ.get("OLLAMA_MODELS", str(Path.home() / ".ollama" / "models")))
    model_name, tag = model.split(":", 1)
    manifest_name = "qwen2.5" if model_name == "qwen2.5" else model_name
    manifest = models_root / "manifests" / "registry.ollama.ai" / "library" / manifest_name / tag
    manifest_data = json.loads(manifest.read_text(encoding="utf-8"))
    layer = next(
        item for item in manifest_data["layers"]
        if item.get("mediaType") == "application/vnd.ollama.image.model"
    )
    blob_digest = layer["digest"].removeprefix("sha256:")
    if blob_digest != spec["gguf_sha256"]:
        raise RuntimeError(f"Installed model blob changed for {model}.")
    blob = models_root / "blobs" / f"sha256-{blob_digest}"
    if not blob.is_file() or sha256(blob) != spec["gguf_sha256"]:
        raise RuntimeError(f"Local GGUF blob checksum mismatch for {model}.")

    tokenizer_path = CACHE / "tokenizers" / spec["slug"] / "tokenizer.json"
    tokenizer_json = json.loads(tokenizer_path.read_text(encoding="utf-8"))
    vocab = {key: int(value) for key, value in tokenizer_json["model"]["vocab"].items()}
    vocab.update({
        item["content"]: int(item["id"])
        for item in tokenizer_json.get("added_tokens", ())
    })
    active = [None] * (max(vocab.values()) + 1)
    for token, token_id in vocab.items():
        active[token_id] = token

    reader = GGUFReader(str(blob))
    gguf_tokens = reader.fields["tokenizer.ggml.tokens"].contents()
    gguf_merges = reader.fields["tokenizer.ggml.merges"].contents()
    hf_merges = [
        " ".join(item) if isinstance(item, list) else item
        for item in tokenizer_json["model"]["merges"]
    ]
    vocab_mismatches = sum(
        1 for left, right in zip(active, gguf_tokens) if left != right
    )
    merge_mismatches = sum(
        1 for left, right in zip(hf_merges, gguf_merges) if left != right
    )
    bos = int(reader.fields["tokenizer.ggml.bos_token_id"].contents())
    eos = int(reader.fields["tokenizer.ggml.eos_token_id"].contents())
    pretokenizer = str(reader.fields["tokenizer.ggml.pre"].contents())
    if (len(active) > len(gguf_tokens) or len(hf_merges) != len(gguf_merges)
            or vocab_mismatches or merge_mismatches or pretokenizer != "qwen2"
            or bos != 151643 or eos != 151645):
        raise RuntimeError(f"Tokenizer definition does not match local GGUF for {model}.")
    return {
        "model": model,
        "ollama_digest": spec["ollama_digest"],
        "gguf_sha256": spec["gguf_sha256"],
        "tokenizer_repository": spec["tokenizer_repo"],
        "tokenizer_revision": spec["tokenizer_revision"],
        "tokenizer_sha256": spec["tokenizer_sha256"],
        "active_vocabulary_size": len(active),
        "gguf_vocabulary_size": len(gguf_tokens),
        "vocabulary_mismatches": vocab_mismatches,
        "hf_merge_count": len(hf_merges),
        "gguf_merge_count": len(gguf_merges),
        "merge_mismatches": merge_mismatches,
        "gguf_pretokenizer": pretokenizer,
        "bos_token_id": bos,
        "eos_token_id": eos,
        "template_sha256": spec["template_sha256"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    for model, spec in MODEL_SPECS.items():
        download_tokenizer(model, spec)
        verify_template(model, spec)

    with urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as response:
        tags = json.load(response)
    installed = {item["name"]: item["digest"] for item in tags.get("models", ())}
    verify_local_model_manifest(installed)
    model_reports = [
        verify_tokenizer_against_gguf(model, spec)
        for model, spec in MODEL_SPECS.items()
    ]
    report = {
        "contract": {
            "method": "exact Qwen tokenizer JSON with GGUF vocabulary/merge/pretokenizer cross-check; exact Ollama template hash; prompt_eval_count post-call guard",
            "target_input_tokens": 2500,
            "hard_input_ceiling_tokens": 5500,
            "output_reservations_by_stage": {
                "explorer": 768, "comparison": 768, "adjudicator": 512,
                "boundary_diagnostic": 512, "reconsideration_diagnostic": 768,
                "reader": 768,
            },
            "context_window_tokens": 8192,
            "provider_framing_reserve_tokens": 256,
            "schema_and_request_metadata_counted_separately": True,
            "inference_performed_by_this_preflight": False,
            "model_weights_downloaded": False,
        },
        "models": model_reports,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
