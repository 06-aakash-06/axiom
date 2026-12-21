"""Provider-neutral proposal interface and a loopback-only Ollama adapter."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from time import perf_counter
from typing import Protocol
from urllib.request import Request, urlopen

from src.discovery.ollama_endpoint import ollama_url
from src.discovery.fixtures import OUTPUT, TABLES, load, save

MODELS = ("llama3.2:3b", "qwen2.5:7b-instruct-q4_K_M")
TEMPORAL = ("difference", "relative", "current_denominator", "symmetric")
AGGREGATE = ("sum", "mean", "min", "max", "weighted_sum", "weighted_mean", "weighted_square")


@dataclass
class ModelCall:
    response: str
    input_tokens: int
    output_tokens: int
    elapsed_s: float
    billed_usd: float
    finish_reason: str | None = None
    done: bool | None = None
    thinking_tokens: int | None = None
    model_identity: str | None = None
    requested_output_tokens: int | None = None
    requested_context_tokens: int | None = None
    requested_thinking: bool | str | None = None
    provider_metadata: dict | None = None


class ProposalProvider(Protocol):
    def propose(self, prompt: str, schema: dict) -> ModelCall: ...


class Ollama:
    def __init__(self, model, *, num_ctx=4096, num_predict=180, temperature=0, seed=719,
                 timeout=180, think=None):
        self.model = model
        self.num_ctx = num_ctx
        self.num_predict = num_predict
        self.temperature = temperature
        self.seed = seed
        self.timeout = timeout
        if think is not None and not isinstance(think, (bool, str)):
            raise ValueError("Thinking configuration must be true, false, or a supported model string.")
        self.think = think

    def with_output_budget(self, num_predict):
        if type(num_predict) is not int or not 1 <= num_predict <= 2048:
            raise ValueError("Ollama output budget must be between 1 and 2048 tokens.")
        return Ollama(self.model, num_ctx=self.num_ctx, num_predict=num_predict,
                      temperature=self.temperature, seed=self.seed, timeout=self.timeout,
                      think=self.think)

    def request_bytes(self, prompt, schema):
        request_body = {
            "model": self.model, "prompt": prompt, "format": schema, "stream": False,
            "options": {"temperature": self.temperature, "seed": self.seed,
                        "num_predict": self.num_predict, "num_ctx": self.num_ctx},
        }
        if self.think is not None:
            request_body["think"] = self.think
        if schema is None:
            del request_body["format"]
        return json.dumps(request_body).encode()

    def propose(self, prompt, schema):
        start = perf_counter()
        body = self.request_bytes(prompt, schema)
        request = Request(ollama_url("/api/generate"), data=body,
                          headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=self.timeout) as response:
            status = response.status
            result = json.load(response)
        metadata = {key: result.get(key) for key in (
            "model", "created_at", "done_reason", "total_duration", "load_duration",
            "prompt_eval_duration", "eval_duration", "prompt_eval_count", "eval_count",
        ) if key in result}
        metadata.update(http_status=status, request_sha256=sha256(body).hexdigest())
        return ModelCall(
            result["response"], result.get("prompt_eval_count", 0),
            result.get("eval_count", 0), perf_counter() - start, 0.0,
            finish_reason=result.get("done_reason"), done=result.get("done"),
            thinking_tokens=result.get("thinking_eval_count"),
            model_identity=result.get("model", self.model),
            requested_output_tokens=self.num_predict,
            requested_context_tokens=self.num_ctx,
            requested_thinking=self.think,
            provider_metadata=metadata,
        )


def local_discovery_provider(model, *, timeout=120):
    """Use the frozen discovery settings and disable Qwen3 thinking explicitly."""
    if not isinstance(model, str) or not model.strip():
        raise ValueError("An installed local model name is required.")
    think = False if model.split(":", 1)[0].casefold() == "qwen3" else None
    return Ollama(model, num_ctx=8192, num_predict=768, temperature=0,
                  seed=719, timeout=timeout, think=think)


def anonymous_examples(task):
    cases = list(load(task, "dev"))
    # Common, frozen ordinal schedule with only discovery operands and labels.
    examples = [cases[i * (len(cases) // 6)] for i in range(6)]
    if task.endswith("temporal"):
        return [{"x": c.x, "z_lag": c.history, "y": c.y} for c in examples]
    return [{"rows_x_w": [[round(x, 6), round(w, 12)] for x, w in c.children], "y": c.y}
            for c in examples]


def context(task, with_examples):
    temporal = task.endswith("temporal")
    modes = TEMPORAL if temporal else AGGREGATE
    props = {"mode": {"type": "string", "enum": list(modes)}}
    if temporal:
        props.update({"lag": {"type": "integer", "enum": [1, 2, 3, 4, 6, 9, 12]},
                      "scale": {"type": "integer", "enum": [1, 50, 100, 200]}})
        definitions = ("Predict y from x and z_lag, selecting a lag k. Each mode times scale: "
                       "difference=x-z; relative=(x-z)/z; current_denominator=(x-z)/x; "
                       "symmetric=(x-z)/(x+z). z means z_lag[k].")
    else:
        definitions = ("Predict y from rows of pairs x,w. Modes sum, mean, min, max apply to x only. "
                       "weighted_sum is sum(x*w), weighted_mean is sum(x*w)/sum(w), "
                       "weighted_square is sum(x*w*w)/sum(w*w).")
    schema = {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    prompt = ("Anonymous numeric relationship. " + definitions +
              " Return one parsimonious candidate in the required JSON format."
              + (" Discovery examples only: " + json.dumps(anonymous_examples(task), separators=(",", ":"))
                 if with_examples else " No observations are supplied. Choose a prior hypothesis."))
    return prompt, schema


def collect():
    from src.discovery.fixtures import verify
    verify()
    folder = OUTPUT / "model_calls"
    names = ("llama3.2_3b", "qwen2.5_7b_q4_K_M")
    for model, label in zip(MODELS, names, strict=True):
        provider: ProposalProvider = Ollama(model)
        for task in TABLES:
            for condition in ("prior_only", "examples_once"):
                path = folder / f"{label}.{task}.{condition}.json"
                if path.exists():
                    continue
                prompt, schema = context(task, condition == "examples_once")
                record = {"model": model, "task": task, "condition": condition, "prompt": prompt, "schema": schema}
                try:
                    record["call"] = asdict(provider.propose(prompt, schema))
                    record["proposal"] = json.loads(record["call"]["response"])
                except (OSError, ValueError) as error:
                    record["error"] = str(error)
                save(path, record)
                print(path.name, record.get("proposal", record.get("error")), flush=True)
