"""Compact action-specific semantic contracts for economic discovery runs."""
from __future__ import annotations

import json
import re


OUTPUT_BUDGETS = {
    "selection": 384,
    "concept": 512,
    "hypothesis": 768,
    "critic": 384,
    "refinement": 512,
}


def _enum(values):
    return {"type": "string", "enum": list(values)}


def decision_schema(action, handles):
    """Return the smallest response schema for one decision and its run-local handles."""
    candidates = tuple(handles.get("candidates", ()))
    terms = tuple(handles.get("terms", ()))
    evidence = tuple(handles.get("evidence", ()))
    bindings = tuple(handles.get("bindings", ()))
    evidence_list = {"type": "array", "items": _enum(evidence), "maxItems": 6}
    if action == "selection":
        fields = {
            "choice": _enum((*candidates, "abstain")),
            "reason": {"type": "string", "maxLength": 220},
            "test_question": {"type": "string", "maxLength": 180},
        }
    elif action == "concept":
        fields = {
            "judgment": _enum(("form_concept", "map_existing", "typed_contrast", "unresolved")),
            "term_handles": {"type": "array", "items": _enum(terms), "maxItems": 4},
            "existing_concept_handle": {"anyOf": [_enum(handles.get("concepts", ())), {"type": "null"}]},
            "label": {"type": "string", "maxLength": 100},
            "definition": {"type": "string", "maxLength": 180},
            "distinction": {"type": "string", "maxLength": 160},
            "evidence_handles": evidence_list,
            "domain_prior": {"type": "string", "maxLength": 160},
        }
    elif action == "hypothesis":
        variable = {"type": "object", "properties": {
            "name": {"type": "string", "maxLength": 80},
            "role": {**_enum(("selected_operand", "mechanism_construct", "followup_variable")),
                     "description": "Use selected_operand only for exact B0/B1; new drivers or follow-up variables use the other roles."},
            "binding_state": {**_enum(("bound_selected", "unbound", "separately_qualified")),
                              "description": "bound_selected requires binding_handle B0/B1 and null candidate; unbound requires both handles null; separately_qualified requires null binding_handle and a qualified C handle."},
            "binding_handle": {"anyOf": [_enum(bindings), {"type": "null"}],
                               "description": "Set only with bound_selected for the exact selected operand; otherwise null."},
            "qualified_candidate": {"anyOf": [_enum(candidates), {"type": "null"}],
                                    "description": "Set only for separately_qualified; otherwise null."},
        }, "required": ["name", "role", "binding_state", "binding_handle", "qualified_candidate"],
            "additionalProperties": False}
        proposed = {
            "status": _enum(("proposed",)),
            "left_binding": _enum(bindings), "right_binding": _enum(bindings),
            "statement": {"type": "string", "maxLength": 220},
            "direction": _enum(("positive", "negative", "either", "none")),
            "mechanism_hypothesis": {"type": "string", "maxLength": 200},
            "rival_explanation": {"type": "string", "maxLength": 180},
            "discriminating_observable": {"type": "string", "maxLength": 160},
            "variables": {"type": "array", "items": variable, "maxItems": 5},
            "evidence_handles": evidence_list,
            "domain_prior": {"type": "string", "maxLength": 160},
        }
        blocked = {
            "status": _enum(("blocked",)),
            "left_binding": _enum(bindings), "right_binding": _enum(bindings),
            "statement": {"type": "string", "maxLength": 220},
            "evidence_handles": evidence_list,
        }
        abstain = {
            "status": _enum(("abstain",)),
            "reason": {"type": "string", "maxLength": 180},
            "evidence_handles": evidence_list,
        }
        return {"oneOf": [
            {"type": "object", "properties": proposed, "required": list(proposed),
             "additionalProperties": False},
            {"type": "object", "properties": blocked, "required": list(blocked),
             "additionalProperties": False},
            {"type": "object", "properties": abstain, "required": list(abstain),
             "additionalProperties": False},
        ]}
    elif action == "critic":
        fields = {
            "verdict": _enum(("supported_as_hypothesis", "overstated", "unresolved", "reject")),
            "finding": {"type": "string", "maxLength": 180},
            "requested_action": _enum(("retrieve_evidence", "test_rival", "narrow", "maintain", "reject", "unresolved")),
            "evidence_query": {"type": "string", "maxLength": 120},
            "rival_candidate": {"anyOf": [_enum(candidates), {"type": "null"}]},
            "evidence_handles": evidence_list,
            "receipt_handles": {"type": "array", "items": _enum(handles.get("receipts", ())), "maxItems": 6},
        }
    elif action == "refinement":
        fields = {
            "disposition": _enum(("narrow", "correct_mapping", "test_rival", "maintain", "reject", "unresolved")),
            "statement": {"type": "string", "maxLength": 220},
            "mechanism_hypothesis": {"type": "string", "maxLength": 180},
            "evidence_handles": evidence_list,
            "receipt_handles": {"type": "array", "items": _enum(handles.get("receipts", ())), "maxItems": 4},
            "new_evidence_effect": {"type": "string", "maxLength": 180},
            "reason": {"type": "string", "maxLength": 180},
        }
    else:
        raise ValueError(f"Unknown semantic action {action!r}.")
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def parse_decision(response, action, handles):
    if not isinstance(response, str) or len(response) > OUTPUT_BUDGETS[action] * 16:
        raise ValueError("Response missing or over the action output bound.")
    value = json.loads(response, object_pairs_hook=_unique_pairs)
    if not isinstance(value, dict):
        raise ValueError("Decision must be one JSON object.")
    schema = decision_schema(action, handles)
    branches = schema.get("oneOf", (schema,))
    matching = [set(branch["required"]) for branch in branches
                if value.keys() == set(branch["required"])]
    if len(matching) != 1:
        raise ValueError("Decision fields do not match the action contract.")
    _validate_decision(value, action, handles)
    return value


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}.")
        result[key] = value
    return result


def _bounded_text(value, limit, *, required=False):
    if (not isinstance(value, str) or len(value) > limit
            or (required and not value.strip())):
        raise ValueError("Decision text field is empty or over its bound.")


def _validate_decision(value, action, handles):
    if action == "hypothesis" and value.get("status") in {"blocked", "abstain"}:
        allowed = set(handles.get("evidence", ()))
        if (not isinstance(value.get("evidence_handles"), list)
                or len(value["evidence_handles"]) > 6
                or any(not isinstance(item, str) or item not in allowed
                       for item in value["evidence_handles"])):
            raise ValueError("Hypothesis decision cites unavailable evidence.")
        if value["status"] == "abstain":
            _bounded_text(value.get("reason"), 180, required=True)
            return
        bindings = tuple(handles.get("bindings", ()))
        _bounded_text(value.get("statement"), 220, required=True)
        if (value.get("left_binding") not in bindings
                or value.get("right_binding") not in bindings
                or value.get("left_binding") == value.get("right_binding")):
            raise ValueError("A blocked hypothesis must retain both exact selected endpoints.")
        return
    enumerations = {
        "selection": {"choice": set(handles.get("candidates", ())) | {"abstain"}},
        "concept": {"judgment": {"form_concept", "map_existing", "typed_contrast", "unresolved"}},
        "hypothesis": {
            "status": {"proposed", "blocked", "abstain"},
            "direction": {"positive", "negative", "either", "none"},
        },
        "critic": {
            "verdict": {"supported_as_hypothesis", "overstated", "unresolved", "reject"},
            "requested_action": {"retrieve_evidence", "test_rival", "narrow", "maintain", "reject", "unresolved"},
        },
        "refinement": {"disposition": {"narrow", "correct_mapping", "test_rival", "maintain", "reject", "unresolved"}},
    }[action]
    for key, allowed in enumerations.items():
        if not isinstance(value[key], str) or value[key] not in allowed:
            raise ValueError(f"Invalid {action} value for {key}.")
    limits = {
        "selection": {"reason": 220, "test_question": 180},
        "concept": {"label": 100, "definition": 180, "distinction": 160, "domain_prior": 160},
        "hypothesis": {"statement": 220, "mechanism_hypothesis": 200,
                       "rival_explanation": 180, "discriminating_observable": 160,
                       "domain_prior": 160},
        "critic": {"finding": 180, "evidence_query": 120},
        "refinement": {"statement": 220, "mechanism_hypothesis": 180,
                       "new_evidence_effect": 180, "reason": 180},
    }[action]
    for key, limit in limits.items():
        _bounded_text(value[key], limit, required=key not in {"domain_prior", "evidence_query"})
    allowed_evidence = set(handles.get("evidence", ()))
    allowed_terms = set(handles.get("terms", ()))
    if action == "concept":
        if (not isinstance(value["term_handles"], list)
                or len(value["term_handles"]) > 4
                or any(not isinstance(item, str) or item not in allowed_terms
                       for item in value["term_handles"])):
            raise ValueError("Concept decision cites an unavailable source-term handle.")
        concept_handle = value["existing_concept_handle"]
        if concept_handle is not None and (
            not isinstance(concept_handle, str)
            or concept_handle not in set(handles.get("concepts", ()))
        ):
            raise ValueError("Concept decision cites an unavailable published concept.")
        if value["judgment"] == "map_existing":
            if concept_handle is None or not value["term_handles"]:
                raise ValueError("Mapping requires an exact existing concept and source term.")
        elif concept_handle is not None:
            raise ValueError("Only a map_existing decision may select an existing concept.")
        if value["judgment"] == "form_concept" and (
            not value["term_handles"] or not value["label"].strip() or not value["definition"].strip()
        ):
            raise ValueError("Concept formation requires an exposed term and a bounded definition.")
    if action in {"concept", "hypothesis", "critic", "refinement"}:
        if (not isinstance(value["evidence_handles"], list)
                or len(value["evidence_handles"]) > 6
                or any(not isinstance(item, str) or item not in allowed_evidence
                       for item in value["evidence_handles"])):
            raise ValueError("Decision cites unavailable evidence.")
    if action in {"critic", "refinement"}:
        if (not isinstance(value["receipt_handles"], list)
                or len(value["receipt_handles"]) > (6 if action == "critic" else 4)
                or any(not isinstance(item, str) or item not in set(handles.get("receipts", ()))
                       for item in value["receipt_handles"])):
            raise ValueError("Decision cites an unavailable statistical receipt.")
    if action == "selection" and value["choice"] != "abstain":
        if value["choice"] not in set(handles.get("candidates", ())):
            raise ValueError("Selection is outside the exposed candidate menu.")
    if action == "hypothesis":
        bindings = tuple(handles.get("bindings", ()))
        if (value["left_binding"] not in bindings or value["right_binding"] not in bindings
                or value["left_binding"] == value["right_binding"]):
            raise ValueError("Hypothesis endpoints must be two exposed native bindings.")
        if not isinstance(value["variables"], list) or len(value["variables"]) > 5:
            raise ValueError("Mechanism variables exceed their bound.")
        for item in value["variables"]:
            required = {"name", "role", "binding_state", "binding_handle", "qualified_candidate"}
            if not isinstance(item, dict) or item.keys() != required:
                raise ValueError("Mechanism variable does not match its typed contract.")
            _bounded_text(item["name"], 80, required=True)
            if (not isinstance(item["role"], str)
                    or item["role"] not in {"selected_operand", "mechanism_construct", "followup_variable"}):
                raise ValueError("Mechanism variable has an unknown role.")
            if (not isinstance(item["binding_state"], str)
                    or item["binding_state"] not in {"bound_selected", "unbound", "separately_qualified"}):
                raise ValueError("Mechanism variable has an unknown binding state.")
            if item["binding_handle"] is not None and (
                not isinstance(item["binding_handle"], str) or item["binding_handle"] not in bindings
            ):
                raise ValueError("Mechanism variable has an unavailable exact binding handle.")
            if item["qualified_candidate"] is not None and (
                not isinstance(item["qualified_candidate"], str)
                or item["qualified_candidate"] not in set(handles.get("candidates", ()))
            ):
                raise ValueError("Mechanism variable has an unavailable qualified candidate.")
            if item["binding_state"] == "bound_selected":
                if (item["role"] != "selected_operand" or item["binding_handle"] not in bindings
                        or item["qualified_candidate"] is not None):
                    raise ValueError("A selected variable must bind to an exact selected operand.")
            elif item["binding_state"] == "separately_qualified":
                if (item["role"] == "selected_operand"
                        or item["binding_handle"] is not None
                        or item["qualified_candidate"] not in set(handles.get("candidates", ()))):
                    raise ValueError("Additional variables need an independently qualified candidate.")
            elif item["binding_state"] == "unbound":
                if (item["role"] == "selected_operand" or item["binding_handle"] is not None
                        or item["qualified_candidate"] is not None):
                    raise ValueError("An unbound mechanism variable cannot carry a binding handle.")
    if action == "critic":
        if (value["rival_candidate"] is not None
                and (not isinstance(value["rival_candidate"], str)
                     or value["rival_candidate"] not in set(handles.get("candidates", ())))):
            raise ValueError("Critic rival request is outside the exposed candidate menu.")
    if action == "refinement":
        if value["disposition"] == "maintain" and not value["new_evidence_effect"].strip():
            raise ValueError("Maintaining a decision must explain how new evidence affects it.")


def enforce_mechanism_scope(hypothesis, *, selected_bindings):
    """Reject silent operand substitution; allow explicitly unbound follow-up constructs."""
    selected = set(selected_bindings)
    endpoints = {hypothesis.get("left_binding"), hypothesis.get("right_binding")}
    if endpoints != selected:
        return {"status": "rejected", "reason": "hypothesis endpoint scope changed"}
    unbound = []
    for item in hypothesis.get("variables", ()):
        if item["binding_state"] == "bound_selected" and item["binding_handle"] not in selected:
            return {"status": "rejected", "reason": "mechanism variable replaced selected operands"}
        if item["binding_state"] == "unbound":
            unbound.append(item["name"])
    return {"status": "accepted", "unbound_followups": tuple(unbound),
            "mechanism_testable_from_selected_operands": not unbound}


def evidence_applicability(card, *, required_terms=(), required_scopes=(), role="source_context"):
    """Check passage applicability against a claim's named item, scope and use."""
    excerpt = str(card.get("excerpt", "")).casefold()
    source = str(card.get("source", ""))
    missing_terms = tuple(term for term in required_terms
                          if str(term).casefold() not in excerpt)
    missing_scopes = tuple(scope for scope in required_scopes
                           if str(scope).casefold() not in excerpt)
    source_is_captured = (
        bool(source) and str(card.get("authority")) == "captured_official_source"
        and card.get("capture_integrity", {}).get("verified") is True
    )
    # A document may contextualize collection stage or definitions, but it cannot verify
    # a newly calculated monthly result merely because its title and item happen to match.
    outcome_roles = {"numeric_outcome", "current_publication_status", "new_monthly_value"}
    is_annual_agriculture = (
        source.endswith("kerala_agricultural_statistics_2024-25.pdf")
        or str(card.get("extraction_path", "")).endswith("kerala_agri_2024-25.txt")
    )
    if role == "annual_agriculture_context":
        if is_annual_agriculture and source_is_captured and not missing_terms and not missing_scopes:
            status, reason = "context_only", "annual crop-year evidence is contextual and cannot join monthly outcomes"
        else:
            status, reason = "inapplicable", "annual agriculture context needs its exact crop and native scope"
    elif role in outcome_roles:
        status = "inapplicable" if not source_is_captured else "context_only"
        reason = "captured document passage does not independently bind this exact analytical observation"
    elif is_annual_agriculture:
        status, reason = "context_only", "annual crop-year evidence cannot support a monthly price mechanism or statistical relationship"
    elif source_is_captured and not missing_terms and not missing_scopes:
        status, reason = "applicable", "required item and scope appear in the captured passage"
    else:
        status = "inapplicable"
        reason = "required item or geographic scope is absent from the passage"
    return {"status": status, "reason": reason, "role": role,
            "missing_terms": missing_terms, "missing_scopes": missing_scopes,
            "evidence_id": card.get("evidence_id"),
            "source": source, "locator": card.get("locator")}
