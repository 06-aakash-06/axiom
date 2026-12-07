#!/usr/bin/env python3
"""Submit ordinary public NHB report-form queries, retaining redacted evidence."""
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import json
import re

import requests

ROOT = Path(__file__).resolve().parent
SESSION = requests.Session()
SESSION.headers.update({"User-Agent":"AxiomPhase6AResearch/1.0 (public statistics feasibility)"})
BASE = "https://www.nhb.gov.in/OnlineClient/"


class FormParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields = []
        self.select = None
        self.option = None
        self.controls = []
    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "input" and d.get("name"):
            self.fields.append((d["name"], d.get("value", ""), d.get("type", "")))
        elif tag == "select" and d.get("name"):
            self.select = {"name":d["name"], "multiple":"multiple" in d, "options":[]}
            self.controls.append(self.select)
        elif tag == "option" and self.select:
            self.option = {"value":d.get("value", ""), "selected":"selected" in d, "text":""}
        elif tag == "button" and d.get("name"):
            self.fields.append((d["name"], d.get("value", ""), "button"))
    def handle_data(self, data):
        if self.option is not None:
            self.option["text"] += data
    def handle_endtag(self, tag):
        if tag == "option" and self.option is not None:
            self.option["text"] = self.option["text"].strip()
            self.select["options"].append(self.option)
            self.option = None
        elif tag == "select":
            self.select = None


def save_response(name, response, query):
    original = response.content
    text = response.text
    clean = re.sub(
        r'(<input\b[^>]*\bname="(?:__VIEWSTATE|__EVENTVALIDATION|__VIEWSTATEGENERATOR|__VIEWSTATEENCRYPTED)"[^>]*\bvalue=")[^"]*(")',
        r'\1[REDACTED]\2', text, flags=re.I,
    )
    content = clean.encode(response.encoding or "utf-8", errors="replace")
    path = ROOT / "samples" / f"{name}.html"
    path.write_bytes(content)
    meta = {
        "name":name,
        "retrieved_at_utc":datetime.now(timezone.utc).isoformat(),
        "method":"POST",
        "source_url":response.request.url,
        "query":query,
        "http_status":response.status_code,
        "final_url":response.url,
        "content_type":response.headers.get("Content-Type"),
        "response_bytes":len(original),
        "response_sha256_before_redaction":sha256(original).hexdigest(),
        "sample_path":str(path.relative_to(ROOT)),
        "redacted_sha256":sha256(content).hexdigest(),
        "note":"ASP.NET per-request state fields redacted from saved HTML; live form values retained only in memory.",
    }
    (ROOT / "metadata" / f"{name}.json").write_text(json.dumps(meta,indent=2)+"\n")
    with (ROOT / "logs" / "requests.jsonl").open("a") as f:
        f.write(json.dumps(meta)+"\n")
    return text


def page_and_form(path):
    url=BASE+path
    response=SESSION.get(url,timeout=20)
    response.raise_for_status()
    parser=FormParser()
    parser.feed(response.text)
    fields={name:value for name,value,kind in parser.fields if kind=="hidden"}
    return url,response,fields,parser.controls


def option_values(control):
    return [{"value":o["value"],"label":o["text"]} for o in control["options"]]


def submit_monthly(center_code, center_label, month, year=2026):
    page,response,fields,controls=page_and_form("MonthlyPriceAndArrivalReport.aspx")
    query={"center":center_label,"center_code":center_code,"year":year,"month":month,
           "category":"2","crop_trial":"Onion and Brinjal","button":"Search"}
    fields["ctl00$ContentPlaceHolder1$ddlyear"]=str(year)
    fields["ctl00$ContentPlaceHolder1$ddlmonth"]=month
    fields["ctl00$ContentPlaceHolder1$LsboxCenterList"]=center_code
    fields["ctl00$ContentPlaceHolder1$drpCategoryName"]="2"
    fields["ctl00$ContentPlaceHolder1$drpCropName"]="0"
    fields["ctl00$ContentPlaceHolder1$ddlvariety"]="0"
    fields["ctl00$ContentPlaceHolder1$btnSearch"]="Search"
    result=SESSION.post(page,data=fields,headers={"Referer":page},timeout=25)
    result.raise_for_status()
    first_html=save_response(f"nhb_monthly_options_{center_label.lower()}_{year}_{month}",result,query)
    parser=FormParser();parser.feed(first_html)
    crops=next((c for c in parser.controls if c["name"].endswith("$drpCropName")),None)
    crop_options=option_values(crops) if crops else []
    outcomes=[]
    for crop_id,crop_name in (("122","ONION"),("115","BRINJAL")):
        second_fields={name:value for name,value,kind in parser.fields if kind=="hidden"}
        second_fields.update({
            "ctl00$ContentPlaceHolder1$ddlyear":str(year),
            "ctl00$ContentPlaceHolder1$ddlmonth":month,
            "ctl00$ContentPlaceHolder1$LsboxCenterList":center_code,
            "ctl00$ContentPlaceHolder1$drpCategoryName":"2",
            "ctl00$ContentPlaceHolder1$drpCropName":crop_id,
            "ctl00$ContentPlaceHolder1$ddlvariety":"0",
            "ctl00$ContentPlaceHolder1$btnSearch":"Search",
        })
        selected_query={**query,"crop_id":crop_id,"crop":crop_name}
        final=SESSION.post(page,data=second_fields,headers={"Referer":page},timeout=25)
        final.raise_for_status()
        saved=save_response(f"nhb_monthly_{center_label.lower()}_{year}_{month}_{crop_name.lower()}",final,selected_query)
        outcomes.append({"query":selected_query,"status":final.status_code,"tables":saved.count("<table"),
                         "has_empty_message":any(t in saved.lower() for t in ("no record","no data","not available")),
                         "response_sample":re.sub(r"<[^>]+>"," ",saved[saved.lower().find("btnsearch"):])[:700]})
    return {"query":query,"status":result.status_code,"crop_options":crop_options,"outcomes":outcomes}


def main():
    results=[]
    for center, label in [("15","CHENNAI"),("20","TRIVENDRUM")]:
        for year,month in ((2025,"09"),(2025,"10"),(2026,"09"),(2026,"10")):
            try:
                results.append(submit_monthly(center,label,month,year))
            except requests.RequestException as error:
                results.append({"query":{"center":label,"month":month},"error":type(error).__name__+": "+str(error)})
    out=ROOT/"metadata"/"nhb_form_results.json"
    out.write_text(json.dumps(results,indent=2,ensure_ascii=False)+"\n")
    print(json.dumps(results,indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()
