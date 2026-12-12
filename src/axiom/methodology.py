"""A pinned, bounded official methodology collection for semantic claims."""
import json

from src.axiom.semantic_contracts import EvidenceRef
from src.discovery.fixtures import ROOT

AUTHORITY = "official_publisher_methodology"
RELATION = "documented_price_source"
FUEL_CODES = {"07.2.2.2.1.01": "petrol", "07.2.2.1.1.01": "diesel"}
SOURCE_SCOPE = {
    "authority_scope": "publisher-level source navigation",
    "cpi_base": "2024=100",
    "applicability": "fuel item retail price sourcing",
    "lineage": "individual observations and input tables unverified",
}


def passages():
    return json.loads((ROOT / "artifacts/final-bridge/methodology.json").read_text())


def evidence_for(passage, capture):
    """Bind the independent document locator and SHA to the relevant projection capture."""
    return EvidenceRef.create(
        passage["dataset"], capture, AUTHORITY, passage["locator"],
        ((key, value) for key, value in passage.items() if key not in {"dataset", "locator"}),
    )


def matches_passage(evidence):
    return any(
        evidence_for(passage, evidence["capture_id"]).id == evidence["id"]
        for passage in passages()
    )


def matched_fuel(left, right):
    return (left and right and left["dataset"] == "cpi" and right["dataset"] == "ppac"
            and FUEL_CODES.get(left["code"]) == right["code"])
