"""Post-search retrieval from pinned official documents."""
from src.discovery.fixtures import ROOT, digest
from src.releases import layout_pages

PUBLICATIONS = ROOT / "data/raw/publications"


def citation(filename, url, snippet_marker, section):
    path = PUBLICATIONS / filename
    for i, page in enumerate(layout_pages(path), 1):
        page = " ".join(page.split())
        if snippet_marker in page:
            position = page.index(snippet_marker)
            return {"url": url + f"#page={i}", "snapshot_path": str(path.relative_to(ROOT)),
                    "sha256": digest(path), "page": i, "section": section,
                    "found_text": " ".join(page[position:].split()[:20])}
    raise ValueError(f"Pinned edition lacks evidence anchor: {filename} / {snippet_marker}")


def retrieve():
    october = "https://mospi.gov.in/uploads/latestreleasesfiles/1794480048335-Press%20Release%20of%20CPI%20for%20October%202026%20.pdf"
    launch = "https://www.mospi.gov.in/uploads/latestreleasesfiles/1770893247472-Press%20Relase%20of%20CPI%20for%20Jan26.pdf"
    methods = "https://mospi.gov.in/uploads/documents/documents/1769772756099-1769670534541-Export_report_CPI_%281%29.pdf"
    return {
        "official_temporal": {
            "reviewed_candidate": "relative:12:100",
            "evidence": [citation("launch.pdf", launch, "Inflation is calculated as the year-on-year percentage change", "CPI launch FAQ"),
                         citation("october.pdf", october, "actual index values without rounding", "Rounding note")],
            "basis": "The official release specifies year-over-year comparison and unrounded input. "
                     "The standard percentage change is the compatible interpretation tested on the blocked holdout.",
        },
        "official_hierarchy": {
            "reviewed_candidate": "weighted_mean",
            "evidence": [citation("methodology.pdf", methods, "4.6.2.4 In practice", "Expert Group §§4.6.2.4–5")],
            "basis": "Method text specifies a weighted arithmetic mean for higher-level aggregation.",
        },
    }
