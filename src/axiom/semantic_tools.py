"""Bounded typed tools that let the semantic agents explore actual catalogue evidence."""
from dataclasses import asdict
import json
import re

from src.axiom.data import QueryError
from src.axiom.semantic_contracts import Claim, EvidenceRef, Obligation, RELATIONS, stable_id
from src.axiom.semantic_governance import REQUIRED_OBLIGATIONS
from src.axiom.semantic_store import (
    STORE, add_evidence, append_event, evidence_rows, lookup_term, projection_terms, save_claim,
    reader, save_concept, search_terms,
)


class SemanticTools:
    def __init__(self, graph, run_id, *, path=STORE, max_tool_calls=40,
                 compact_workspace=False, dataset_scope=None):
        self.graph = graph
        self.run_id = run_id
        self.projection_id = graph.projection_id
        self.path = path
        self.max_tool_calls = max_tool_calls
        self.compact_workspace = bool(compact_workspace)
        self.dataset_scope = dataset_scope
        self.calls = 0
        self.seen_evidence = set()
        self.documents = None
        self._document_handles = {}
        self._known_context = set()
        self._forward = {"term": {}, "evidence": {}, "binding": {}, "claim": {}, "concept": {}}
        self._reverse = {"term": {}, "evidence": {}, "binding": {}, "claim": {}, "concept": {}}

    def execute(self, action, arguments, *, annotations=None):
        if self.calls >= self.max_tool_calls:
            raise QueryError("Semantic tool budget exhausted.")
        self.calls += 1
        method = {
            "search_terms": self.search_terms,
            "search_frontier": self.search_frontier,
            "search_documents": self.search_documents,
            "inspect_term": self.inspect_term,
            "inspect_binding": self.inspect_binding,
            "find_counterexample": self.find_counterexample,
            "list_bindings": self.list_bindings,
            "inspect_series": self.inspect_series,
            "compare_terms": self.compare_terms,
            "propose": self.propose,
            "finish": self.finish,
        }.get(action)
        if method is None:
            result = {"error": "unknown_action"}
            resolved_arguments = arguments
        else:
            try:
                resolved_arguments = self._resolve_action(action, arguments)
                if action == "propose" and "subject" in resolved_arguments:
                    result = self.propose_compact(**resolved_arguments)
                else:
                    result = method(**resolved_arguments)
            except (QueryError, ValueError, KeyError, TypeError) as error:
                result = {"error": type(error).__name__, "detail": str(error)[:240]}
                resolved_arguments = arguments
        if action != "search_documents":
            self._remember_context(result)
        model_result = self.model_view(result)
        append_event(self.run_id, "tool", {
            "action": action, "arguments": arguments, "resolved_arguments": resolved_arguments,
            "model_annotations": annotations or {}, "result": result, "model_result": model_result,
        }, self.path)
        return result

    def _handle(self, kind, value):
        forward, reverse = self._forward[kind], self._reverse[kind]
        if value not in forward:
            prefix = {"term": "T", "evidence": "E", "binding": "B",
                      "claim": "K", "concept": "N"}[kind]
            handle = f"{prefix}{len(forward)}"
            forward[value] = handle
            reverse[handle] = value
        return forward[value]

    def _bind_handle(self, kind, handle, value):
        existing_id = self._reverse[kind].get(handle)
        existing_handle = self._forward[kind].get(value)
        if (existing_id is not None and existing_id != value) or (
                existing_handle is not None and existing_handle != handle):
            raise QueryError("A run-scoped handle was reused for a different identity.")
        self._forward[kind][value] = handle
        self._reverse[kind][handle] = value
        return handle

    def resolve_term_handle(self, handle):
        if handle not in self._reverse["term"]:
            raise QueryError("Unknown run-scoped source term handle.")
        return self._reverse["term"][handle]

    def known_handles(self, kind):
        if kind not in self._reverse:
            raise QueryError("Unknown semantic handle kind.")
        return tuple(self._reverse[kind])

    def claim_handle(self, claim_id):
        return self._handle("claim", claim_id)

    def _resolve_action(self, action, arguments):
        resolved = dict(arguments)
        if action in {"inspect_term", "find_counterexample", "list_bindings"}:
            if "term_handle" in resolved:
                resolved["term_id"] = self.resolve_term_handle(resolved.pop("term_handle"))
        elif action == "compare_terms":
            resolved["left_term_id"] = self.resolve_term_handle(resolved.pop("left_term_handle"))
            resolved["right_term_id"] = self.resolve_term_handle(resolved.pop("right_term_handle"))
        elif action in {"inspect_series", "inspect_binding"} and "binding_handle" in resolved:
            key = self._reverse["binding"].get(resolved.pop("binding_handle"))
            if key is None:
                raise QueryError("Unknown run-scoped native binding handle.")
            resolved.update({"dataset": key[0], "series_id": key[1], "capture_id": key[2]})
        return resolved

    def model_view(self, value, *, compact=None):
        """Replace native identities with run-local handles; optionally trim admin fields."""
        compact = self.compact_workspace if compact is None else compact
        if isinstance(value, (tuple, list)):
            return [self.model_view(item, compact=compact) for item in value]
        if not isinstance(value, dict):
            return value
        if {"id", "digest", "authority", "locator", "capture_id", "content"} <= value.keys():
            card = {
                "evidence_handle": self._handle("evidence", value["id"]),
                "dataset": value["dataset"], "authority": value["authority"],
                "locator": value["locator"], "content": self.model_view(value["content"]),
            }
            return self._compact_card(card) if compact else card
        binding_handle = None
        if all(isinstance(value.get(key), str) for key in ("dataset", "series_id", "capture_id")):
            binding_handle = self._handle("binding", (
                value["dataset"], value["series_id"], value["capture_id"],
            ))
        output = {}
        if binding_handle:
            output["binding_handle"] = binding_handle
        skip = {"digest", "descriptor_digest", "selector", "run_id", "projection_id"}
        if binding_handle:
            skip |= {"series_id", "capture_id"}
        for key, item in value.items():
            if key in skip:
                continue
            if key == "term_id" and isinstance(item, str):
                output["term_handle"] = self._handle("term", item)
            elif key == "parent_id" and isinstance(item, str):
                output["parent_handle"] = self._handle("term", item)
            elif key in {"subject_id", "object_id"} and isinstance(item, str):
                kind = "concept" if item.startswith("concept:") else "term"
                output["subject" if key == "subject_id" else "object"] = self._handle(kind, item)
            elif key == "evidence_id" and isinstance(item, str):
                output["evidence_handle"] = self._handle("evidence", item)
            elif key == "evidence_ids":
                output["evidence_handles"] = [self._handle("evidence", ref) for ref in item]
            elif key == "claim_id" and isinstance(item, str):
                output["claim_handle"] = self._handle("claim", item)
            elif key == "id" and isinstance(item, str) and item.startswith("claim:"):
                output["claim_handle"] = self._handle("claim", item)
            elif key == "id" and isinstance(item, str) and item.startswith("concept:"):
                output["concept_handle"] = self._handle("concept", item)
            elif key == "id" and isinstance(item, str) and item.startswith("term:"):
                output["term_handle"] = self._handle("term", item)
            elif key == "id" and isinstance(item, str) and item.startswith("evidence:"):
                output["evidence_handle"] = self._handle("evidence", item)
            elif key in {"run_id", "projection_id"}:
                continue
            elif key == "evidence_ids":
                continue
            elif key == "source_term_ids":
                output["source_terms"] = [self._handle("term", term_id) for term_id in item]
            else:
                output[key] = self.model_view(item, compact=compact)
        return self._compact_card(output) if compact else output

    @staticmethod
    def _compact_card(value):
        """Retain economic meaning and scope while omitting administrative bindings."""
        if isinstance(value, list):
            return [SemanticTools._compact_card(item) for item in value]
        if not isinstance(value, dict):
            return value
        source_names = {
            "cpi": "MoSPI CPI", "wpi": "MoSPI WPI",
            "kerala_market": "Kerala DES market prices",
            "kerala_des": "Kerala DES state prices",
            "kerala_agriculture": "Kerala agriculture",
            "ppac": "PPAC fuel prices",
        }
        hidden = {
            "capture_id", "code", "descriptor_digest", "digest", "locator",
            "native_code", "namespace", "projection_id", "run_id", "selector",
            "series_id", "native_identity", "searched_terms",
        }
        safe_attributes = {
            "area", "category_path", "collection_stage", "definition", "geography",
            "geography_levels", "grade", "measure", "measurements", "native_labels",
            "population", "product", "sample_definition", "transaction_stage",
            "unit", "units", "variety",
        }
        output = {}
        for key, item in value.items():
            if key in hidden:
                continue
            if key == "dataset":
                output["publisher"] = source_names.get(item, str(item))
                continue
            if key == "attributes" and isinstance(item, (dict, list, tuple)):
                pairs = item.items() if isinstance(item, dict) else item
                attributes = {}
                for attribute, raw in pairs:
                    if attribute not in safe_attributes:
                        continue
                    try:
                        attributes[attribute] = json.loads(raw) if isinstance(raw, str) else raw
                    except (json.JSONDecodeError, TypeError):
                        attributes[attribute] = raw
                if attributes:
                    output[key] = attributes
                continue
            output[key] = SemanticTools._compact_card(item)
        return output

    def search_terms(self, query, dataset=None, limit=12, offset=0):
        if (not isinstance(query, str) or not isinstance(limit, int) or not 1 <= limit <= 12
                or not isinstance(offset, int) or offset < 0):
            raise QueryError("Search needs text and a limit from 1 to 12.")
        if self.dataset_scope:
            if dataset not in {None, self.dataset_scope}:
                raise QueryError("This bounded ontology run is pinned to its selected publisher family.")
            dataset = self.dataset_scope
        terms = search_terms(self.projection_id, dataset=dataset, query=query, limit=limit,
                             offset=offset, path=self.path)
        self.seen_evidence.update(term["evidence_id"] for term in terms)
        return {"terms": tuple(self._term_card(term) for term in terms),
                "matched": len(terms), "next_action": "inspect_term or find_counterexample"}

    def search_frontier(self, query="", limit=12, offset=0, source_limit=4):
        """Return diverse concept evidence and coverage opportunities with run-scoped handles."""
        from src.axiom.semantic_frontier import search_frontier
        page = search_frontier(
            self.projection_id, query=query, limit=limit, offset=offset,
            source_limit=source_limit, path=self.path,
        )
        cards = []
        for term in page["terms"]:
            term_id = term["term_handle"]
            evidence_id = term["evidence_handle"]
            self.seen_evidence.add(evidence_id)
            card = dict(term)
            card["term_handle"] = self._handle("term", term_id)
            card["evidence_handle"] = self._handle("evidence", evidence_id)
            if card.get("parent_handle"):
                card["parent_handle"] = self._handle("term", card["parent_handle"])
            card["native_identity"] = {
                "dataset": card.pop("dataset"),
                "publisher_namespace": card.pop("publisher_namespace"),
                "native_code": card.pop("native_code"),
                "literal_label": card.pop("literal_label"),
            }
            cards.append(card)
        return {
            "query": query,
            "terms": tuple(cards),
            "offset": page["offset"],
            "next_offset": page["next_offset"],
            "candidate_count": page["candidate_count"],
            "unvisited_opportunities": page["unvisited_opportunities"],
            "selection_policy": page["selection_policy"],
            "instruction": (
                "A term handle identifies one exact publisher concept or category. Product facets "
                "and statistical scope are separate. Coverage opportunity uses descriptor and calendar "
                "metadata only and does not establish a relationship. Ask for another page when useful."
            ),
        }

    def search_documents(self, query, limit=4):
        """Search already captured local official documents with provenance and novelty."""
        if self.documents is None:
            from src.axiom.semantic_documents import LocalOfficialDocuments
            self.documents = LocalOfficialDocuments()
        result = self.documents.search(
            query, limit=limit, known_context=tuple(sorted(self._known_context)),
        )
        matches = []
        for item in result["matches"]:
            row = dict(item)
            identity = row.pop("evidence_id")
            handle = self._document_handles.get(identity)
            if handle is None:
                handle = f"D{len(self._document_handles)}"
                self._document_handles[identity] = handle
            row["document_handle"] = handle
            matches.append(row)
        return {**result, "matches": tuple(matches)}

    def _remember_context(self, value):
        if isinstance(value, str):
            if value and len(value) <= 500:
                self._known_context.add(value)
        elif isinstance(value, dict):
            for key, item in value.items():
                if key not in {"id", "digest", "descriptor_digest", "capture_id", "series_id"}:
                    self._remember_context(item)
        elif isinstance(value, (tuple, list)):
            for item in value:
                self._remember_context(item)

    def register_external_handle(self, kind, handle, identity, *, exposed=False):
        """Bind a frozen model-facing alias to an exact identity for claim compilation."""
        if kind not in {"term", "evidence", "binding", "claim", "concept"}:
            raise QueryError("Unknown semantic handle kind.")
        self._bind_handle(kind, handle, identity)
        if kind == "evidence" and exposed:
            self.seen_evidence.add(identity)
        return handle

    def inspect_term(self, term_id):
        term = self._require_term(term_id)
        self.seen_evidence.add(term["evidence_id"])
        return {"term": self._term_card(term),
                "evidence": evidence_rows((term["evidence_id"],), self.path),
                "parent": self._parent(term)}

    def inspect_binding(self, dataset, series_id, capture_id):
        """Resolve one exact native binding descriptor without reading observation values."""
        binding, series = self.graph.binding(dataset, series_id, capture_id)
        evidence = EvidenceRef.create(
            dataset, capture_id, "economic_catalogue_series", series.id,
            (("descriptor", json.dumps(asdict(series), ensure_ascii=False, sort_keys=True)),),
        )
        add_evidence(evidence, self.path)
        self.seen_evidence.add(evidence.id)
        return {
            "dataset": dataset, "series_id": series.id, "capture_id": capture_id,
            "label": series.label, "native_code": series.code,
            "geography": series.area.key, "frequency": series.frequency,
            "calendar": series.calendar, "measure": series.measure,
            "unit": series.unit, "population": series.population,
            "base_year": series.base_year, "native_edition": series.native_edition,
            "aggregation": series.aggregation, "transaction_stage": series.transaction_stage,
            "market_class": series.market_class, "sample_definition": series.sample_definition,
            "descriptor_digest": binding.descriptor_digest, "evidence_id": evidence.id,
        }

    def compare_terms(self, left_term_id, right_term_id):
        """Retrieve exact publisher metadata for two distinct model-selected terms."""
        if left_term_id == right_term_id:
            raise QueryError("A relationship investigation requires two distinct source terms.")
        left = self.inspect_term(left_term_id)
        right = self.inspect_term(right_term_id)
        return {
            "left": left, "right": right,
            "instruction": "These are the exact source terms and evidence selected for comparison. "
                           "Metadata similarity alone does not establish semantic equivalence or an economic link.",
        }

    def find_counterexample(self, term_id, facet="meaning", limit=6):
        if facet not in {"meaning", "grade", "brand", "parent", "geography", "measure", "unit", "dataset"}:
            raise QueryError("Choose a registered counterexample facet.")
        if not isinstance(limit, int) or not 1 <= limit <= 6:
            raise QueryError("Counterexample limit must be from 1 to 6.")
        term = self._require_term(term_id)
        siblings = []
        all_terms = projection_terms(self.projection_id, self.path)
        for candidate in all_terms:
            if candidate["id"] == term_id:
                continue
            same_parent = term["parent_id"] and candidate["parent_id"] == term["parent_id"]
            if same_parent:
                score = 3
            else:
                score = 0
            if facet == "geography":
                target_levels = dict(term["attributes"]).get("geography_levels")
                candidate_levels = dict(candidate["attributes"]).get("geography_levels")
                if target_levels != candidate_levels and (target_levels or candidate_levels):
                    score += 2
                    if candidate["dataset"] == term["dataset"]:
                        score += 2
            if facet == "dataset" and candidate["dataset"] != term["dataset"]:
                score += 1
            if facet in {"meaning", "grade", "brand", "unit", "measure"}:
                tokens = set(re.findall(r"[a-z0-9]+", term["label"].casefold()))
                other = set(re.findall(r"[a-z0-9]+", candidate["label"].casefold()))
                overlap = len(tokens & other)
                score += overlap
                if candidate["dataset"] != term["dataset"]:
                    score += overlap
            if not score:
                continue
            attributes = dict(candidate["attributes"])
            original = dict(term["attributes"])
            differences = tuple(key for key in sorted(set(attributes) | set(original))
                                if attributes.get(key) != original.get(key))
            siblings.append((score, candidate["label"].casefold(), candidate["id"], candidate, differences))
        siblings.sort(key=lambda row: (-row[0], row[1], row[2]))
        selected = siblings[:limit]
        self.seen_evidence.add(term["evidence_id"])
        self.seen_evidence.update(item[3]["evidence_id"] for item in selected)
        return {
            "searched_facet": facet,
            "scope": {"dataset": term["dataset"], "namespace": term["namespace"],
                      "parent_id": term["parent_id"]},
            "counterexamples": tuple({
                "term": self._term_card(item[3]), "differences": item[4],
            } for item in selected),
            "search_exhausted": True,
            "searched_terms": len(all_terms),
        }

    def list_bindings(self, term_id, limit=8, offset=0, selector=None):
        if not 1 <= limit <= 12 or offset < 0:
            raise QueryError("Binding page must be at most 12 with a nonnegative offset.")
        term = self._require_term(term_id)
        filters = {}
        if selector is not None:
            from src.axiom.semantic_projection import selector_filter
            scope = selector_filter(selector)
            if (scope.dataset, scope.code) != (term["dataset"], term["code"]):
                raise QueryError("The selector must resolve within the selected native term.")
            filters = {name: getattr(scope, name) for name in (
                "area", "measure", "population", "native_edition", "base_year", "frequency")}
        items, next_offset = self.graph.bindings(term_id, limit=limit, offset=offset, **filters)
        descriptors = []
        for binding in items:
            series = self.graph.binding(binding.dataset, binding.series_id, binding.capture_id)[1]
            ref = EvidenceRef.create(
                binding.dataset, binding.capture_id, "economic_catalogue_series", binding.series_id,
                (("descriptor", json.dumps(asdict(series), ensure_ascii=False, sort_keys=True)),),
            )
            add_evidence(ref, self.path)
            self.seen_evidence.add(ref.id)
            descriptors.append({
                "dataset": binding.dataset, "series_id": binding.series_id,
                "capture_id": binding.capture_id, "label": series.label,
                "geography": series.area.key, "frequency": series.frequency,
                "measure": series.measure, "unit": series.unit, "population": series.population,
                "base_year": series.base_year, "native_edition": series.native_edition,
                "transaction_stage": series.transaction_stage, "calendar": series.calendar,
                "evidence_id": ref.id,
            })
        return {"term_id": term_id, "term_label": term["label"], "series": tuple(descriptors),
                "next_offset": next_offset}

    def inspect_series(self, dataset, series_id, capture_id, points=6):
        if not 1 <= points <= 8:
            raise QueryError("Request between one and eight sample points.")
        binding, series = self.graph.binding(dataset, series_id, capture_id)
        coverage = self.graph.catalogue.coverage(series, capture=capture_id)
        history = self.graph.catalogue.history(series, start=coverage.start, end=coverage.end,
                                               capture=capture_id, limit=400)
        recent = history[-points:]
        evidence = EvidenceRef.create(
            dataset, capture_id, "economic_catalogue_series", series.id,
            (("descriptor", json.dumps(asdict(series), ensure_ascii=False, sort_keys=True)),),
        )
        add_evidence(evidence, self.path)
        self.seen_evidence.add(evidence.id)
        sample = []
        verified = set()
        for row in recent:
            if row.source.digest not in verified:
                self.graph.catalogue.validate_artifact(row)
                verified.add(row.source.digest)
            item = EvidenceRef.create(
                dataset, capture_id, "economic_catalogue_observation", f"{series.id}:{row.period}",
                (("value", str(row.value)), ("source_digest", row.source.digest),
                 ("locators", json.dumps(row.locators)),
                 ("publication_status", row.publication_status), ("edition", row.edition),
                 ("vintage", row.vintage)),
            )
            add_evidence(item, self.path)
            self.seen_evidence.add(item.id)
            sample.append({"period": row.period, "value": str(row.value), "evidence_id": item.id})
        return {
            "binding": {"dataset": dataset, "series_id": series_id, "capture_id": capture_id,
                        "area": series.area.key, "code": series.code, "label": series.label,
                        "population": series.population, "frequency": series.frequency,
                        "calendar": series.calendar, "measure": series.measure, "unit": series.unit,
                        "native_unit": series.native_unit, "denominator": series.denominator,
                        "base_year": series.base_year, "native_edition": series.native_edition,
                        "aggregation": series.aggregation, "transaction_stage": series.transaction_stage,
                        "market_class": series.market_class, "sample_definition": series.sample_definition,
                        "evidence_id": evidence.id},
            "coverage": {"start": coverage.start, "end": coverage.end,
                         "observed_count": len(coverage.observed), "missing_count": len(coverage.missing),
                         "source_missing_count": len(coverage.source_missing)},
            "recent_observations": tuple(sample),
            "instruction": "These points establish source values only. Do not infer association or causation.",
        }

    def propose(self, subject_id, relation, object_id, rationale, obligations,
                concepts=(), alternatives=(), evidence_ids=(), predecessor=None, scope=()):
        if relation not in RELATIONS:
            raise QueryError("Unsupported relation.")
        if len(concepts) > 2 or len(obligations) > 8 or len(alternatives) > 4:
            raise QueryError("Proposal exceeds its bounded schema.")
        concept_map = {}
        for item in concepts:
            if set(item) != {"label", "definition", "source_term_ids"}:
                raise QueryError("A draft concept requires label, definition and source-term IDs.")
            label, definition = item["label"].strip(), item["definition"].strip()
            sources = tuple(sorted(set(item["source_term_ids"])))
            if not label or not definition or not sources or len(sources) > 4:
                raise QueryError("Draft concept fields or source list are incomplete.")
            for term_id in sources:
                self._require_term(term_id)
            concept_id = stable_id("concept", self.run_id, label.casefold(), definition.casefold(), sources)
            save_concept(concept_id, self.run_id, label, definition, sources, self.path)
            concept_map[f"new:{len(concept_map)}"] = concept_id
        subject_id = concept_map.get(subject_id, subject_id)
        object_id = concept_map.get(object_id, object_id)
        self._validate_endpoint(subject_id)
        self._validate_endpoint(object_id)
        if relation == "denotes":
            if subject_id.startswith("concept:") or not object_id.startswith("concept:"):
                raise QueryError("Denotation must point from an official source term to a draft concept.")
        if relation == "potentially_influences":
            if not subject_id.startswith("concept:") or not object_id.startswith("concept:"):
                raise QueryError("Mechanism hypotheses connect explicit semantic concepts.")
        if relation in {"semantic_equivalent", "related_to", "distinct_from"}:
            subject_id, object_id = sorted((subject_id, object_id))
        if not isinstance(rationale, str) or not rationale.strip() or len(rationale) > 1200:
            raise QueryError("Supply a concise rationale up to 1200 characters.")
        if not all(isinstance(item, str) and item in self.seen_evidence for item in evidence_ids):
            raise QueryError("Citations must be evidence handles exposed by this run.")
        evidence_set = set(evidence_ids)
        normalized_obligations = []
        by_name = {}
        for item in obligations:
            if set(item) - {"name", "status", "evidence_ids", "note"}:
                raise QueryError("Unknown obligation fields.")
            name = item.get("name")
            if name not in REQUIRED_OBLIGATIONS[relation]:
                raise QueryError("Use a relation-specific obligation name.")
            if name in by_name:
                raise QueryError("Duplicate obligation.")
            state = item.get("status", "missing")
            refs = tuple(sorted(set(item.get("evidence_ids", ()))))
            if state not in {"satisfied", "missing", "contradicted", "not_applicable"}:
                raise QueryError("Invalid obligation state.")
            if not set(refs) <= self.seen_evidence or not set(refs) <= evidence_set:
                state = "missing"
                refs = ()
            if state == "satisfied":
                state = "model_asserted"
            if state == "model_asserted" and not refs:
                state = "missing"
            note = str(item.get("note", ""))[:500]
            by_name[name] = Obligation(name, state, refs, note)
        for name in REQUIRED_OBLIGATIONS[relation]:
            normalized_obligations.append(by_name.get(name, Obligation(name, "missing")))
        for name in by_name:
            if name not in REQUIRED_OBLIGATIONS[relation]:
                raise QueryError("Unsupported obligation.")
        version = 1
        if predecessor:
            previous = self.graph.claim(predecessor)
            if previous["run_id"] != self.run_id:
                raise QueryError("A revision must refer to a claim from this run.")
            version = previous["version"] + 1
        claim = Claim.create(
            self.run_id, subject_id, relation, object_id, scope=scope, rationale=rationale,
            evidence_ids=tuple(sorted(evidence_set)), obligations=tuple(normalized_obligations),
            alternatives=tuple(str(value)[:500] for value in alternatives),
            version=version, predecessor=predecessor,
        )
        save_claim(claim, self.path)
        return {"claim_id": claim.id, "status": claim.status, "relation": claim.relation,
                "subject_id": claim.subject_id, "object_id": claim.object_id,
                "obligations": tuple(asdict(item) for item in claim.obligations),
                "rationale": claim.rationale, "evidence_ids": claim.evidence_ids,
                "alternatives": claim.alternatives}

    def finish(self, summary=""):
        return {"finished": True, "summary": str(summary)[:500]}

    def propose_compact(self, subject, relation, object, interpretation, evidence_handles,
                        supported_obligations, distinctions, alternatives, missing_evidence,
                        concepts, predecessor=None):
        """Compile compact model judgments into the full run-scoped claim contract."""
        if relation not in RELATIONS:
            raise QueryError("Unsupported semantic relation.")
        if (not isinstance(subject, str) or not isinstance(object, str)
                or not all(value.startswith(("T", "N")) for value in (subject, object))):
            raise QueryError("Claim endpoints must use term or draft-concept handles, never evidence handles.")
        if relation == "denotes" and not (subject.startswith("T") and object.startswith("N")):
            raise QueryError("Denotation requires a source-term subject and explicit concept object.")
        if relation == "potentially_influences" and not (
                subject.startswith("N") and object.startswith("N")):
            raise QueryError("Influence hypotheses require two explicit concepts.")
        if not all(isinstance(value, list) for value in (
                evidence_handles, supported_obligations, distinctions, alternatives,
                missing_evidence, concepts)):
            raise QueryError("Compact proposal fields must use the typed array contract.")
        concept_aliases = {}
        full_concepts = []
        for index, item in enumerate(concepts):
            if set(item) != {"concept_handle", "label", "definition", "source_terms"}:
                raise QueryError("A draft concept has an incomplete compact definition.")
            alias = f"N{index}"
            if item["concept_handle"] != alias or alias in concept_aliases:
                raise QueryError("Draft concepts must use unique N0/N1 handles in order.")
            source_ids = tuple(sorted({self.resolve_term_handle(value)
                                       for value in item["source_terms"]}))
            concept_aliases[alias] = (index, item)
            full_concepts.append({"label": item["label"], "definition": item["definition"],
                                  "source_term_ids": source_ids})

        def endpoint(value):
            if value in concept_aliases:
                return f"new:{concept_aliases[value][0]}"
            if value in self._reverse["concept"]:
                return self._reverse["concept"][value]
            return self.resolve_term_handle(value)

        evidence_ids = tuple(sorted({self._resolve_evidence_handle(value)
                                     for value in evidence_handles}))
        support_by_name = {}
        for item in supported_obligations:
            if set(item) != {"name", "evidence_handles"}:
                raise QueryError("Supported obligation entries require a name and evidence handles.")
            name = item["name"]
            if name not in REQUIRED_OBLIGATIONS[relation] or name in support_by_name:
                raise QueryError("Supported obligation name is unknown or duplicated for this relation.")
            refs = tuple(sorted({self._resolve_evidence_handle(value)
                                 for value in item["evidence_handles"]}))
            support_by_name[name] = refs
        missing_notes = tuple(str(item).strip() for item in missing_evidence if str(item).strip())
        obligation_rows = []
        for name in REQUIRED_OBLIGATIONS[relation]:
            references = support_by_name.get(name, ())
            if references:
                obligation_rows.append({
                    "name": name, "status": "satisfied", "evidence_ids": references,
                    "note": "Model-selected evidence support; semantic sufficiency is unverified.",
                })
            else:
                note = "Model did not provide evidence support."
                if missing_notes:
                    note += " Missing evidence reported: " + "; ".join(missing_notes)
                obligation_rows.append({
                    "name": name, "status": "missing", "evidence_ids": (), "note": note[:500],
                })
        rationale = interpretation.strip()
        if distinctions:
            rationale += "\nDistinctions: " + "; ".join(str(item) for item in distinctions)
        if missing_notes:
            rationale += "\nMissing evidence: " + "; ".join(missing_notes)
        if len(rationale) > 1200:
            raise QueryError("The compiled interpretation exceeds the claim rationale bound.")

        previous_id = None
        if predecessor:
            previous_id = self._reverse["claim"].get(predecessor)
            if previous_id is None:
                raise QueryError("Unknown run-scoped predecessor claim handle.")
        result = self.propose(
            subject_id=endpoint(subject), relation=relation, object_id=endpoint(object),
            rationale=rationale, obligations=obligation_rows, concepts=full_concepts,
            alternatives=alternatives, evidence_ids=evidence_ids, predecessor=previous_id,
        )
        from src.axiom.semantic_contracts import stable_id
        for alias, (index, item) in concept_aliases.items():
            source_ids = full_concepts[index]["source_term_ids"]
            concept_id = stable_id("concept", self.run_id, item["label"].casefold(),
                                  item["definition"].casefold(), source_ids)
            self._bind_handle("concept", alias, concept_id)
        return result

    def _resolve_evidence_handle(self, handle):
        try:
            evidence_id = self._reverse["evidence"][handle]
        except KeyError as error:
            raise QueryError("Unknown run-scoped evidence handle.") from error
        if evidence_id not in self.seen_evidence:
            raise QueryError("Evidence was not exposed by this run's tools.")
        return evidence_id

    def _resolve_term_handle(self, handle):
        return self.resolve_term_handle(handle)

    def _require_term(self, term_id):
        term = lookup_term(self.projection_id, term_id, self.path)
        if not term:
            raise QueryError("The model supplied a term outside the pinned projection.")
        return term

    def _parent(self, term):
        if not term["parent_id"]:
            return None
        parent = lookup_term(self.projection_id, term["parent_id"], self.path)
        return self._term_card(parent) if parent else None

    @staticmethod
    def _term_card(term):
        return {
            "term_id": term["id"], "dataset": term["dataset"], "namespace": term["namespace"],
            "native_code": term["code"], "label": term["label"], "parent_id": term["parent_id"],
            "attributes": term["attributes"], "evidence_id": term["evidence_id"],
        }

    def _validate_endpoint(self, node_id):
        if lookup_term(self.projection_id, node_id, self.path):
            return
        from src.axiom.semantic_store import concepts_for_run
        if any(item["id"] == node_id for item in concepts_for_run(self.run_id, self.path)):
            return
        with reader(self.path) as db:
            published = db.execute(
                "SELECT 1 FROM semantic_concept c JOIN claim cl ON cl.object_id=c.id "
                "WHERE c.id=? AND cl.relation='denotes' "
                "AND COALESCE((SELECT e.status FROM claim_status_event e "
                "WHERE e.claim_id=cl.id ORDER BY e.sequence DESC LIMIT 1),cl.status) "
                "IN ('reviewed','published') LIMIT 1",
                (node_id,),
            ).fetchone()
        if published:
            return
        raise QueryError("A claim endpoint is not an available source term or draft concept.")
