#!/usr/bin/env python3
"""Small, reproducible, credential-free official-source probes for Axiom Phase 6A.

Uses normal TLS verification, GET only, bounded timeouts and 2 MiB responses.
It never retries, submits a login/CAPTCHA form, or uses an API key.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import argparse
import re
import subprocess
import sys
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "samples"
METADATA = ROOT / "metadata"
SAMPLES.mkdir(exist_ok=True)
METADATA.mkdir(exist_ok=True)
MAX_BYTES = 2 * 1024 * 1024
def fetch(name: str, url: str, params: dict | None = None) -> dict:
    captured_at = datetime.now(timezone.utc).isoformat()
    request_url = url + ("?" + urlencode(params, doseq=True) if params else "")
    command = ["curl", "--silent", "--show-error", "--max-time", "18",
               "--max-filesize", str(MAX_BYTES), "--user-agent",
               "AxiomPhase6AResearch/1.0 (public-statistics feasibility; no credentials)",
               "--header", "Accept: application/json,text/html,application/pdf,*/*",
               "--dump-header", "-", request_url, "--write-out",
               "\nAXIOM_STATUS=%{http_code}\nAXIOM_URL=%{url_effective}\nAXIOM_TYPE=%{content_type}\n"]
    result = subprocess.run(command, capture_output=True, check=False)
    raw = result.stdout
    marker = b"\nAXIOM_STATUS="
    at = raw.rfind(marker)
    meta = {
        "name": name,
        "requested_at_utc": captured_at,
        "method": "GET",
        "source_url": url,
        "request_url": request_url,
        "credential_state": "no credentials or API key supplied",
        "tls_verification": "curl default certificate verification enabled",
        "timeout_seconds": 18,
        "response_byte_limit": MAX_BYTES,
    }
    if result.returncode != 0 or at < 0:
        meta.update({
            "curl_exit_code": result.returncode,
            "error": result.stderr.decode("utf-8", "replace").strip(),
            "capture": "failed",
        })
    else:
        prefix, trailer = raw[:at], raw[at + len(marker):].decode("utf-8", "replace")
        header_end = prefix.find(b"\r\n\r\n")
        sep = 4
        if header_end < 0:
            header_end, sep = prefix.find(b"\n\n"), 2
        header_text = prefix[:header_end].decode("iso-8859-1", "replace") if header_end >= 0 else ""
        content = prefix[header_end + sep:] if header_end >= 0 else prefix
        fields = dict(re.findall(r"(?m)^AXIOM_(STATUS|URL|TYPE)=(.*)$", "AXIOM_STATUS=" + trailer))
        selected = {}
        for line in header_text.splitlines()[1:]:
            if ":" in line:
                key, value = line.split(":", 1)
                if key.lower() in {"date", "last-modified", "etag", "cache-control", "retry-after"}:
                    selected[key] = value.strip()
        meta.update({
            "http_status": int(fields.get("STATUS", "0")),
            "final_url": fields.get("URL", request_url),
            "content_type": fields.get("TYPE"),
            "response_bytes": len(content),
            "sha256": sha256(content).hexdigest(),
            "selected_headers": selected,
            "capture": "complete",
        })
        if len(content) <= MAX_BYTES:
            content_type = (meta["content_type"] or "").lower()
            suffix = ".json" if "json" in content_type else ".pdf" if "pdf" in content_type else ".csv" if "csv" in content_type else ".html"
            path = SAMPLES / f"{name}{suffix}"
            path.write_bytes(content)
            meta["sample_path"] = str(path.relative_to(ROOT))
        else:
            meta["capture"] = "aborted at response byte limit"
    (METADATA / f"{name}.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    with (ROOT / "logs" / "requests.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(meta, ensure_ascii=False) + "\n")
    print(name, meta.get("http_status"), meta.get("capture"), meta.get("response_bytes", meta.get("error", "")))
    return meta


def main() -> None:
    probes = [
        ("mospi_wpi_filters_2022_23", "https://api.mospi.gov.in/api/wpi/getWpiData", {"base_year": "2022-23"}),
        ("mospi_wpi_onion_2025_26", "https://api.mospi.gov.in/api/wpi/getWpiRecords", {
            "base_year": "2022-23", "year": "2025,2026", "month_code": ",".join(map(str, range(1, 13))),
            "item_code": "1101020103", "limit": 100, "page": 1,
        }),
        ("mospi_wpi_brinjal_2025_26", "https://api.mospi.gov.in/api/wpi/getWpiRecords", {
            "base_year": "2022-23", "year": "2025,2026", "month_code": ",".join(map(str, range(1, 13))),
            "item_code": "1101020104", "limit": 100, "page": 1,
        }),
        ("mospi_wpi_crude_2025_26", "https://api.mospi.gov.in/api/wpi/getWpiRecords", {
            "base_year": "2022-23", "year": "2025,2026", "month_code": ",".join(map(str, range(1, 13))),
            "item_code": "1204010001", "limit": 100, "page": 1,
        }),
        ("mospi_iip_general_oct_2025_26", "https://api.mospi.gov.in/api/iip/getIIPData", {
            "base_year": "2022-23", "frequency": "Monthly", "year": "2025,2026",
            "month_code": "10", "type": "General", "Format": "JSON", "limit": 10,
        }),
        ("mospi_sppi_freight_filters", "https://api.mospi.gov.in/api/sppi/get-filters", {"sppi_code": 8}),
        ("mospi_nas_indicators", "https://api.mospi.gov.in/api/nas/getNasIndicatorList", None),
        ("ogd_agmarknet_api_no_key", "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070", {
            "format": "json", "limit": 5, "offset": 0,
            "filters[State]": "Tamil Nadu", "filters[Commodity]": "Onion",
        }),
        ("ogd_variety_api_no_key", "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070", {
            "format": "json", "limit": 5, "offset": 0,
            "filters[State]": "Kerala", "filters[Commodity]": "Brinjal",
        }),
        ("agmarknet_portal", "https://agmarknet.gov.in/", None),
        ("agmarknet_search", "https://agmarknet.gov.in/SearchCmmMkt.aspx", None),
        ("agmarknet_search_www", "https://www.agmarknet.gov.in/SearchCmmMkt.aspx", None),
        ("dca_retail_daily", "https://fcainfoweb.nic.in/Reports/DB/DBprices.aspx", None),
        ("dca_wholesale_daily", "https://fcainfoweb.nic.in/Reports/DB/DBprices_W.aspx", None),
        ("dca_report_menu", "https://fcainfoweb.nic.in/reports/report_menu_web.aspx", None),
        ("nhb_price_arrival_index", "https://www.nhb.gov.in/events/statistics/price-arrival-statistics.html", None),
        ("nhb_area_production_index", "https://nhb.gov.in/statistics/area-production-statistics.html", None),
        ("kerala_prices_methodology", "https://www.ecostat.kerala.gov.in/page/Prices", None),
        ("kerala_onion_current_daily", "https://ecostat.kerala.gov.in/data-subset/571", None),
        ("kerala_monthly_essential_dataset_page4", "https://ecostat.kerala.gov.in/dataset/86?page=4", None),
        ("kerala_monthly_essential_search_onion", "https://ecostat.kerala.gov.in/dataset/86?search=onion", None),
        ("kerala_monthly_essential_search_brinjal", "https://ecostat.kerala.gov.in/dataset/86?search=brinjal", None),
        ("kerala_monthly_essential_dataset_download", "https://ecostat.kerala.gov.in/dataset-download/86", None),
        ("kerala_onion_current_daily_download", "https://ecostat.kerala.gov.in/subset-download/571", None),
        ("kerala_onion_small_timeseries_2022_24", "https://ecostat.kerala.gov.in/data-subset/587", None),
        ("kerala_earas_crop_stats_dataset", "https://ecostat.kerala.gov.in/dataset/28", None),
        ("kerala_agriculture_stats_2024_25_publication", "https://ecostat.kerala.gov.in/publication-detail/agricultural-statistics-2024-25", None),
        ("kerala_retail_essentials_2025_publication", "https://ecostat.kerala.gov.in/publication-detail/retail-prices-of-essential-commodities", None),
        ("tn_season_crop_report_index", "https://www.des.tn.gov.in/en/node/18", None),
        ("tn_publications_index", "https://des.tn.gov.in/node/346", None),
    ]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", action="append", help="run only this named probe; repeat to select several")
    parser.add_argument("--prefix", default="", help="prefix captured sample/metadata names to preserve earlier captures")
    args = parser.parse_args()
    selected = [p for p in probes if not args.only or p[0] in args.only]
    missing = sorted(set(args.only or []) - {p[0] for p in probes})
    if missing:
        parser.error("unknown probe name(s): " + ", ".join(missing))
    for name, url, params in selected:
        fetch(args.prefix + name, url, params)
    print(f"Finished {len(selected)} bounded GET requests.")


if __name__ == "__main__":
    main()
