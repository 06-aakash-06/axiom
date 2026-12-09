"""Bounded typed tools that let the semantic agents explore actual catalogue evidence."""
from dataclasses import asdict
import json
import re

from src.axiom.data import QueryError
from src.axiom.semantic_contracts import Claim, EvidenceRef, Obligation, RELATIONS, stable_id
from src.axiom.semantic_governance import REQUIRED_OBLIGATIONS
from src.axiom.semantic_store import (
    STORE, add_evidence, append_event, evidence_rows, lookup_term, projection_terms, save_claim,
    save_concept, search_terms,
)


class SemanticTools:
    def __init__(self, graph, run_id, *, path=STORE, max_tool_calls=40):
        self.graph = graph
        self.run_id = run_id
        self.projection_id = graph.projection_id
        self.path = path
        self.max_tool_calls = max_tool_calls
        self.calls = 0
        self.seen_evidence = set()

    def execute(self, action, arguments, *, annotations=None):
        if self.calls >= self.max_tool_calls:
            raise QueryError("Semantic tool budget exhausted.")
        self.calls += 1
        method = {
            "search_terms": self.search_terms,
            "inspect_term": self.inspect_term,
            "find_counterexample": self.find_counterexample,
            "list_bindings": self.list_bindings,
            "inspect_series": self.inspect_series,
            "propose": self.propose,
            "finish": self.finish,
        }.get(action)
        if method is None:
            result = {"error": "unknown_action"}
        else:
            try:
                result = method(**arguments)
            except (QueryError, ValueError, KeyError, TypeError) as error:
                result = {"error": type(error).__name__, "detail": str(error)[:240]}
        append_event(self.run_id, "tool", {
            "action": action, "arguments": arguments,
            "model_annotations": annotations or {}, "result": result,
        }, self.path)
        return result

    def search_terms(self, query, dataset=None, limit=12, offset=0):
        if (not isinstance(query, str) or not isinstance(limit, int) or not 1 <= limit <= 12
                or not isinstance(offset, int) or offset < 0):
            raise QueryError("Search needs text and a limit from 1 to 12.")
        terms = search_terms(self.projection_id, dataset=dataset, query=query, limit=limit,
                             offset=offset, path=self.path)
        self.seen_evidence.update(term["evidence_id"] for term in terms)
        return {"terms": tuple(self._term_card(term) for term in terms),
                "matched": len(terms), "next_action": "inspect_term or find_counterexample"}

    def inspect_term(self, term_id):
        term = self._require_term(term_id)
        self.seen_evidence.add(term["evidence_id"])
        return {"term": self._term_card(term),
                "evidence": evidence_rows((term["evidence_id"],), self.path),
                "parent": self._parent(term)}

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

    def list_bindings(self, term_id, limit=8, offset=0):
        if not 1 <= limit <= 12 or offset < 0:
            raise QueryError("Binding page must be at most 12 with a nonnegative offset.")
        term = self._require_term(term_id)
        items, next_offset = self.graph.bindings(term_id, limit=limit, offset=offset)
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
                concepts=(), alternatives=(), evidence_ids=(), predecessor=None):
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
            if state == "satisfied" and not refs:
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
            self.run_id, subject_id, relation, object_id, rationale=rationale,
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
        raise QueryError("A claim endpoint is not an available source term or draft concept.")
