"""Tokenizer- and template-verified local inference budgets for Phase 9G.2."""
import hashlib
import json
from pathlib import Path
import sys
from urllib.request import urlopen

from src.discovery.model import Ollama


REPOSITORY = Path(__file__).resolve().parents[2]
CACHE = REPOSITORY / ".axiom" / "phase9g2"
INPUT_TARGET = 2500
INPUT_HARD_LIMIT = 5500
CONTEXT_TOKENS = 8192
SERVICE_RESERVE = 256
STAGE_OUTPUT_TOKENS = {
    "explorer": 768,
    "comparison": 768,
    "adjudicator": 512,
    "boundary_diagnostic": 512,
    "reconsideration_diagnostic": 768,
    "reader": 768,
}


MODEL_SPECS = {
    "qwen3:8b-q4_K_M": {
        "slug": "qwen3",
        "ollama_digest": "500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41",
        "gguf_sha256": "a3de86cd1c132c822487ededd47a324c50491393e6565cd14bafa40d0b8e686f",
        "tokenizer_repo": "Qwen/Qwen3-8B",
        "tokenizer_revision": "b968826d9c46dd6066d109eabc6255188de91218",
        "tokenizer_sha256": "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4",
        "template_sha256": "ae370d884f108d16e7cc8fd5259ebc5773a0afa6e078b11f4ed7e39a27e0dfc4",
        "think": False,
    },
    "qwen2.5:7b-instruct-q4_K_M": {
        "slug": "qwen25",
        "ollama_digest": "845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e",
        "gguf_sha256": "2bada8a7450677000f678be90653b85d364de7db25eb5ea54136ada5f3933730",
        "tokenizer_repo": "Qwen/Qwen2.5-7B-Instruct",
        "tokenizer_revision": "a09a35458c702b33eeacc393d103063234e8bc28",
        "tokenizer_sha256": "c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539",
        "template_sha256": "eb4402837c7829a690fa845de4d7f3fd842c2adee476d5341da8a46ea9255175",
        "think": None,
    },
}

_TOKENIZERS = {}


class ContextBudgetError(ValueError):
    """A model request cannot be shown to fit the approved context contract."""


def _sha256(path):
    hasher = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def _verified_tokenizer(model):
    try:
        spec = MODEL_SPECS[model]
    except KeyError:
        raise ContextBudgetError(f"No verified Phase 9G.2 model profile for {model!r}.") from None
    tokenizer_path = CACHE / "tokenizers" / spec["slug"] / "tokenizer.json"
    template_path = CACHE / "model_templates" / f"{spec['slug']}.txt"
    if not tokenizer_path.is_file() or _sha256(tokenizer_path) != spec["tokenizer_sha256"]:
        raise ContextBudgetError(f"The pinned tokenizer for {model} is unavailable or changed.")
    if not template_path.is_file() or _sha256(template_path) != spec["template_sha256"]:
        raise ContextBudgetError(f"The verified Ollama template for {model} is unavailable or changed.")
    if model not in _TOKENIZERS:
        try:
            from tokenizers import Tokenizer
        except ImportError as error:
            vendor = CACHE / "vendor"
            if vendor.is_dir():
                sys.path.insert(0, str(vendor))
                try:
                    from tokenizers import Tokenizer
                except ImportError:
                    raise ContextBudgetError(
                        "Install requirements-phase9g2.lock for exact token counting."
                    ) from error
            else:
                raise ContextBudgetError(
                    "Install requirements-phase9g2.lock for exact token counting."
                ) from error
        _TOKENIZERS[model] = Tokenizer.from_file(str(tokenizer_path))
    return _TOKENIZERS[model], spec


def _render_generate_prompt(model, prompt):
    # Both pinned /api/generate templates take the `.Prompt` branch, which
    # renders a user message followed by the assistant prefix. The Qwen3
    # `/no_think` marker exists only in its `.Messages` branch.
    return "<|im_start|>user\n" + prompt + "<|im_end|>\n<|im_start|>assistant\n"


def measure_request(model, prompt, schema, *, stage, temperature=0, seed=719):
    """Count the rendered prompt exactly and conservatively include provider framing."""
    if stage not in STAGE_OUTPUT_TOKENS:
        raise ContextBudgetError(f"Unknown output reservation stage {stage!r}.")
    tokenizer, spec = _verified_tokenizer(model)
    schema_json = json.dumps(schema, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    output_tokens = STAGE_OUTPUT_TOKENS[stage]
    request_metadata = {
        "model": model,
        "stream": False,
        "options": {
            "temperature": temperature, "seed": seed,
            "num_predict": output_tokens, "num_ctx": CONTEXT_TOKENS,
        },
    }
    if spec["think"] is not None:
        request_metadata["think"] = spec["think"]
    metadata_json = json.dumps(request_metadata, ensure_ascii=False, sort_keys=True,
                               separators=(",", ":"))
    framed_prompt = _render_generate_prompt(model, prompt)
    encode = lambda text: len(tokenizer.encode(text, add_special_tokens=False).ids)
    prompt_tokens = encode(prompt)
    rendered_tokens = encode(framed_prompt)
    schema_tokens = encode(schema_json)
    metadata_tokens = encode(metadata_json)
    bound = max(prompt_tokens, rendered_tokens) + schema_tokens + metadata_tokens + SERVICE_RESERVE
    if bound > INPUT_HARD_LIMIT:
        raise ContextBudgetError(
            f"Input bound {bound} exceeds the {INPUT_HARD_LIMIT}-token hard ceiling."
        )
    if bound + output_tokens > CONTEXT_TOKENS:
        raise ContextBudgetError("Input and output reservations exceed the verified 8,192-token context.")
    return {
        "model": model,
        "stage": stage,
        "tokenizer_sha256": spec["tokenizer_sha256"],
        "template_sha256": spec["template_sha256"],
        "prompt_tokens": prompt_tokens,
        "rendered_prompt_tokens": rendered_tokens,
        "schema_tokens": schema_tokens,
        "request_metadata_tokens": metadata_tokens,
        "service_reserve_tokens": SERVICE_RESERVE,
        "input_bound_tokens": bound,
        "input_target_tokens": INPUT_TARGET,
        "target_met": bound <= INPUT_TARGET,
        "input_hard_limit_tokens": INPUT_HARD_LIMIT,
        "output_reservation_tokens": output_tokens,
        "context_limit_tokens": CONTEXT_TOKENS,
        "schema_sha256": hashlib.sha256(schema_json.encode()).hexdigest(),
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
    }


class BudgetedLocalProvider:
    """A stage-routed wrapper over the existing loopback Ollama adapter."""

    def __init__(self, model, *, timeout=300):
        if model not in MODEL_SPECS:
            raise ContextBudgetError(f"No verified Phase 9G.2 model profile for {model!r}.")
        self.model = model
        self.timeout = timeout
        self.stage = "explorer"

    def for_stage(self, stage):
        if stage not in STAGE_OUTPUT_TOKENS:
            raise ContextBudgetError(f"Unknown output reservation stage {stage!r}.")
        provider = BudgetedLocalProvider(self.model, timeout=self.timeout)
        provider.stage = stage
        return provider

    def propose(self, prompt, schema):
        budget = measure_request(self.model, prompt, schema, stage=self.stage)
        verify_installed_model(self.model, timeout=self.timeout)
        output_budget = budget["output_reservation_tokens"]
        think = MODEL_SPECS[self.model]["think"]
        provider = Ollama(
            self.model, num_ctx=CONTEXT_TOKENS, num_predict=output_budget,
            temperature=0, seed=719, timeout=self.timeout, think=think,
        )
        call = provider.propose(prompt, schema)
        metadata = dict(call.provider_metadata or {})
        violations = []
        if call.done is not True:
            violations.append("provider_did_not_complete")
        if call.model_identity != self.model:
            violations.append("provider_model_identity_mismatch")
        if not isinstance(call.finish_reason, str) or not call.finish_reason.strip():
            violations.append("provider_termination_reason_missing")
        elif call.finish_reason.casefold() in {"length", "max_tokens", "token_limit"}:
            violations.append("provider_output_truncated")
        if not isinstance(call.input_tokens, int) or call.input_tokens <= 0:
            violations.append("provider_input_telemetry_missing")
        elif call.input_tokens > budget["input_bound_tokens"]:
            violations.append("actual_input_exceeded_preflight_bound")
        if not isinstance(call.output_tokens, int) or call.output_tokens <= 0:
            violations.append("provider_output_telemetry_missing")
        metadata["phase9g2_context_budget"] = budget
        metadata["phase9g2_guard_violations"] = violations
        call.provider_metadata = metadata
        return call


def verify_local_model_manifest(model_digests):
    """Check the already-installed local models; this never downloads or invokes one."""
    mismatches = {}
    for model, spec in MODEL_SPECS.items():
        if model_digests.get(model) != spec["ollama_digest"]:
            mismatches[model] = {
                "expected": spec["ollama_digest"],
                "observed": model_digests.get(model),
            }
    if mismatches:
        raise ContextBudgetError(f"Installed Ollama model digests do not match: {mismatches}")
    return {name: spec["ollama_digest"] for name, spec in MODEL_SPECS.items()}


def verify_installed_model(model, *, timeout=5):
    """Verify the exact already-installed Ollama model without invoking it."""
    if model not in MODEL_SPECS:
        raise ContextBudgetError(f"No verified Phase 9G.2 model profile for {model!r}.")
    try:
        with urlopen("http://127.0.0.1:11434/api/tags", timeout=timeout) as response:
            tags = json.load(response)
    except Exception as error:
        raise ContextBudgetError(
            f"Cannot verify the installed local Ollama model before inference: {type(error).__name__}."
        ) from error
    digests = {item["name"]: item["digest"] for item in tags.get("models", ())}
    expected = MODEL_SPECS[model]["ollama_digest"]
    if digests.get(model) != expected:
        raise ContextBudgetError(f"The installed local Ollama model changed for {model}.")
    return expected
