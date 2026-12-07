#!/usr/bin/env python3
"""Public NHB monthly report query with crop and variety selections.

Uses only the site's ordinary public ASP.NET form. It does not bypass access
controls. Live ASP.NET state values are used in memory and redacted in samples.
"""
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import json
import re
from http.cookiejar import CookieJar
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener

ROOT = Path(__file__).resolve().parent
BASE = "https://www.nhb.gov.in/OnlineClient/MonthlyPriceAndArrivalReport.aspx"
OPENER = build_opener(HTTPCookieProcessor(CookieJar()))
HEADERS = {"User-Agent": "AxiomPhase6AResearch/1.0 (public statistics feasibility)"}


def request(url, method="GET", data=None, referer=None, timeout=25):
    headers = dict(HEADERS)
    if referer:
        headers["Referer"] = referer
    payload = urlencode(data, doseq=True).encode() if data is not None else None
    req = Request(url, data=payload, headers=headers, method=method)
    try:
        with OPENER.open(req, timeout=timeout) as res:
            raw = res.read()
            return SimpleNamespace(content=raw, text=raw.decode(res.headers.get_content_charset() or "utf-8", "replace"),
                                   status_code=res.status, headers=res.headers, url=res.url,
                                   encoding=res.headers.get_content_charset() or "utf-8",
                                   request=SimpleNamespace(url=url, method=method))
    except HTTPError as res:
        raw = res.read()
        return SimpleNamespace(content=raw, text=raw.decode(res.headers.get_content_charset() or "utf-8", "replace"),
                               status_code=res.code, headers=res.headers, url=res.url,
                               encoding=res.headers.get_content_charset() or "utf-8",
                               request=SimpleNamespace(url=url, method=method))


class Parser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inputs, self.selects, self.tables = [], [], []
        self.select = self.option = None
        self.table_depth = 0
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "input" and a.get("name"):
            self.inputs.append((a["name"], a.get("value", ""), a.get("type", "")))
        elif tag == "select" and a.get("name"):
            self.select = {"name": a["name"], "options": []}
            self.selects.append(self.select)
        elif tag == "option" and self.select is not None:
            self.option = {"value": a.get("value", ""), "label": "", "selected": "selected" in a}
        elif tag == "table":
            self.table_depth += 1
            if self.table_depth == 1:
                self.tables.append([])
        elif tag == "tr" and self.table_depth == 1:
            self.row = []
        elif tag in ("td", "th") and self.table_depth == 1 and self.row is not None:
            self.cell = ""

    def handle_data(self, data):
        if self.option is not None:
            self.option["label"] += data
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag == "option" and self.option is not None:
            self.option["label"] = " ".join(self.option["label"].split())
            self.select["options"].append(self.option)
            self.option = None
        elif tag == "select":
            self.select = None
        elif tag in ("td", "th") and self.cell is not None:
            self.row.append(" ".join(self.cell.split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if any(self.row):
                self.tables[-1].append(self.row)
            self.row = None
        elif tag == "table":
            self.table_depth = max(0, self.table_depth - 1)


def parse(text):
    p = Parser()
    p.feed(text)
    hidden = {n: v for n, v, t in p.inputs if t.lower() == "hidden"}
    return p, hidden


def save(name, response, query, parser):
    raw = response.content
    text = response.text
    clean = re.sub(
        r'(<input\b[^>]*\bname="(?:__VIEWSTATE|__EVENTVALIDATION|__VIEWSTATEGENERATOR|__VIEWSTATEENCRYPTED)"[^>]*\bvalue=")[^"]*(")',
        r'\1[REDACTED]\2', text, flags=re.I,
    )
    content = clean.encode(response.encoding or "utf-8", errors="replace")
    sample = ROOT / "samples" / f"{name}.html"
    sample.write_bytes(content)
    meta = {
        "name": name, "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "method": response.request.method, "source_url": response.request.url,
        "query": query, "http_status": response.status_code, "final_url": response.url,
        "content_type": response.headers.get("Content-Type"), "response_bytes": len(raw),
        "response_sha256_before_redaction": sha256(raw).hexdigest(),
        "sample_path": str(sample.relative_to(ROOT)), "redacted_sha256": sha256(content).hexdigest(),
    }
    (ROOT / "metadata" / f"{name}.json").write_text(json.dumps(meta, indent=2) + "\n")
    with (ROOT / "logs" / "requests.jsonl").open("a") as log:
        log.write(json.dumps(meta) + "\n")
    return text


def set_common(fields, center, year, month):
    fields.update({
        "ctl00$ContentPlaceHolder1$ddlyear": str(year),
        "ctl00$ContentPlaceHolder1$ddlmonth": str(month),
        "ctl00$ContentPlaceHolder1$LsboxCenterList": str(center),
        "ctl00$ContentPlaceHolder1$drpCategoryName": "2",
    })


def main():
    findings = []
    for center, label in (("15", "CHENNAI"), ("20", "TRIVENDRUM")):
        for year, month in ((2025, "09"), (2025, "10"), (2026, "09"), (2026, "10")):
            response = request(BASE, timeout=25)
            if response.status_code >= 400:
                raise RuntimeError(f"GET HTTP {response.status_code}")
            _, fields = parse(response.text)
            set_common(fields, center, year, month)
            fields.update({"ctl00$ContentPlaceHolder1$drpCropName": "0", "ctl00$ContentPlaceHolder1$ddlvariety": "0", "ctl00$ContentPlaceHolder1$btnSearch": "Search"})
            qbase = {"center": label, "center_id": center, "year": year, "month": month}
            first = request(BASE, "POST", fields, BASE, timeout=25)
            if first.status_code >= 400:
                raise RuntimeError(f"POST crop options HTTP {first.status_code}")
            body1 = save(f"nhb3_{label.lower()}_{year}_{month}_crop_options", first, qbase, None)
            p1, _ = parse(body1)
            crops = next((x for x in p1.selects if x["name"].endswith("$drpCropName")), {"options": []})
            for crop_id, crop_label in (("122", "ONION"), ("115", "BRINJAL")):
                _, f2 = parse(body1)
                set_common(f2, center, year, month)
                f2.update({"ctl00$ContentPlaceHolder1$drpCropName": crop_id, "ctl00$ContentPlaceHolder1$ddlvariety": "0", "ctl00$ContentPlaceHolder1$btnSearch": "Search"})
                second = request(BASE, "POST", f2, BASE, timeout=25)
                if second.status_code >= 400:
                    raise RuntimeError(f"POST variety options HTTP {second.status_code}")
                body2 = save(f"nhb3_{label.lower()}_{year}_{month}_{crop_label.lower()}_varieties", second, {**qbase, "crop": crop_label, "crop_id": crop_id}, None)
                p2, _ = parse(body2)
                varieties = next((x for x in p2.selects if x["name"].endswith("$ddlvariety")), {"options": []})
                valid = [o for o in varieties["options"] if o["value"] != "0"]
                # Query each variety option exposed by the public page, retaining the label.
                for variety in valid:
                    _, f3 = parse(body2)
                    set_common(f3, center, year, month)
                    f3.update({"ctl00$ContentPlaceHolder1$drpCropName": crop_id,
                               "ctl00$ContentPlaceHolder1$ddlvariety": variety["value"],
                               "ctl00$ContentPlaceHolder1$btnSearch": "Search"})
                    final = request(BASE, "POST", f3, BASE, timeout=25)
                    if final.status_code >= 400:
                        raise RuntimeError(f"POST report HTTP {final.status_code}")
                    p3, _ = parse(final.text)
                    q = {**qbase, "crop": crop_label, "crop_id": crop_id,
                         "variety": variety["label"], "variety_id": variety["value"]}
                    saved = save(f"nhb3_{label.lower()}_{year}_{month}_{crop_label.lower()}_variety_{variety['value']}", final, q, p3)
                    errors = re.findall(r'id="ContentPlaceHolder1_lblMessageError"[^>]*>(.*?)</span>', final.text, re.I | re.S)
                    headers = [t for t in p3.tables if any(len(r) > 1 for r in t)]
                    findings.append({"query": q, "status": final.status_code,
                                     "error_text": re.sub(r"<[^>]+>", " ", errors[0]).strip() if errors else None,
                                     "tables": headers})
            print(json.dumps({"query": qbase, "crop_options": sum(1 for o in crops["options"] if o["value"] != "0"),
                              "outcomes_so_far": len(findings)}, ensure_ascii=False))
    out = ROOT / "metadata" / "nhb_variety_results.json"
    out.write_text(json.dumps(findings, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"query_count": len(findings), "with_data": sum(bool(x["tables"]) for x in findings), "result_file": str(out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
