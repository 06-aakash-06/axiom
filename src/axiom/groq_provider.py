"""Bounded, no-retry GroqCloud adapter for the existing ProposalProvider contract."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from threading import Lock
from time import perf_counter, sleep

from src.discovery.model import ModelCall


MODEL_ID = "openai/gpt-oss-120b"
SUPPORTED_MODELS = frozenset({
    MODEL_ID,
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
})
API_URL = "https://api.groq.com/openai/v1/chat/completions"
CONTEXT_LIMIT_TOKENS = 131_072
FREE_TOKENS_PER_MINUTE = 8_000
TPM_SAFETY_RESERVE_TOKENS = 256
# Selection/evidence have smaller completion reservations than the semantic verdict.
# This is the largest allowed input bound; build_request_body tightens it by stage.
INPUT_UPPER_BOUND_TOKENS = 6_848
FRAMING_RESERVE_TOKENS = 256
MIN_INFERENCE_INTERVAL_SECONDS = 60
TEMPERATURE = 0
SEED = 719
REASONING_EFFORT = "medium"
_INFERENCE_REQUEST_LOCK = Lock()
_LAST_INFERENCE_FINISHED = None
_LAST_RATE_LIMIT_HEADERS = {}
_RESET_PART_RE = re.compile(r"^(?:(\d+(?:\.\d+)?)h)?(?:(\d+(?:\.\d+)?)m)?(?:(\d+(?:\.\d+)?)s)?$")

STAGE_COMPLETION_TOKENS = {
    "explorer": 768,
    "comparison": 768,
    "adjudicator": 512,
    "boundary_diagnostic": 512,
    "reconsideration_diagnostic": 768,
    "reader": 768,
    "compiler_selection": 896,
    "compiler_evidence": 1_024,
    "compiler_verdict": 2_048,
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

    def __init__(self, message, diagnostics=None):
        self.diagnostics = diagnostics or {}
        self.status_code = self.diagnostics.get("http_status")
        self.elapsed_s = self.diagnostics.get("elapsed_s")
        super().__init__(message)


class GroqHTTPError(GroqProviderError):
    def __init__(self, status_code, diagnostics=None):
        diagnostics = dict(diagnostics or {})
        diagnostics.setdefault("http_status", status_code)
        diagnostics.setdefault("http_outcome", "received_non_2xx")
        if status_code == 429:
            reason = "free-tier quota or rate limit reached"
        else:
            reason = f"HTTP {status_code}"
        super().__init__(f"GroqCloud request failed: {reason}.", diagnostics)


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
    offset = 0
    while offset < len(response):
        separator = response.find(b"\r\n\r\n", offset)
        separator_width = 4
        if separator < 0:
            separator = response.find(b"\n\n", offset)
            separator_width = 2
        if separator < 0:
            raise GroqProviderError("GroqCloud curl response lacked complete HTTP headers.")
        header_block = response[offset:separator].splitlines()
        status_line = header_block[0] if header_block else b""
        match = re.match(rb"^HTTP/\S+\s+(\d{3})(?:\s|$)", status_line)
        if not match:
            raise GroqProviderError("GroqCloud curl response had malformed HTTP headers.")
        block_status = int(match.group(1))
        headers = {}
        for line in header_block[1:]:
            if b":" not in line:
                continue
            name, value = line.split(b":", 1)
            headers[name.decode("ascii", errors="ignore").strip().casefold()] = (
                value.decode("utf-8", errors="replace").strip()
            )
        body_start = separator + separator_width
        next_block = response[body_start:]
        next_is_header = re.match(rb"^HTTP/\S+\s+\d{3}(?:\s|$)", next_block) is not None
        if next_is_header:
            offset = body_start
            continue
        if block_status != status:
            raise GroqProviderError("GroqCloud curl final status did not match its HTTP headers.")
        return status, headers, next_block
    raise GroqProviderError("GroqCloud curl response had no final HTTP response block.")


_SAFE_RESPONSE_HEADERS = frozenset({
    "content-type", "x-request-id", "x-groq-request-id", "request-id",
    "retry-after", "server", "cf-ray",
    "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests",
    "x-ratelimit-reset-requests", "x-ratelimit-limit-tokens",
    "x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens",
})
_SAFE_RATE_LIMIT_HEADERS = frozenset(name for name in _SAFE_RESPONSE_HEADERS
                                     if name.startswith("x-ratelimit-") or name == "retry-after")


def _safe_header_subset(headers):
    result = {}
    for name in _SAFE_RESPONSE_HEADERS:
        value = headers.get(name)
        if value is None:
            continue
        cleaned = re.sub(r"[\x00-\x1f\x7f]+", " ", str(value)).strip()
        if cleaned:
            result[name] = cleaned[:200]
    return result


def _reset_seconds(value):
    """Parse the compact duration strings returned in Groq reset headers."""
    if not isinstance(value, str):
        return None
    match = _RESET_PART_RE.fullmatch(value.strip().casefold())
    if not match or not any(match.groups()):
        return None
    hours, minutes, seconds = (float(part or 0) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def _remaining_int(headers, name):
    try:
        return int(headers.get(name))
    except (TypeError, ValueError):
        return None


def _request_echoed(message, request_texts):
    normalized_message = " ".join(message.casefold().split())
    message_words = re.findall(r"[\w-]+", normalized_message)
    message_words_set = set(message_words)
    for request_text in request_texts:
        if not isinstance(request_text, str) or not request_text:
            continue
        normalized_request = " ".join(request_text.casefold().split())
        if normalized_request in normalized_message:
            return True
        words = re.findall(r"[\w-]+", normalized_request)
        if len(words) >= 6 and any(
                all(word in message_words_set for word in words[index:index + 6])
                and " ".join(words[index:index + 6]) in normalized_message
                for index in range(len(words) - 5)):
            return True
    return False


def _safe_error_text(value, *, api_key, request_texts, max_length=320):
    if not isinstance(value, str):
        return None
    cleaned = value
    if api_key:
        cleaned = cleaned.replace(api_key, "[credential redacted]")
    cleaned = re.sub(r"(?i)\bBearer\s+[^\s,;]+", "Bearer [credential redacted]", cleaned)
    cleaned = re.sub(r"\bgsk_[A-Za-z0-9_-]{8,}\b", "[credential redacted]", cleaned)
    cleaned = re.sub(r"/(?:Users|home|private|tmp)/[^\s\"']+", "[path redacted]", cleaned)
    cleaned = re.sub(r"[\x00-\x1f\x7f]+", " ", cleaned)
    cleaned = " ".join(cleaned.split())
    if _request_echoed(cleaned, request_texts):
        return "[provider error message redacted because it echoed request content]"
    return cleaned[:max_length]


def _error_diagnostics(status, headers, raw_body, elapsed_s, *, api_key, request_texts):
    safe_headers = _safe_header_subset(headers)
    request_id = next((safe_headers[name] for name in
                       ("x-groq-request-id", "x-request-id", "request-id", "cf-ray")
                       if safe_headers.get(name)), None)
    digest = hashlib.sha256(raw_body).hexdigest()
    try:
        payload = json.loads(raw_body)
    except (TypeError, json.JSONDecodeError):
        error = None
        parse_status = "malformed_json"
    else:
        error = payload.get("error") if isinstance(payload, dict) else None
        parse_status = "error_object" if isinstance(error, dict) else "json_without_error_object"
    error = error if isinstance(error, dict) else {}
    return {
        "http_status": status,
        "http_outcome": "received_non_2xx",
        "provider_error_type": _safe_error_text(error.get("type"), api_key=api_key,
                                                 request_texts=request_texts, max_length=80),
        "provider_error_code": _safe_error_text(error.get("code"), api_key=api_key,
                                                 request_texts=request_texts, max_length=80),
        "provider_error_param": _safe_error_text(error.get("param"), api_key=api_key,
                                                  request_texts=request_texts, max_length=100),
        "sanitized_error_message": _safe_error_text(error.get("message"), api_key=api_key,
                                                     request_texts=request_texts),
        "error_body_parse_status": parse_status,
        "error_body_sha256": digest,
        "request_id": request_id,
        "content_type": safe_headers.get("content-type"),
        "safe_rate_limit_headers": {name: value for name, value in safe_headers.items()
                                    if name in _SAFE_RATE_LIMIT_HEADERS},
        "safe_response_headers": safe_headers,
        "elapsed_s": round(elapsed_s, 4),
    }


def _successful_http_diagnostics(status, headers, raw_body, elapsed_s, payload=None):
    """Keep only outcome, usage and shape metadata when a 2xx envelope is unusable."""
    payload = payload if isinstance(payload, dict) else {}
    choices = payload.get("choices")
    choice = choices[0] if isinstance(choices, list) and choices else {}
    choice = choice if isinstance(choice, dict) else {}
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    completion = usage.get("completion_tokens_details")
    completion = completion if isinstance(completion, dict) else {}
    keys = sorted(str(key) for key in payload)[:32]
    headers = _safe_header_subset(headers)
    return {
        "http_status": status,
        "http_outcome": "received_2xx",
        "model_identity": payload.get("model") if isinstance(payload.get("model"), str) else None,
        "finish_reason": choice.get("finish_reason") if isinstance(choice.get("finish_reason"), str) else None,
        "input_tokens": usage.get("prompt_tokens") if type(usage.get("prompt_tokens")) is int else None,
        "output_tokens": usage.get("completion_tokens") if type(usage.get("completion_tokens")) is int else None,
        "reasoning_tokens": completion.get("reasoning_tokens")
        if type(completion.get("reasoning_tokens")) is int else None,
        "elapsed_s": round(elapsed_s, 4),
        "response_body_sha256": hashlib.sha256(raw_body).hexdigest(),
        "response_body_bytes": len(raw_body),
        "response_shape": {
            "top_level_type": type(payload).__name__ if payload else "non_object_or_empty",
            "top_level_keys": keys,
            "choice_count": len(choices) if isinstance(choices, list) else None,
            "first_choice_type": type(choices[0]).__name__ if isinstance(choices, list) and choices else None,
        },
        "safe_response_headers": headers,
        "request_id": next((headers[name] for name in
                             ("x-groq-request-id", "x-request-id", "request-id", "cf-ray")
                             if headers.get(name)), None),
    }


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


def _contains_null_type(node):
    if isinstance(node, dict):
        value_type = node.get("type")
        if value_type == "null" or isinstance(value_type, list) and "null" in value_type:
            return True
        return any(_contains_null_type(value) for value in node.values())
    if isinstance(node, list):
        return any(_contains_null_type(value) for value in node)
    return False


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
    envelope_reason = None
    if compiled.get("type") != "object":
        envelope_reason = "groq strict json schema requires an object at the root"
    elif _contains_null_type(compiled):
        envelope_reason = "keep null-only wire types below the root object"
    if envelope_reason:
        compiled = {
            "type": "object",
            "properties": {"result": compiled},
            "required": ["result"],
            "additionalProperties": False,
        }
        report["root_schema_enveloped"] = True
        report["root_schema_envelope_reason"] = envelope_reason
    else:
        report["root_schema_enveloped"] = False
        report["root_schema_envelope_reason"] = None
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
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            return False
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            return False
    if type(value) in (int, float):
        if "minimum" in schema and value < schema["minimum"]:
            return False
        if "maximum" in schema and value > schema["maximum"]:
            return False
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            return False
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            return False
        if "multipleOf" in schema and value % schema["multipleOf"] != 0:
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
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            return False
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            return False
        if schema.get("uniqueItems") is True:
            try:
                if len({json.dumps(item, sort_keys=True, separators=(",", ":"))
                        for item in value}) != len(value):
                    return False
            except (TypeError, ValueError):
                return False
        if "items" in schema and not all(_matches_schema(item, schema["items"]) for item in value):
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


def build_request_body(prompt, schema, *, stage, response_mode="strict_schema", model=MODEL_ID):
    """Build and budget a response before any network operation."""
    if model not in SUPPORTED_MODELS:
        raise ValueError(f"Unsupported Groq model {model!r}.")
    if stage not in STAGE_COMPLETION_TOKENS:
        raise ValueError(f"Unknown Groq output-budget stage {stage!r}.")
    if not isinstance(prompt, str) or not prompt:
        raise ValueError("A nonempty frozen prompt is required.")
    if response_mode not in {"strict_schema", "json_object"}:
        raise ValueError("Choose strict_schema or json_object response mode.")
    if response_mode == "strict_schema":
        compiled_schema, schema_report = compile_groq_strict_schema(schema)
    else:
        if not isinstance(schema, dict):
            raise ValueError("The JSON Object Mode application schema must be an object.")
        compiled_schema = None
        schema_report = {"response_mode": response_mode,
                         "application_validation_required": True}
    schema_name = re.sub(r"[^a-z0-9_]", "_", stage.casefold())[:64]
    if response_mode == "json_object":
        prompt += (
            "\nReturn exactly one JSON object matching this application action schema. "
            "JSON Object Mode checks JSON syntax only.\nApplication action schema: "
            + _canonical_json(schema)
        )
        response_format = {"type": "json_object"}
    else:
        response_format = {
            "type": "json_schema",
            "json_schema": {
                "name": schema_name,
                "strict": True,
                "schema": compiled_schema,
            },
        }
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": TEMPERATURE,
        "seed": SEED,
        "reasoning_effort": REASONING_EFFORT,
        "include_reasoning": False,
        "max_completion_tokens": STAGE_COMPLETION_TOKENS[stage],
        "stream": False,
        "response_format": response_format,
    }
    serialized = _canonical_json(body)
    body_bytes = len(serialized.encode("utf-8"))
    input_upper = body_bytes + FRAMING_RESERVE_TOKENS
    completion = body["max_completion_tokens"]
    stage_input_limit = min(
        INPUT_UPPER_BOUND_TOKENS,
        FREE_TOKENS_PER_MINUTE - completion - TPM_SAFETY_RESERVE_TOKENS,
        CONTEXT_LIMIT_TOKENS - completion,
    )
    if input_upper > stage_input_limit:
        raise ValueError("Serialized request exceeds the frozen input upper-bound budget.")
    if input_upper + completion + TPM_SAFETY_RESERVE_TOKENS > FREE_TOKENS_PER_MINUTE:
        raise ValueError("Input and reasoning-inclusive completion reservation exceeds free TPM.")
    if input_upper + completion > CONTEXT_LIMIT_TOKENS:
        raise ValueError("Input and completion reservation exceeds the model context window.")
    budget = {
        "serialized_body_utf8_bytes": body_bytes,
        "framing_reserve_tokens": FRAMING_RESERVE_TOKENS,
        "input_token_upper_bound": input_upper,
        "input_hard_limit_tokens": stage_input_limit,
        "tpm_safety_reserve_tokens": TPM_SAFETY_RESERVE_TOKENS,
        "completion_token_limit_including_reasoning": completion,
        "reasoning_effort": REASONING_EFFORT,
        "free_tokens_per_minute_limit": FREE_TOKENS_PER_MINUTE,
        "model_context_limit_tokens": CONTEXT_LIMIT_TOKENS,
        "total_reserved_tokens": input_upper + completion + TPM_SAFETY_RESERVE_TOKENS,
    }
    return body, budget, schema_report


class GroqCloudProvider:
    """Synchronous, single-attempt GroqCloud provider compatible with ProposalProvider."""

    def __init__(self, model=MODEL_ID, *, timeout=90, stage="explorer",
                 response_mode="strict_schema", min_interval_seconds=0,
                 quota_aware=False, fallback_interval_seconds=60):
        if model not in SUPPORTED_MODELS:
            raise ValueError(f"Unsupported Groq model {model!r}.")
        if not isinstance(timeout, (int, float)) or timeout <= 0:
            raise ValueError("Groq timeout must be positive.")
        if stage not in STAGE_COMPLETION_TOKENS:
            raise ValueError(f"Unknown Groq output-budget stage {stage!r}.")
        if response_mode not in {"strict_schema", "json_object"}:
            raise ValueError("Choose strict_schema or json_object response mode.")
        if not isinstance(min_interval_seconds, (int, float)) or min_interval_seconds < 0:
            raise ValueError("Minimum inference spacing must be nonnegative.")
        if type(quota_aware) is not bool:
            raise ValueError("Quota-aware pacing must be a boolean.")
        if not isinstance(fallback_interval_seconds, (int, float)) or fallback_interval_seconds < 0:
            raise ValueError("Quota pacing fallback must be nonnegative.")
        self.model = model
        self.timeout = timeout
        self.stage = stage
        self.response_mode = response_mode
        self.min_interval_seconds = float(min_interval_seconds)
        self.quota_aware = quota_aware
        self.fallback_interval_seconds = float(fallback_interval_seconds)

    def for_stage(self, stage):
        return GroqCloudProvider(self.model, timeout=self.timeout, stage=stage,
                                 response_mode=self.response_mode,
                                 min_interval_seconds=self.min_interval_seconds,
                                 quota_aware=self.quota_aware,
                                 fallback_interval_seconds=self.fallback_interval_seconds)

    def propose(self, prompt, schema):
        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise GroqProviderError("GROQ_API_KEY is unavailable to this process.")
        body, budget, schema_report = build_request_body(
            prompt, schema, stage=self.stage, response_mode=self.response_mode,
            model=self.model,
        )
        serialized = _canonical_json(body).encode("utf-8")
        global _LAST_INFERENCE_FINISHED, _LAST_RATE_LIMIT_HEADERS
        with _INFERENCE_REQUEST_LOCK:
            now = perf_counter()
            elapsed_since_last = (now - _LAST_INFERENCE_FINISHED
                                  if _LAST_INFERENCE_FINISHED is not None else None)
            wait_seconds = 0.0
            if elapsed_since_last is not None and self.min_interval_seconds:
                wait_seconds = max(wait_seconds, self.min_interval_seconds - elapsed_since_last)
            if self.quota_aware and elapsed_since_last is not None:
                headers = _LAST_RATE_LIMIT_HEADERS
                remaining_tokens = _remaining_int(headers, "x-ratelimit-remaining-tokens")
                remaining_requests = _remaining_int(headers, "x-ratelimit-remaining-requests")
                needs_token_reset = (
                    remaining_tokens is not None and remaining_tokens < budget["total_reserved_tokens"]
                )
                needs_request_reset = remaining_requests is not None and remaining_requests <= 0
                has_quota_signal = remaining_tokens is not None or remaining_requests is not None
                if needs_token_reset:
                    reset = _reset_seconds(headers.get("x-ratelimit-reset-tokens"))
                    delay = reset if reset is not None else self.fallback_interval_seconds
                    wait_seconds = max(wait_seconds, delay - elapsed_since_last)
                if needs_request_reset:
                    reset = _reset_seconds(headers.get("x-ratelimit-reset-requests"))
                    delay = reset if reset is not None else self.fallback_interval_seconds
                    wait_seconds = max(wait_seconds, delay - elapsed_since_last)
                if not has_quota_signal:
                    wait_seconds = max(wait_seconds, self.fallback_interval_seconds - elapsed_since_last)
            if wait_seconds >= self.timeout:
                raise GroqProviderError("Groq quota will not reset within the request deadline.", {
                    "http_outcome": "quota_wait_exceeds_deadline",
                    "model_identity": self.model,
                    "safe_rate_limit_headers": dict(_LAST_RATE_LIMIT_HEADERS),
                })
            if wait_seconds > 0:
                sleep(wait_seconds)
            start = perf_counter()
            response_headers = {}
            try:
                status, response_headers, raw_body = curl_exchange(
                    API_URL, api_key, method="POST", body=serialized.decode("utf-8"),
                    timeout=self.timeout - wait_seconds,
                )
            except GroqProviderError as error:
                diagnostics = dict(getattr(error, "diagnostics", {}) or {})
                diagnostics.update({
                    "http_status": None,
                    "http_outcome": "no_http_response",
                    "model_identity": self.model,
                    "elapsed_s": round(perf_counter() - start, 4),
                })
                raise GroqProviderError(str(error), diagnostics) from None
            finally:
                _LAST_INFERENCE_FINISHED = perf_counter()
                safe_headers = _safe_header_subset(response_headers)
                _LAST_RATE_LIMIT_HEADERS = {
                    name: value for name, value in safe_headers.items()
                    if name in _SAFE_RATE_LIMIT_HEADERS
                }
            elapsed = _LAST_INFERENCE_FINISHED - start
        if not 200 <= status < 300:
            # Parse locally into an allowlisted summary; never retain the unrestricted body.
            request_texts = [item.get("content", "") for item in body.get("messages", ())]
            diagnostics = _error_diagnostics(
                status, response_headers, raw_body, elapsed,
                api_key=api_key, request_texts=request_texts,
            )
            raise GroqHTTPError(status, diagnostics)
        try:
            payload = json.loads(raw_body)
        except (TypeError, json.JSONDecodeError):
            diagnostics = _successful_http_diagnostics(status, response_headers, raw_body, elapsed)
            diagnostics["response_shape"]["json_parse"] = "failed"
            raise GroqProviderError("GroqCloud returned a non-JSON completion response.", diagnostics) from None
        if not isinstance(payload, dict):
            diagnostics = _successful_http_diagnostics(
                status, response_headers, raw_body, elapsed,
            )
            diagnostics["response_shape"]["top_level_type"] = type(payload).__name__
            raise GroqProviderError("GroqCloud returned a non-object completion envelope.", diagnostics)
        choices = payload.get("choices")
        if not isinstance(choices, list) or len(choices) != 1:
            diagnostics = _successful_http_diagnostics(
                status, response_headers, raw_body, elapsed, payload,
            )
            diagnostics["response_shape"]["required_choice_count"] = 1
            raise GroqProviderError("GroqCloud returned an unexpected choice count.", diagnostics)
        choice = choices[0]
        if not isinstance(choice, dict):
            diagnostics = _successful_http_diagnostics(
                status, response_headers, raw_body, elapsed, payload,
            )
            diagnostics["response_shape"]["first_choice_type"] = type(choice).__name__
            raise GroqProviderError("GroqCloud returned a malformed completion choice.", diagnostics)
        message = choice.get("message") or {}
        if not isinstance(message, dict):
            diagnostics = _successful_http_diagnostics(
                status, response_headers, raw_body, elapsed, payload,
            )
            diagnostics["response_shape"]["message_type"] = type(message).__name__
            raise GroqProviderError("GroqCloud returned a malformed completion message.", diagnostics)
        raw_content = message.get("content")
        response_text = raw_content if isinstance(raw_content, str) else ""
        try:
            parsed = json.loads(response_text, object_pairs_hook=_unique_pairs)
            if self.response_mode == "strict_schema" and schema_report.get("root_schema_enveloped"):
                if not isinstance(parsed, dict) or set(parsed) != {"result"}:
                    raise ValueError("Strict root envelope has an unexpected shape.")
                parsed = parsed["result"]
            if self.response_mode == "strict_schema":
                normalized = normalize_strict_response(parsed, schema)
                response_text = _canonical_json(normalized)
        except (TypeError, ValueError, json.JSONDecodeError):
            # Keep the exact model text for the unchanged semantic validator to reject.
            pass

        usage = payload.get("usage") or {}
        completion_details = usage.get("completion_tokens_details") or {}
        reasoning_tokens = completion_details.get("reasoning_tokens")
        safe_response_headers = _safe_header_subset(response_headers)
        safe_headers = {name: value for name, value in safe_response_headers.items()
                        if name in _SAFE_RATE_LIMIT_HEADERS}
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
            "request_id": next((safe_response_headers[name] for name in
                                 ("x-groq-request-id", "x-request-id", "request-id", "cf-ray")
                                 if safe_response_headers.get(name)), payload.get("id")),
            "content_type": safe_response_headers.get("content-type"),
            "system_fingerprint": payload.get("system_fingerprint"),
            "service_tier": payload.get("service_tier"),
            "reasoning_effort": REASONING_EFFORT,
            "reasoning_tokens": reasoning_tokens,
            "refusal": bool(message.get("refusal")),
            "rate_limit_headers": safe_headers,
            "safe_response_headers": safe_response_headers,
            "context_budget": budget,
            "strict_schema_compile": schema_report,
            "response_mode": self.response_mode,
            "http_status": status,
            "http_outcome": "received_2xx",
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
