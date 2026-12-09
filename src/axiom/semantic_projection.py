"""Publisher-grounded structural projection and capture-pinned lazy bindings."""
from dataclasses import asdict
from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3

from src.axiom.data import QueryError
from src.axiom.economic_catalogue import EconomicCatalogue, SeriesFilter
from src.axiom.economic_model import Geography
from src.axiom.economic_store import STORE as ECONOMIC_STORE, reader as economic_reader
from src.discovery.fixtures import STORE as CPI_STORE
from src.axiom.semantic_contracts import (
    EvidenceRef, NativeBinding, ProjectionReceipt, SCHEMA_VERSION, SourceTerm, canonical, digest,
)
from src.axiom.semantic_store import (
    STORE as SEMANTIC_STORE, latest_projection, projection_terms, put_projection,
    revalidate_dependencies, writer,
)

PROJECTION_VERSION = "phase9c2-structure-v2"
SOURCE_NAMESPACES = {
    "cpi": "mospi-cpi-category",
    "wpi": "mospi-wpi-category",
    "kerala_market": "kerala-des-market-item",
    "kerala_des": "kerala-des-state-item",
    "kerala_agriculture": "kerala-agriculture-table-item",
    "ppac": "ppac-fuel",
}
DATASET_IDS = tuple(SOURCE_NAMESPACES)


def _capture_manifest(catalogue):
    rows = []
    missing = []
    infos = {item.id: item for item in catalogue.datasets()}
    for dataset in DATASET_IDS:
        info = infos.get(dataset)
        captures = catalogue.captures(dataset) if info and info.available else ()
        capture = captures[-1].id if captures else None
        if capture is None:
            missing.append(dataset)
        artifacts = ()
        if capture and dataset not in {"cpi", "ppac"}:
            artifacts = catalogue.capture_artifacts(dataset, capture)
        artifact_digest = digest(tuple((item["id"], item["digest"]) for item in artifacts))
        rows.append((dataset, capture, len(captures), len(artifacts), artifact_digest))
    return tuple(rows), tuple(missing)


def _evidence(dataset, capture, locator, content):
    item = EvidenceRef.create(dataset, capture, "official_catalogue_metadata", locator, content)
    return item


def _add_term(terms, edges, dataset, capture, code, label, attributes, *, parent_code=None, locator=None):
    namespace = SOURCE_NAMESPACES[dataset]
    parent = SourceTerm.create(dataset, namespace, parent_code, parent_code).id if parent_code else None
    evidence = _evidence(dataset, capture, locator or f"native-code:{code}",
                         (("code", code), ("label", label), *attributes))
    terms[SourceTerm.create(dataset, namespace, code, label, parent_id=parent,
                             attributes=attributes, evidence_id=evidence.id).id] = (
        SourceTerm.create(dataset, namespace, code, label, parent_id=parent,
                          attributes=attributes, evidence_id=evidence.id), evidence)
    if parent:
        edges.add((SourceTerm.create(dataset, namespace, code, label).id, parent))
    return SourceTerm.create(dataset, namespace, code, label).id


def _descriptor_terms(dataset, capture, path, terms, structural):
    for index, (code, label) in enumerate(path):
        parent = path[index - 1][0] if index else None
        term_id = _add_term(terms, structural, dataset, capture, code, label,
                            (("taxonomy_level", str(index)),), parent_code=parent,
                            locator=f"publisher-category:{code}")
    return term_id if path else None


def _project_cpi(capture, terms, structural):
    uri = CPI_STORE.as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        rows = db.execute("SELECT code,level,label,parent_code FROM category ORDER BY code").fetchall()
    for code, level, label, parent in rows:
        _add_term(terms, structural, "cpi", capture, code, label,
                  (("taxonomy_level", level),), parent_code=parent,
                  locator=f"mospi-cpi-category:{code}")


def _project_stored(dataset, capture, terms, structural):
    if not ECONOMIC_STORE.is_file():
        return 0
    grouped = {}
    with economic_reader(ECONOMIC_STORE) as db:
        rows = db.execute(
            "SELECT s.code,s.label,s.definition FROM series s WHERE s.dataset=? AND EXISTS "
            "(SELECT 1 FROM observation o WHERE o.series_id=s.id AND o.capture_id=?) ORDER BY s.code,s.id",
            (dataset, capture),
        )
        for code, label, raw in rows:
            definition = json.loads(raw)
            entry = grouped.setdefault(code, {"labels": set(), "definitions": []})
            entry["labels"].add(label)
            entry["definitions"].append(definition)
    for code, entry in grouped.items():
        labels = sorted(entry["labels"])
        attrs = tuple(sorted({
            ("native_labels", canonical(labels)),
            ("measurements", canonical(sorted({item["measure"] for item in entry["definitions"]}))),
            ("units", canonical(sorted({item["unit"] for item in entry["definitions"]}))),
            ("geography_levels", canonical(sorted({item["area"]["level"] for item in entry["definitions"]}))),
        }))
        label = labels[0] if len(labels) == 1 else " / ".join(labels)
        if dataset == "wpi":
            for definition in entry["definitions"]:
                _descriptor_terms(dataset, capture, tuple(map(tuple, definition.get("category_path", ()))),
                                  terms, structural)
        else:
            _add_term(terms, structural, dataset, capture, code, label, attrs,
                      locator=f"publisher-series-code:{code}")
    with economic_reader(ECONOMIC_STORE) as db:
        return db.execute(
            "SELECT count(*) FROM series s WHERE s.dataset=? AND EXISTS "
            "(SELECT 1 FROM observation o WHERE o.series_id=s.id AND o.capture_id=?)",
            (dataset, capture),
        ).fetchone()[0]


def _series_count(dataset, capture, catalogue):
    if dataset in {"cpi", "ppac"}:
        if dataset == "ppac":
            page = catalogue.series(SeriesFilter(dataset), limit=200, capture=capture)
            if page.next_offset is not None:
                raise QueryError("PPAC series coverage exceeds the bounded count query.")
            return len(page.series)
        uri = CPI_STORE.as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as db:
            row = db.execute("""
                SELECT count(*) FROM (
                    SELECT c.code,o.geography_id,o.sector_id,o.base_year,o.series,m.measure
                    FROM observation o
                    JOIN category c ON c.code=o.category_code
                    CROSS JOIN (SELECT 'index' AS measure UNION ALL SELECT 'yoy') m
                    WHERE o.base_year=2024
                    GROUP BY c.code,o.geography_id,o.sector_id,o.base_year,o.series,m.measure
                    HAVING (m.measure='index' AND max(o.index_centi IS NOT NULL))
                        OR (m.measure='yoy' AND max(o.yoy_centi IS NOT NULL))
                )
            """).fetchone()
        return row[0]
    if not ECONOMIC_STORE.is_file():
        return 0
    with economic_reader(ECONOMIC_STORE) as db:
        return db.execute("SELECT count(*) FROM series WHERE dataset=?", (dataset,)).fetchone()[0]


def project(catalogue=None, *, path=SEMANTIC_STORE):
    """Project available publisher structure without materialising every native series."""
    catalogue = catalogue or EconomicCatalogue()
    with writer(path):
        pass
    previous_projection = latest_projection(path)
    previous_terms = (projection_terms(previous_projection["id"], path)
                      if previous_projection else ())
    manifest, missing = _capture_manifest(catalogue)
    manifest_digest = digest((PROJECTION_VERSION, manifest))
    projection_id = "projection:" + manifest_digest
    terms = {}
    structural = set()
    for dataset, capture, _, _, _ in manifest:
        if not capture:
            continue
        if dataset == "cpi":
            _project_cpi(capture, terms, structural)
        elif dataset == "ppac":
            for code in ("diesel", "petrol"):
                _add_term(terms, structural, dataset, capture, code, code.title(),
                          (("native_measure", "retail fuel price"),), locator=f"ppac-fuel:{code}")
        else:
            _project_stored(dataset, capture, terms, structural)
    created = datetime.now(timezone.utc).isoformat()
    receipt = ProjectionReceipt(
        projection_id, SCHEMA_VERSION, created, manifest_digest, manifest, len(terms),
        len(structural), missing,
    )
    put_projection(receipt, (item[0] for item in terms.values()),
                   (item[1] for item in terms.values()), path)
    change = refresh_diff(previous_terms, (item[0] for item in terms.values())) if previous_projection else {
        "added": (), "changed": (), "removed": (),
    }
    available_captures = {
        dataset: tuple(item.id for item in catalogue.captures(dataset))
        for dataset in DATASET_IDS
    }
    revalidate_dependencies(
        receipt.id, changed=(*change["changed"], *change["removed"]),
        missing_datasets=missing, available_captures=available_captures, path=path,
    )
    series_counts = {
        dataset: _series_count(dataset, capture, catalogue)
        for dataset, capture, _, _, _ in manifest if capture
    }
    return receipt, {**{dataset: {"terms": sum(1 for term, _ in terms.values() if term.dataset == dataset),
                                  "series": series_counts.get(dataset, 0),
                                  "capture_id": capture,
                                  "status": "projected" if capture else "missing"}
                     for dataset, capture, _, _, _ in manifest}}


def _selector(series):
    area = {"level": series.area.level, "path": series.area.path}
    return {
        "dataset": series.dataset, "code": series.code, "area": area, "measure": series.measure,
        "unit": series.unit, "frequency": series.frequency, "population": series.population,
        "native_edition": series.native_edition, "base_year": series.base_year,
    }


def selector_filter(data):
    value = dict(data)
    if value.get("area"):
        value["area"] = Geography(value["area"]["level"], tuple(value["area"]["path"]))
    from src.axiom.economic_catalogue import SeriesFilter
    return SeriesFilter(**value)


def list_bindings(term, capture_id, catalogue=None, *, limit=12, offset=0):
    """Resolve one source term to a bounded page of exact series descriptors."""
    catalogue = catalogue or EconomicCatalogue()
    if type(limit) is not int or not 1 <= limit <= 50 or type(offset) is not int or offset < 0:
        raise QueryError("Invalid native binding page.")
    page = catalogue.series(SeriesFilter(term["dataset"], code=term["code"]),
                            limit=limit, offset=offset, capture=capture_id)
    result = []
    for series in page.series:
        selector = _selector(series)
        binding = NativeBinding(
            series.dataset, series.id, capture_id, selector,
            digest(asdict(series)),
        )
        result.append(binding)
    return tuple(result), page.next_offset


def resolve_binding(binding, catalogue=None):
    """Resolve a recorded selector then verify native ID and pinned capture."""
    catalogue = catalogue or EconomicCatalogue()
    capture = catalogue._capture(binding.dataset, binding.capture_id)
    if capture != binding.capture_id:
        raise QueryError("The native binding capture changed.")
    series = catalogue.resolve(selector_filter(binding.selector), capture=capture)
    if series.dataset != binding.dataset or series.id != binding.series_id:
        raise QueryError("Native series identity differs from the recorded binding.")
    if digest(asdict(series)) != binding.descriptor_digest:
        raise QueryError("Native series descriptor changed for the recorded binding.")
    return series


def resolve_stored_binding(projection_id, term_id, binding, catalogue=None, *, path=None):
    from src.axiom.semantic_store import put_binding
    catalogue = catalogue or EconomicCatalogue()
    series = resolve_binding(binding, catalogue)
    put_binding(projection_id, term_id, binding, path)
    return series


def refresh_diff(previous, current_terms):
    """Classify a capture refresh without rewriting published history."""
    new = {item.id: item for item in current_terms}
    old = {item["id"]: item for item in previous}
    added, changed, removed = [], [], []
    for term_id, item in new.items():
        prior = old.get(term_id)
        if prior is None:
            added.append(term_id)
        elif (item.label != prior["label"] or
              canonical(item.attributes) != canonical(prior["attributes"]) or
              item.parent_id != prior["parent_id"]):
            changed.append(term_id)
    removed.extend(set(old) - set(new))
    return {"added": tuple(sorted(added)), "changed": tuple(sorted(changed)),
            "removed": tuple(sorted(removed))}
