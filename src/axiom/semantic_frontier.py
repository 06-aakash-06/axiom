"""Deterministic, diverse semantic and statistical opportunity retrieval."""
from collections import Counter, defaultdict
import json
import re

from src.axiom.economic_catalogue import EconomicCatalogue, SeriesFilter
from src.axiom.semantic_projection import _selector
from src.axiom.semantic_store import (
    STORE, projection_terms, reader, search_terms,
)


DATASET_ORDER = (
    "cpi", "kerala_market", "kerala_des", "wpi", "kerala_agriculture", "ppac",
)
MAX_SOURCE_CANDIDATES = 16
DEFAULT_PAGE_SIZE = 12
DEFAULT_SOURCE_LIMIT = 4
MIN_COMMON_LEVELS = 25


def _projection_captures(projection_id, path):
    with reader(path) as db:
        row = db.execute("SELECT datasets FROM projection WHERE id=?", (projection_id,)).fetchone()
    if not row:
        raise ValueError("Unknown source projection.")
    return {dataset: capture for dataset, capture, *_ in json.loads(row["datasets"])}


def _term_candidates(projection_id, query, *, dataset=None, path=STORE):
    if not query.strip():
        rows = projection_terms(projection_id, path)
        grouped = defaultdict(list)
        for term in rows:
            if dataset is None or term["dataset"] == dataset:
                grouped[term["dataset"]].append({**term, "rank": 0})
        return tuple(
            term for source in DATASET_ORDER
            for term in sorted(grouped[source], key=lambda item: (item["label"].casefold(), item["id"]))
        )
    query_sequence = tuple(re.findall(r"[a-z0-9]+", query.casefold()))
    query_tokens = set(query_sequence)
    normalized_query = " ".join(query_sequence)
    grouped = defaultdict(list)
    offset = 0
    while offset < 2000:
        page = search_terms(projection_id, dataset=dataset, query=query, limit=50,
                            offset=offset, path=path)
        if not page:
            break
        for term in page:
            label_sequence = tuple(re.findall(r"[a-z0-9]+", term["label"].casefold()))
            code_sequence = tuple(re.findall(r"[a-z0-9]+", term["code"].casefold()))
            label_tokens, code_tokens = set(label_sequence), set(code_sequence)
            exact_matches = query_tokens & (label_tokens | code_tokens)
            if exact_matches:
                term["exact_query_matches"] = len(exact_matches)
                term["exact_phrase_match"] = any(
                    normalized_query in " ".join(sequence)
                    for sequence in (label_sequence, code_sequence)
                )
                grouped[term["dataset"]].append(term)
        offset += len(page)
        if len(page) < 50:
            break
    selected = []
    for source in DATASET_ORDER:
        rows = grouped[source]
        rows.sort(key=lambda item: (
            -item.get("exact_phrase_match", False),
            -item.get("exact_query_matches", 0), -item["rank"],
            item["label"].casefold(), item["id"],
        ))
        selected.extend(rows[:MAX_SOURCE_CANDIDATES])
    return tuple(selected)


def _monthly_coverage(catalogue, series, capture_id):
    if series.frequency != "monthly" or series.calendar != "calendar":
        return ()
    try:
        return catalogue.coverage(series, capture=capture_id).observed
    except (ValueError, KeyError):
        return ()


def _term_bindings(term, capture_id, catalogue):
    page = catalogue.series(
        SeriesFilter(term["dataset"], code=term["code"]),
        limit=50, offset=0, capture=capture_id,
    )
    return tuple(
        (series, _monthly_coverage(catalogue, series, capture_id))
        for series in page.series
    )


def _profile_key(series):
    if series.measure not in {"price", "index", "yoy"}:
        return None
    if series.measure == "price" and series.native_unit == "unknown":
        return None
    return (
        series.area.key, series.frequency, series.calendar, series.measure,
        series.base_year if series.measure == "yoy" else None,
    )


def _common_contiguous_levels(left_periods, right_periods):
    common = sorted(set(left_periods) & set(right_periods))
    if len(common) < MIN_COMMON_LEVELS:
        return ()
    def ordinal(period):
        match = re.fullmatch(r"(\d{4})-(\d{2})", period)
        if not match:
            return None
        year, month = map(int, match.groups())
        return year * 12 + month
    ordinals = tuple(ordinal(period) for period in common)
    if any(value is None for value in ordinals):
        return ()
    if any(right - left != 1 for left, right in zip(ordinals, ordinals[1:])):
        return ()
    return tuple(common)


def _opportunity_scores(terms, captures, catalogue):
    bindings = {}
    for term in terms:
        capture = captures.get(term["dataset"])
        if capture:
            bindings[term["id"]] = _term_bindings(term, capture, catalogue)

    members = defaultdict(list)
    for term_id, rows in bindings.items():
        for series, periods in rows:
            key = _profile_key(series)
            if key and periods:
                members[key].append((term_id, series, periods))

    partner_counts = Counter()
    longest_overlap = Counter()
    pair_reasons = defaultdict(list)
    for key, rows in members.items():
        rows.sort(key=lambda row: (row[0], row[1].id))
        for index, (left_term, left, left_periods) in enumerate(rows):
            for right_term, right, right_periods in rows[index + 1:]:
                if left_term == right_term or left.id == right.id:
                    continue
                common = _common_contiguous_levels(left_periods, right_periods)
                if not common:
                    continue
                pair_key = tuple(sorted((left_term, right_term)))
                pair_reasons[pair_key].append(len(common))
    for (left_term, right_term), overlaps in pair_reasons.items():
        partner_counts[left_term] += 1
        partner_counts[right_term] += 1
        longest_overlap[left_term] = max(longest_overlap[left_term], max(overlaps))
        longest_overlap[right_term] = max(longest_overlap[right_term], max(overlaps))

    return {
        term["id"]: {
            "compatible_term_pairs": partner_counts[term["id"]],
            "longest_common_months": longest_overlap[term["id"]],
            "basis": "native descriptors and calendar coverage only",
        }
        for term in terms
    }


def _card(term, opportunity):
    attributes = dict(term["attributes"])
    def decoded(key):
        value = attributes.get(key)
        if value is None:
            return None
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return value
    return {
        "term_handle": term["id"],
        "dataset": term["dataset"],
        "publisher_namespace": term["namespace"],
        "native_code": term["code"],
        "literal_label": term["label"],
        "parent_handle": term["parent_id"],
        "publisher_structure": {
            "parent_id": term["parent_id"],
            "taxonomy_level": attributes.get("taxonomy_level"),
            "source_attributes": attributes,
        },
        "underlying_concept": "unassigned_proposal",
        "product_facets": {
            "literal_native_labels": decoded("native_labels"),
            "family": "unknown_or_unstructured",
            "grade": "unknown_or_unstructured",
            "variety": "unknown_or_unstructured",
            "brand": "unknown_or_unstructured",
            "product_form": "unknown_or_unstructured",
        },
        "statistical_scope_facets": {
            "geography_levels": decoded("geography_levels"),
            "measures": decoded("measurements"),
            "units": decoded("units"),
            "taxonomy_level": attributes.get("taxonomy_level"),
        },
        "evidence_handle": term["evidence_id"],
        "retrieval_rank": term.get("rank", 0),
        "retrieval_relevance": {
            "exact_phrase_match": bool(term.get("exact_phrase_match", False)),
            "exact_query_token_matches": term.get("exact_query_matches", 0),
            "lexical_rank": term.get("rank", 0),
        },
        "coverage_opportunity": opportunity[term["id"]],
    }


def _diverse_order(terms, opportunities, *, page_size=DEFAULT_PAGE_SIZE,
                   source_limit=DEFAULT_SOURCE_LIMIT):
    def key(term):
        score = opportunities[term["id"]]
        return (
            -term.get("exact_phrase_match", False),
            -term.get("exact_query_matches", 0),
            -term.get("rank", 0),
            -score["compatible_term_pairs"],
            -score["longest_common_months"],
            DATASET_ORDER.index(term["dataset"]) if term["dataset"] in DATASET_ORDER else 99,
            term["label"].casefold(),
            term["id"],
        )

    ranked = sorted(terms, key=key)
    pages = []
    remaining = list(ranked)
    while remaining:
        page = []
        source_counts = Counter()
        for _ in range(page_size):
            index = next((index for index, term in enumerate(remaining)
                          if source_counts[term["dataset"]] < source_limit), None)
            if index is None:
                break
            term = remaining.pop(index)
            page.append(term)
            source_counts[term["dataset"]] += 1
        if not page:
            break
        pages.append(tuple(page))
    return tuple(pages)


def search_frontier(projection_id, *, query="", dataset=None, limit=12, offset=0,
                    source_limit=4, path=STORE, catalogue=None):
    """Return a ranked diverse page plus a stable row-count continuation offset.

    Candidate coverage uses descriptors and observed calendar keys, never numeric values.
    Native series remain distinct inside each source-term group.
    """
    if (not isinstance(query, str) or len(query) > 120 or
            type(limit) is not int or not 1 <= limit <= 12 or
            type(offset) is not int or offset < 0 or
            type(source_limit) is not int or not 1 <= source_limit <= limit):
        raise ValueError("Invalid semantic frontier page.")
    terms = _term_candidates(projection_id, query, dataset=dataset, path=path)
    captures = _projection_captures(projection_id, path)
    catalogue = catalogue or EconomicCatalogue()
    opportunities = _opportunity_scores(terms, captures, catalogue)
    ordered_pages = _diverse_order(terms, opportunities, page_size=limit,
                                   source_limit=source_limit)
    page_offsets = [0]
    for ordered_page in ordered_pages:
        page_offsets.append(page_offsets[-1] + len(ordered_page))
    if offset not in page_offsets:
        raise ValueError("Frontier continuation offset is not a page boundary for this query.")
    page_index = page_offsets.index(offset)
    selected = ordered_pages[page_index] if page_index < len(ordered_pages) else ()
    next_offset = page_offsets[page_index + 1] if page_index + 1 < len(ordered_pages) else None
    consumed = page_offsets[page_index + 1] if selected else offset
    return {
        "projection_id": projection_id,
        "query": query,
        "offset": offset,
        "limit": limit,
        "terms": tuple(_card(term, opportunities) for term in selected),
        "returned": len(selected),
        "next_offset": next_offset,
        "candidate_count": len(terms),
        "source_counts": dict(sorted(Counter(term["dataset"] for term in selected).items())),
        "unvisited_opportunities": max(0, len(terms) - consumed),
        "selection_policy": {
            "version": "frontier-v1",
            "candidate_cap_per_source": MAX_SOURCE_CANDIDATES,
            "exact_query_token_required": bool(query.strip()),
            "source_limit_per_page": source_limit,
            "opportunity_floor_months": MIN_COMMON_LEVELS,
            "ranking_inputs": ("exact_phrase_match", "exact_query_token_matches", "lexical_rank",
                               "compatible_term_pairs", "same_geography", "frequency", "calendar",
                               "measure", "common_observed_months"),
            "numeric_values_read": False,
        },
    }
