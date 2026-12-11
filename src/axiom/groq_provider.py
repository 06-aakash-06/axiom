"""Bounded, no-retry GroqCloud adapter for the existing ProposalProvider contract."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from time import perf_counter

from src.discovery.model import ModelCall


MODEL_ID = "openai/gpt-oss-120b"
API_URL = "https://api.groq.com/openai/v1/chat/completions"
CONTEXT_LIMIT_TOKENS = 131_072
INPUT_UPPER_BOUND_TOKENS = 5_500
FREE_TOKENS_PER_MINUTE = 8_000
FRAMING_RESERVE_TOKENS = 256
MIN_INFERENCE_INTERVAL_SECONDS = 60
TEMPERATURE = 0
SEED = 719
REASONING_EFFORT = "medium"

STAGE_COMPLETION_TOKENS = {
    "explorer": 768,
    "comparison": 768,
    "adjudicator": 512,
    "boundary_diagnostic": 512,
    "reconsideration_diagnostic": 768,
    "reader": 768,
}

_DROPPED_PROVIDER_CONSTRAINTS = frozenset({
    "description", "title", "default", "format", "pattern", "minLength", "maxLength",
    "minItems", "maxItems", "minimum", "maximum", "exclusiveMinimum",
    "exclusiveMaximum", "multipleOf",
})
_SUPPORTED_SCHEMA_KEYS = frozenset({
    "type", "properties", "required", "additionalProperties", "items", "enum",
    "anyOf", "oneOf",
})


class GroqProviderError(RuntimeError):
    """A bounded Groq request failed without exposing credentials or response bodies."""


class GroqHTTPError(GroqProviderError):
    def __init__(self, status_code):
        self.status_code = status_code
        if status_code == 429:
            reason = "free-tier quota or rate limit reached"
        else:
            reason = f"HTTP {status_code}"
        super().__init__(f"GroqCloud request failed: {reason}.")


def curl_exchange(url, api_key, *, method="GET", body=None, timeout=20):
    """Make one curl request; keep credentials on stdin and never retry."""
    executable = shutil.which("curl")
    if not executable:
        raise GroqProviderError("Native curl is unavailable in this process.")
    if method not in {"GET", "POST"} or (method == "POST") != (body is not None):
        raise ValueError("Groq curl exchange requires a GET or a body-bearing POST.")
    if not isinstance(api_key, str) or not api_key or any(c in api_key for c in "\r\n"):
        raise GroqProviderError("Groq API credential is unavailable or malformed.")
    safe_key = api_key.replace("\\", "\\\\").replace('"', '\\"')
    config = (
        f'header = "Authorization: Bearer {safe_key}"\n'
        'header = "Accept: application/json"\n'
        + ('header = "Content-Type: application/json"\n' if method == "POST" else "")
    )
    marker = "AXIOM_GROQ_HTTP_STATUS:"
    args = [
        executable, "--silent", "--show-error", "--include", "--max-time", str(timeout),
        "--write-out", f"\\n{marker}%{{http_code}}\\n", "--config", "-", "--url", url,
    ]
    if method == "POST":
        args.extend(["--data-binary", body])
    try:
        completed = subprocess.run(
            args, input=config.encode("utf-8"), capture_output=True,
            timeout=timeout + 5, check=False,
        )
    except subprocess.TimeoutExpired:
        raise GroqProviderError("GroqCloud curl request timed out.") from None
    except OSError:
        raise GroqProviderError("GroqCloud curl process could not be started.") from None
    if completed.returncode != 0:
        raise GroqProviderError(f"GroqCloud curl transport failed (exit {completed.returncode}).")

    raw = completed.stdout
    marker_bytes = f"\n{marker}".encode("ascii")
    marker_index = raw.rfind(marker_bytes)
    if marker_index < 0:
        raise GroqProviderError("GroqCloud curl response lacked an HTTP status receipt.")
    status_start = marker_index + len(marker_bytes)
    status_end = raw.find(b"\n", status_start)
    if status_end < 0:
        raise GroqProviderError("GroqCloud curl response had a malformed status receipt.")
    try:
        status = int(raw[status_start:status_end].strip())
    except ValueError:
        raise GroqProviderError("GroqCloud curl response had a malformed status receipt.") from None

    response = raw[:marker_index]
    separator = response.find(b"\r\n\r\n")
    separator_width = 4
    if separator < 0:
        separator = response.find(b"\n\n")
        separator_width = 2
    if separator < 0:
        raise GroqProviderError("GroqCloud curl response lacked HTTP headers.")
    header_block = response[:separator].splitlines()
    headers = {}
    for line in header_block[1:]:
        if b":" not in line:
            continue
        name, value = line.split(b":", 1)
        headers[name.decode("ascii", errors="ignore").strip().casefold()] = (
            value.decode("utf-8", errors="replace").strip()
        )
    return status, headers, response[separator + separator_width:]


def _canonical_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _allows_null(schema):
    value_type = schema.get("type")
    if value_type == "null" or isinstance(value_type, list) and "null" in value_type:
        return True
    return any(_allows_null(branch) for branch in schema.get("anyOf", ()))


def _enum_values(schema):
    values = schema.get("enum")
    return set(values) if isinstance(values, list) else None


def _provably_disjoint(branches):
    """Allow oneOf -> anyOf only when every branch pair has a disjoint enum tag."""
    for left_index, left in enumerate(branches):
        left_properties = left.get("properties", {})
        left_required = set(left.get("required", ()))
        for right in branches[left_index + 1:]:
            right_properties = right.get("properties", {})
            right_required = set(right.get("required", ()))
            disjoint = False
            for name in left_properties.keys() & right_properties.keys():
                # A missing discriminator may satisfy both branches even when their
                # non-null enum values differ. Require it in both branches.
                if name not in left_required or name not in right_required:
                    continue
                left_values = _enum_values(left_properties[name])
                right_values = _enum_values(right_properties[name])
                if left_values is not None and right_values is not None and not left_values & right_values:
                    disjoint = True
                    break
            if not disjoint:
                return False
    return True


def compile_groq_strict_schema(schema):
    """Compile the established validator schema into Groq's documented strict subset.

    Unsupported length/range/pattern keywords are omitted only from constrained decoding.
    The unchanged semantic validator still enforces every original bound after generation.
    Optional properties become required nullable wire fields and are removed only during
    response-format normalization before that same validator runs.
    """
    report = {"omitted_constraints": {}, "optional_fields_as_null": 0,
              "disjoint_oneof_as_anyof": 0}

    def compile_node(node, path):
        if not isinstance(node, dict):
            raise ValueError(f"Unsupported schema node at {path!r}.")
        unknown = set(node) - _SUPPORTED_SCHEMA_KEYS - _DROPPED_PROVIDER_CONSTRAINTS
        if unknown:
            raise ValueError(f"Groq strict schema has unsupported keys at {path!r}.")
        for key in set(node) & _DROPPED_PROVIDER_CONSTRAINTS:
            report["omitted_constraints"][key] = report["omitted_constraints"].get(key, 0) + 1

        union_key = "oneOf" if "oneOf" in node else "anyOf" if "anyOf" in node else None
        if "oneOf" in node and "anyOf" in node:
            raise ValueError(f"Mixed oneOf and anyOf are unsupported at {path!r}.")
        if union_key:
            branches = node[union_key]
            if not isinstance(branches, list) or not branches:
                raise ValueError(f"Empty schema union at {path!r}.")
            if union_key == "oneOf" and not _provably_disjoint(branches):
                raise ValueError(f"oneOf branches are not provably disjoint at {path!r}.")
            compiled = [compile_node(branch, path + (union_key, index))
                        for index, branch in enumerate(branches)]
            compiled = [branch for branch in compiled if branch is not None]
            if not compiled:
                return None
            if union_key == "oneOf":
                report["disjoint_oneof_as_anyof"] += 1
            return compiled[0] if len(compiled) == 1 else {"anyOf": compiled}

        if "enum" in node and (not isinstance(node["enum"], list) or not node["enum"]):
            # An empty enum is unsatisfiable. Parent unions discard it without changing meaning.
            return None

        result = {}
        if "type" in node:
            value_type = node["type"]
            if not (isinstance(value_type, str) or
                    isinstance(value_type, list) and value_type and
                    all(isinstance(item, str) for item in value_type)):
                raise ValueError(f"Invalid schema type at {path!r}.")
            result["type"] = value_type
        if "enum" in node:
            result["enum"] = node["enum"]
        if "items" in node:
            result["items"] = compile_node(node["items"], path + ("items",))
            if result["items"] is None:
                return None
        if "properties" in node:
            properties = node["properties"]
            if not isinstance(properties, dict):
                raise ValueError(f"Invalid object properties at {path!r}.")
            original_required = node.get("required", [])
            if not isinstance(original_required, list) or not all(
                    isinstance(item, str) for item in original_required):
                raise ValueError(f"Invalid required fields at {path!r}.")
            required = list(original_required)
            if len(set(required)) != len(required) or set(required) - set(properties):
                raise ValueError(f"Invalid required fields at {path!r}.")
            compiled_properties = {}
            for name, child in properties.items():
                compiled_child = compile_node(child, path + ("properties", name))
                if compiled_child is None:
                    raise ValueError(f"Property schema is unsatisfiable at {path + (name,)!r}.")
                if name not in required:
                    if _allows_null(child):
                        raise ValueError(
                            f"Optional nullable field cannot be normalized safely at {path + (name,)!r}."
                        )
                    compiled_child = {"anyOf": [compiled_child, {"type": "null"}]}
                    required.append(name)
                    report["optional_fields_as_null"] += 1
                compiled_properties[name] = compiled_child
            if node.get("additionalProperties") is not False:
                raise ValueError(f"Strict objects must be closed at {path!r}.")
            result["type"] = "object"
            result["properties"] = compiled_properties
            result["required"] = required
            result["additionalProperties"] = False
        elif node.get("type") == "object":
            if node.get("additionalProperties") is not False:
                raise ValueError(f"Strict objects must be closed at {path!r}.")
            result["properties"] = {}
            result["required"] = []
            result["additionalProperties"] = False
        return result

    compiled = compile_node(schema, ())
    if compiled is None:
        raise ValueError("The root schema is unsatisfiable.")
    return compiled, report


def _matches_schema(value, schema):
    if "oneOf" in schema:
        return sum(_matches_schema(value, branch) for branch in schema["oneOf"]) == 1
    if "anyOf" in schema:
        return any(_matches_schema(value, branch) for branch in schema["anyOf"])
    if "enum" in schema and value not in schema["enum"]:
        return False
    value_type = schema.get("type")
    accepted_types = value_type if isinstance(value_type, list) else [value_type]
    if value_type is not None:
        matches_type = any((kind == "null" and value is None)
                           or (kind == "object" and isinstance(value, dict))
                           or (kind == "array" and isinstance(value, list))
                           or (kind == "string" and isinstance(value, str))
                           or (kind == "integer" and type(value) is int)
                           or (kind == "number" and type(value) in (int, float))
                           or (kind == "boolean" and type(value) is bool)
                           for kind in accepted_types)
        if not matches_type:
            return False
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        required = set(schema.get("required", ()))
        if not required.issubset(value):
            return False
        if schema.get("additionalProperties") is False and set(value) - set(properties):
            return False
        for name, item in value.items():
            if name not in properties:
                continue
            if item is None and name not in required:
                continue
            if not _matches_schema(item, properties[name]):
                return False
    if isinstance(value, list) and "items" in schema:
        if not all(_matches_schema(item, schema["items"]) for item in value):
            return False
    return True


def normalize_strict_response(value, original_schema):
    """Remove wire-only nulls for optional fields; leave all substantive values untouched."""
    for union_key in ("oneOf", "anyOf"):
        if union_key not in original_schema:
            continue
        matches = [branch for branch in original_schema[union_key]
                   if _matches_schema(value, branch)]
        if union_key == "oneOf" and len(matches) != 1 or not matches:
            raise ValueError("Strict response does not select one original schema branch.")
        normalized = [normalize_strict_response(value, branch) for branch in matches]
        if any(item != normalized[0] for item in normalized[1:]):
            raise ValueError("Strict response has ambiguous original schema branches.")
        return normalized[0]
    if isinstance(value, dict):
        properties = original_schema.get("properties", {})
        required = set(original_schema.get("required", ()))
        result = {}
        for name, item in value.items():
            if name in properties and name not in required and item is None:
                continue
            result[name] = (normalize_strict_response(item, properties[name])
                            if name in properties else item)
        return result
    if isinstance(value, list) and "items" in original_schema:
        return [normalize_strict_response(item, original_schema["items"]) for item in value]
    return value


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}.")
        result[key] = value
    return result


def build_request_body(prompt, schema, *, stage):
    """Build and budget the complete sanitized JSON body before any network operation."""
    if stage not in STAGE_COMPLETION_TOKENS:
        raise ValueError(f"Unknown Groq output-budget stage {stage!r}.")
    if not isinstance(prompt, str) or not prompt:
        raise ValueError("A nonempty frozen prompt is required.")
    compiled_schema, schema_report = compile_groq_strict_schema(schema)
    schema_name = re.sub(r"[^a-z0-9_]", "_", stage.casefold())[:64]
    body = {
        "model": MODEL_ID,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": TEMPERATURE,
        "seed": SEED,
        "reasoning_effort": REASONING_EFFORT,
        "include_reasoning": False,
        "max_completion_tokens": STAGE_COMPLETION_TOKENS[stage],
        "stream": False,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": schema_name,
                "strict": True,
                "schema": compiled_schema,
            },
        },
    }
    serialized = _canonical_json(body)
    body_bytes = len(serialized.encode("utf-8"))
    input_upper = body_bytes + FRAMING_RESERVE_TOKENS
    completion = body["max_completion_tokens"]
    if input_upper > INPUT_UPPER_BOUND_TOKENS:
        raise ValueError("Serialized request exceeds the frozen input upper-bound budget.")
    if input_upper + completion > FREE_TOKENS_PER_MINUTE:
        raise ValueError("Input and reasoning-inclusive completion reservation exceeds free TPM.")
    if input_upper + completion > CONTEXT_LIMIT_TOKENS:
        raise ValueError("Input and completion reservation exceeds the model context window.")
    budget = {
        "serialized_body_utf8_bytes": body_bytes,
        "framing_reserve_tokens": FRAMING_RESERVE_TOKENS,
        "input_token_upper_bound": input_upper,
        "input_hard_limit_tokens": INPUT_UPPER_BOUND_TOKENS,
        "completion_token_limit_including_reasoning": completion,
        "reasoning_effort": REASONING_EFFORT,
        "free_tokens_per_minute_limit": FREE_TOKENS_PER_MINUTE,
        "model_context_limit_tokens": CONTEXT_LIMIT_TOKENS,
        "total_reserved_tokens": input_upper + completion,
    }
    return body, budget, schema_report


class GroqCloudProvider:
    """Synchronous, single-attempt GroqCloud provider compatible with ProposalProvider."""

    def __init__(self, model=MODEL_ID, *, timeout=90, stage="explorer"):
        if model != MODEL_ID:
            raise ValueError("This bounded evaluation pins exactly openai/gpt-oss-120b.")
        if not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ValueError("Groq timeout must be positive.")
        if stage not in STAGE_COMPLETION_TOKENS:
            raise ValueError(f"Unknown Groq output-budget stage {stage!r}.")
        self.model = model
        self.timeout = timeout
        self.stage = stage

    def for_stage(self, stage):
        return GroqCloudProvider(self.model, timeout=self.timeout, stage=stage)

    def propose(self, prompt, schema):
        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise GroqProviderError("GROQ_API_KEY is unavailable to this process.")
        body, budget, schema_report = build_request_body(prompt, schema, stage=self.stage)
        serialized = _canonical_json(body).encode("utf-8")
        start = perf_counter()
        status, response_headers, raw_body = curl_exchange(
            API_URL, api_key, method="POST", body=serialized.decode("utf-8"),
            timeout=self.timeout,
        )
        elapsed = perf_counter() - start
        if not 200 <= status < 300:
            # Deliberately do not read, log, or persist the provider's error body.
            raise GroqHTTPError(status)
        try:
            payload = json.loads(raw_body)
        except (TypeError, json.JSONDecodeError):
            raise GroqProviderError("GroqCloud returned a non-JSON completion response.") from None
        choices = payload.get("choices")
        if not isinstance(choices, list) or len(choices) != 1:
            raise GroqProviderError("GroqCloud returned an unexpected choice count.")
        choice = choices[0]
        message = choice.get("message") or {}
        raw_content = message.get("content")
        response_text = raw_content if isinstance(raw_content, str) else ""
        try:
            parsed = json.loads(response_text, object_pairs_hook=_unique_pairs)
            normalized = normalize_strict_response(parsed, schema)
            response_text = _canonical_json(normalized)
        except (TypeError, ValueError, json.JSONDecodeError):
            # Keep the exact model text for the unchanged semantic validator to reject.
            pass

        usage = payload.get("usage") or {}
        completion_details = usage.get("completion_tokens_details") or {}
        reasoning_tokens = completion_details.get("reasoning_tokens")
        safe_headers = {
            name: response_headers.get(name)
            for name in (
                "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests",
                "x-ratelimit-reset-requests", "x-ratelimit-limit-tokens",
                "x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens",
            ) if response_headers.get(name) is not None
        }
        metadata = {
            "provider": "groqcloud",
            "request_sha256": hashlib.sha256(serialized).hexdigest(),
            "response_body_sha256": hashlib.sha256(raw_body).hexdigest(),
            "raw_response_text_sha256": hashlib.sha256(
                (raw_content or "").encode("utf-8")
            ).hexdigest(),
            "normalized_response_sha256": hashlib.sha256(
                response_text.encode("utf-8")
            ).hexdigest(),
            "request_id": payload.get("id"),
            "system_fingerprint": payload.get("system_fingerprint"),
            "service_tier": payload.get("service_tier"),
            "reasoning_effort": REASONING_EFFORT,
            "reasoning_tokens": reasoning_tokens,
            "refusal": bool(message.get("refusal")),
            "rate_limit_headers": safe_headers,
            "context_budget": budget,
            "strict_schema_compile": schema_report,
            "http_status": status,
        }
        model_identity = payload.get("model")
        return ModelCall(
            response=response_text,
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            elapsed_s=elapsed,
            billed_usd=0.0,
            finish_reason=choice.get("finish_reason"),
            done=True,
            thinking_tokens=reasoning_tokens,
            model_identity=model_identity,
            requested_output_tokens=budget["completion_token_limit_including_reasoning"],
            requested_context_tokens=CONTEXT_LIMIT_TOKENS,
            requested_thinking=REASONING_EFFORT,
            provider_metadata=metadata,
        )
