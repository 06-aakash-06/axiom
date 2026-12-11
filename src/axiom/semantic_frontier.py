"""Deterministic, diverse semantic and statistical opportunity retrieval."""
from collections import Counter, defaultdict
from hashlib import sha256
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
CATALOGUE_FRAME_LIMIT_PER_SOURCE = 12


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


def _decoded_attributes(term):
    values = term.get("attributes", {})
    if not isinstance(values, dict):
        values = dict(values)
    decoded = {}
    for key, value in values.items():
        try:
            decoded[key] = json.loads(value) if isinstance(value, str) else value
        except (TypeError, json.JSONDecodeError):
            decoded[key] = value
    return decoded


def _label_stratum(label):
    """A sampling key only; never a claim that two native labels are equivalent."""
    value = re.sub(r"\s*\([^()]*\)\s*$", "", str(label).casefold()).strip()
    return " ".join(re.findall(r"[a-z0-9]+", value))


def _catalogue_seed_pool(projection_id, *, path=STORE,
                         per_source_limit=CATALOGUE_FRAME_LIMIT_PER_SOURCE):
    """Bound an unprompted catalogue survey before doing coverage comparisons."""
    all_terms = projection_terms(projection_id, path)
    grouped = defaultdict(list)
    product_groups = defaultdict(list)
    totals = Counter()
    for term in all_terms:
        dataset = term["dataset"]
        totals[dataset] += 1
        product_groups[_label_stratum(term["label"])].append(term)
        attributes = _decoded_attributes(term)
        measurements = attributes.get("measurements", ())
        units = attributes.get("units", ())
        geography_levels = attributes.get("geography_levels", ())
        if isinstance(measurements, str):
            measurements = (measurements,)
        if isinstance(units, str):
            units = (units,)
        if isinstance(geography_levels, str):
            geography_levels = (geography_levels,)
        key = (
            dataset,
            str(attributes.get("taxonomy_level", "unspecified")),
            tuple(sorted(map(str, measurements or ()))),
            tuple(sorted(map(str, geography_levels or ()))),
            _label_stratum(term["label"]),
            tuple(sorted(map(str, units or ()))),
        )
        grouped[key].append(term)

    selected = []
    selected_counts = Counter()
    sources = tuple(DATASET_ORDER) + tuple(sorted(set(totals) - set(DATASET_ORDER)))
    selected_ids = set()
    # First retain cross-publisher product-label neighbourhoods as sampling clues.
    # They do not assert shared concept identity and never replace exact native IDs.
    cross_source_groups = [
        (family, rows) for family, rows in product_groups.items()
        if len({item["dataset"] for item in rows}) > 1
    ]
    cross_source_groups.sort(key=lambda item: sha256(
        (projection_id + "\x1fproduct\x1f" + item[0]).encode("utf-8")
    ).hexdigest())
    for family, rows in cross_source_groups:
        for source in sources:
            candidates = sorted((item for item in rows if item["dataset"] == source),
                                key=lambda term: (term.get("code", ""), term["id"]))
            if candidates and selected_counts[source] < per_source_limit:
                selected.append(candidates[0])
                selected_ids.add(candidates[0]["id"])
                selected_counts[source] += 1
    for source in sources:
        keys = [key for key in grouped if key[0] == source]
        keys.sort(key=lambda key: sha256(
            (projection_id + "\x1f" + json.dumps(key[1:], ensure_ascii=False,
                                                  separators=(",", ":"))).encode("utf-8")
        ).hexdigest())
        rows_by_key = {
            key: sorted(grouped[key], key=lambda term: (
                str(term.get("code", "")).casefold(),
                str(term.get("label", "")).casefold(), term["id"],
            )) for key in keys
        }
        while selected_counts[source] < per_source_limit:
            added = False
            for key in keys:
                rows = rows_by_key[key]
                available = [term for term in rows if term["id"] not in selected_ids]
                if available:
                    selected.append(available[0])
                    selected_ids.add(available[0]["id"])
                    selected_counts[source] += 1
                    added = True
                    if selected_counts[source] == per_source_limit:
                        break
            if not added:
                break
    frame_counts = Counter(term["dataset"] for term in selected)
    return tuple({**term, "rank": 0} for term in selected), {
        "method": "projection_seeded_round_robin_v1",
        "dimensions": ("source", "native_product_label_stratum", "taxonomy_level",
                       "measurement", "unit", "geography_levels"),
        "semantic_equivalence_claimed": False,
        "per_source_frame_limit": per_source_limit,
        "catalogue_term_count": len(all_terms),
        "frame_term_count": len(selected),
        "unvisited_outside_frame": max(0, len(all_terms) - len(selected)),
        "catalogue_counts_by_source": dict(sorted(totals.items())),
        "frame_counts_by_source": dict(sorted(frame_counts.items())),
    }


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
    label_sources = defaultdict(set)
    for term in terms:
        label_sources[_label_stratum(term["label"])].add(term["dataset"])
    native_label_cross_source_candidates = {
        term["id"]: len(label_sources[_label_stratum(term["label"])] - {term["dataset"]})
        for term in terms
    }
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
    cross_source_partners = defaultdict(set)
    exact_label_cross_source_partners = defaultdict(set)
    compatible_strata = defaultdict(set)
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
                compatible_strata[left_term].add(key)
                compatible_strata[right_term].add(key)
                left_native = next(term for term in terms if term["id"] == left_term)
                right_native = next(term for term in terms if term["id"] == right_term)
                if left_native["dataset"] != right_native["dataset"]:
                    cross_source_partners[left_term].add(right_term)
                    cross_source_partners[right_term].add(left_term)
                    if _label_stratum(left_native["label"]) == _label_stratum(right_native["label"]):
                        exact_label_cross_source_partners[left_term].add(right_term)
                        exact_label_cross_source_partners[right_term].add(left_term)
    for (left_term, right_term), overlaps in pair_reasons.items():
        partner_counts[left_term] += 1
        partner_counts[right_term] += 1
        longest_overlap[left_term] = max(longest_overlap[left_term], max(overlaps))
        longest_overlap[right_term] = max(longest_overlap[right_term], max(overlaps))

    return {
        term["id"]: {
            "compatible_term_pairs": partner_counts[term["id"]],
            "longest_common_months": longest_overlap[term["id"]],
            "cross_source_term_pairs": len(cross_source_partners[term["id"]]),
            "exact_native_label_cross_source_pairs": len(exact_label_cross_source_partners[term["id"]]),
            "exact_native_label_cross_source_candidates": native_label_cross_source_candidates[term["id"]],
            "geography_measurement_profile_strata": len(compatible_strata[term["id"]]),
            "basis": "native descriptors and observed calendar keys only",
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
        "sampling_strata": {
            "source": term["dataset"],
            "native_product_label_key": _label_stratum(term["label"]),
            "native_label_key_is_not_a_semantic_mapping": True,
            "taxonomy_level": decoded("taxonomy_level"),
            "measurements": decoded("measurements"),
            "units": decoded("units"),
            "geography_levels": decoded("geography_levels"),
        },
    }


def _diverse_order(terms, opportunities, *, page_size=DEFAULT_PAGE_SIZE,
                   source_limit=DEFAULT_SOURCE_LIMIT, product_limit=None,
                   prioritize_cross_source=False):
    def key(term):
        score = opportunities[term["id"]]
        return (
            -term.get("exact_phrase_match", False),
            -term.get("exact_query_matches", 0),
            -term.get("rank", 0),
            (-opportunities[term["id"]].get("exact_native_label_cross_source_candidates", 0)
             if prioritize_cross_source else 0),
            (-opportunities[term["id"]].get("exact_native_label_cross_source_pairs", 0)
             if prioritize_cross_source else 0),
            (-opportunities[term["id"]].get("cross_source_term_pairs", 0)
             if prioritize_cross_source else 0),
            -score["compatible_term_pairs"],
            -score.get("geography_measurement_profile_strata", 0),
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
        product_counts = Counter()
        for _ in range(page_size):
            index = next((index for index, term in enumerate(remaining)
                          if source_counts[term["dataset"]] < source_limit
                          and (product_limit is None or product_counts[
                              (term["dataset"], _label_stratum(term["label"]))
                          ] < product_limit)), None)
            if index is None:
                break
            term = remaining.pop(index)
            page.append(term)
            source_counts[term["dataset"]] += 1
            product_counts[(term["dataset"], _label_stratum(term["label"]))] += 1
        if not page:
            break
        pages.append(tuple(page))
    return tuple(pages)


def search_frontier(projection_id, *, query="", dataset=None, limit=12, offset=0,
                    source_limit=4, product_limit=None, path=STORE, catalogue=None,
                    include_catalogue_candidate_frame=False):
    """Return a ranked diverse page plus a stable row-count continuation offset.

    Candidate coverage uses descriptors and observed calendar keys, never numeric values.
    Native series remain distinct inside each source-term group.
    """
    if (not isinstance(query, str) or len(query) > 120 or
            type(limit) is not int or not 1 <= limit <= 12 or
            type(offset) is not int or offset < 0 or
            type(source_limit) is not int or not 1 <= source_limit <= limit or
            type(include_catalogue_candidate_frame) is not bool or
            (include_catalogue_candidate_frame and query.strip())):
        raise ValueError("Invalid semantic frontier page.")
    catalogue_frame = None
    if query.strip():
        terms = _term_candidates(projection_id, query, dataset=dataset, path=path)
    else:
        terms, catalogue_frame = _catalogue_seed_pool(projection_id, path=path)
    captures = _projection_captures(projection_id, path)
    catalogue = catalogue or EconomicCatalogue()
    opportunities = _opportunity_scores(terms, captures, catalogue)
    ordered_pages = _diverse_order(terms, opportunities, page_size=limit,
                                   source_limit=source_limit, product_limit=product_limit,
                                   prioritize_cross_source=not bool(query.strip()))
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
        "catalogue_candidate_frame_terms": (
            tuple(_card(term, opportunities) for term in terms)
            if include_catalogue_candidate_frame else ()
        ),
        "catalogue_candidate_frame_counts_by_source": (
            (catalogue_frame or {}).get("frame_counts_by_source", {})
            if include_catalogue_candidate_frame else {}
        ),
        "returned": len(selected),
        "next_offset": next_offset,
        "candidate_count": len(terms),
        "catalogue_frame": catalogue_frame,
        "catalogue_frame_unvisited": (max(0, len(terms) - consumed)
                                      if catalogue_frame else None),
        "source_counts": dict(sorted(Counter(term["dataset"] for term in selected).items())),
        "unvisited_opportunities": max(0, len(terms) - consumed),
        "selection_policy": {
            "version": "frontier-v1",
            "candidate_cap_per_source": MAX_SOURCE_CANDIDATES,
            "catalogue_frame": catalogue_frame,
            "exact_query_token_required": bool(query.strip()),
            "source_limit_per_page": source_limit,
            "product_limit_per_source_per_page": product_limit,
            "opportunity_floor_months": MIN_COMMON_LEVELS,
            "ranking_inputs": ("exact_phrase_match", "exact_query_token_matches", "lexical_rank",
                               "compatible_term_pairs", "same_geography", "frequency", "calendar",
                               "measure", "common_observed_months"),
            "numeric_values_read": False,
        },
    }
