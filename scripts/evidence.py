"""Capture publication vintages, source documentation, and narrow supporting evidence."""

from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from pypdf import PdfReader

from src.sources import API, CPI, PORTAL, RAW, fetch, get_json, save_json

SDK = "4ee10ef1ab77e230edb2ff54f73d040cb8fc61fd"
MCP = "ac555c1acacc8ac2e4d7279a3bd40d1fbd62b94d"
PIB = "https://www.pib.gov.in/PressReleasePage.aspx?lang=1&reg=3&PRID="
PUBLICATIONS = {
    "pandemic_2020.pdf": "https://mospi.gov.in/sites/default/files/press_release/CPI%20Press%20Release%20June%202020.pdf",
    "ppac_october.pdf": "https://ppac.gov.in/download.php?file=rep_studies/1795591196_1795087072_Final_Snapshot_of_Indias_Oil_Gas_data_Oct_2026_V2_A5%20%281%29.pdf",
    "august.pdf": "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2026/sep/doc_9863_20260914_15551001.pdf",
    "august.html": PIB + "2310058",
    "weights.xlsx": "https://www.mospi.gov.in/uploads/documents/documents/1769670019171-Annex_5.3.xlsx",
    "sppi_methods.pdf": "https://www.mospi.gov.in/uploads/announcements/announcements_1777286440613_75065afb-ded9-4c80-ba5d-bdd2fc61f355_Services_sector_approach_paper_final_merged.pdf",
    "ppac_home.html": "https://ppac.gov.in/",
    "ppac_old_reckoner.pdf": "https://ppac.gov.in/download.php?file=rep_studies%2F1709718330_ready-recknor-2023_October.pdf",
    "october.pdf": "https://mospi.gov.in/uploads/latestreleasesfiles/1794480048335-Press%20Release%20of%20CPI%20for%20October%202026%20.pdf",
    "september.pdf": "https://mospi.gov.in/uploads/documents/productChartTable/1792047845899-Press%20Release%20for%20the%20month%20of%20September%2C%202026.pdf",
    "launch.pdf": "https://www.mospi.gov.in/uploads/latestreleasesfiles/1770893247472-Press%20Relase%20of%20CPI%20for%20Jan26.pdf",
    "methodology.pdf": "https://mospi.gov.in/uploads/documents/documents/1769772756099-1769670534541-Export_report_CPI_%281%29.pdf",
    "nmds.pdf": "https://www.mospi.gov.in/uploads/documents/documents/1787833429671-National_Metadata_Structure_for_CPI.pdf",
    "calendar.pdf": "https://www.mospi.gov.in/uploads/documents/releaseCalender/1793948871564-ARC%202026-27%20updated%20till%20October%202026.pdf",
    "wpi_october.html": PIB + "2336762",
    "iip_october.html": PIB + "2343772",
    "iip_ppi_revision.html": PIB + "2278961",
    "gdp_november.pdf": "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2026/nov/doc_10619_20261130_15175301.pdf",
    "gdp_launch.html": PIB + "2233518",
    "crude.html": "https://ppac.gov.in/prices/international-prices-of-crude-oil",
    "crude_basket_november.pdf": "https://ppac.gov.in/uploads/page-images/1793446386_ICB_Notification_31_10_2026.pdf",
    "retail.html": "https://ppac.gov.in/retail-selling-price-rsp-of-petrol-diesel-and-domestic-lpg/rsp-of-petrol-and-diesel-in-metro-cities-since-16-6-2017",
    "retail_sample.pdf": "https://ppac.gov.in/uploads/page-images/1793944518_PP_9_a_DailyPriceMSHSD_Metro_06.11.2026.pdf",
    "rbi_pass_through.html": "https://www.rbi.org.in/Scripts/BS_ViewBulletin.aspx?Id=23516",
    "rbi_mpr.html": "https://www.rbi.org.in/scripts/BS_ViewBulletin.aspx?Id=24513",
    "oea_download.html": "https://eaindustry.nic.in/download_data_2223.asp",
}
INFRA = {
    "portal.html": PORTAL + "/",
    "cpi_openapi.yaml": PORTAL + "/layout/swagger_user_cpi.yaml",
    "ard.json": PORTAL + "/.well-known/ard.json",
    "ai-catalog.json": PORTAL + "/ai-catalog.json",
    "llms.txt": PORTAL + "/llms.txt",
    "mcp_server_card.json": "https://mcp.mospi.gov.in/.well-known/mcp/server-card.json",
    "nso_repos.json": "https://api.github.com/orgs/nso-india/repos",
}
for repo, pin, paths in (
    ("mospi-esankhyiki", SDK, ("README.md", "pyproject.toml", "esankhyiki/client.py",
                             "esankhyiki/__init__.py", "esankhyiki/swagger/swagger_user_cpi.yaml")),
    ("esankhyiki-mcp", MCP, ("README.md", "mospi_server.py", "mospi/client.py")),
):
    for path in paths:
        INFRA[repo + "/" + path] = f"https://raw.githubusercontent.com/nso-india/{repo}/{pin}/{path}"

PROBES = {
    "current_ordinary": (CPI, {"base_year": 2024, "series": "Current", "limit": 10, "page": 1}),
    "current_page2": (CPI, {"base_year": 2024, "series": "Current", "limit": 10, "page": 2}),
    "current_limit200": (CPI, {"base_year": 2024, "series": "Current", "limit": 200}),
    "current_limit3": (CPI, {"base_year": 2024, "series": "Current", "limit": 3}),
    "current_november": (CPI, {"base_year": 2024, "series": "Current", "year": 2026, "month_code": 11}),
    "class_no_group": (CPI, {"base_year": 2024, "series": "Current", "viz_req": "true",
                             "year": 2026, "month_code": 10, "state_code": 31, "class_code": "1,2"}),
    "legacy_index": (API + "/cpi/getCPIIndex", {"base_year": 2024, "series": "Current", "Format": "JSON"}),
    "cpi_2012": (CPI, {"base_year": 2012, "level": "Group", "limit": 10}),
    "wpi_october_headline": (API + "/wpi/getWpiRecords", {"base_year": "2022-23", "year": 2026,
                               "month_code": 10, "major_group_code": "1000000000", "limit": 10, "page": 1}),
    "wpi_meta": (API + "/wpi/getWpiData", {"base_year": "2022-23"}),
    "wpi_october_sample": (API + "/wpi/getWpiRecords", {"base_year": "2022-23", "year": "2026-27",
                                                         "limit": 10, "page": 1}),
    "iip_meta": (API + "/iip/getIipFilter", {"base_year": "2022-23", "frequency": "Monthly"}),
    "iip_october": (API + "/iip/getIipData", {"base_year": "2022-23", "frequency": "Monthly",
                        "year": 2026, "month_code": 10, "type": "General", "Format": "JSON", "limit": 10}),
    "gdp_q2_headline": (API + "/nas/getNASData", {"base_year": "2022-23", "series": "Current",
                        "frequency_code": "Quarterly", "indicator_code": "5", "year": "2026-27",
                        "quarterly_code": "2", "Format": "JSON", "limit": 10}),
    "sppi_catalog": (API + "/sppi/get-filters", {"sppi_code": 1}),
    "wpi_bases": (API + "/wpi/getWpiBaseYear", {}),
    "iip_bases": (API + "/iip/getIipBaseYear", {}),
    "nas_indicators": (API + "/nas/getNasIndicatorList", {}),
}
CATALOGUE = API + "/esankhyiki/cms/golden-sheet/list"


def run():
    tasks = {f"publications/{name}": (url, None) for name, url in PUBLICATIONS.items()}
    tasks.update({f"infrastructure/{name}": (url, None) for name, url in INFRA.items()})
    tasks.update({f"probes/{name}.json": (url, params) for name, (url, params) in PROBES.items()})

    def capture(task):
        name, (url, params) = task
        try:
            body = fetch(name, url, params, accept_error=True)
            return name, {"bytes": len(body), "pdf_signature": body.startswith(b"%PDF-")} if name.endswith(".pdf") else {"bytes": len(body)}
        except Exception as error:
            return name, {"error": str(error)}

    with ThreadPoolExecutor(max_workers=4) as workers:
        outcomes = dict(workers.map(capture, tasks.items()))
    report = RAW / "publications/methodology.pdf"
    if outcomes["publications/methodology.pdf"].get("pdf_signature"):
        with report.open("rb") as document:
            reader = PdfReader(document)
            worksheet_url = PUBLICATIONS["weights.xlsx"]
            pages = [i for i, page in enumerate(reader.pages, 1)
                     if any(annotation.get_object().get("/A", {}).get("/URI") == worksheet_url
                            for annotation in page.get("/Annots", []))]
        if not pages:
            raise ValueError("Official Annex 5.3 workbook link not found in methodology PDF")
        outcomes["publications/weights.xlsx"]["linked_from_pdf_pages"] = pages
    for period in ("Sep 2026", "Oct 2026"):
        month = period[:3].lower()
        result = get_json(f"metadata/catalogue_{month}.json", CATALOGUE,
                          {"product": "CPI", "ref_period": period, "limit": 50, "page": 1})
        if result["meta_data"]["totalRecords"] != len(result["data"]):
            raise ValueError(f"Incomplete catalogue for {period}")
        for row in result["data"]:
            url = PORTAL + quote(row["file_path"] + row["file_name"], safe="/")
            name = f"catalogue/{row['unique_id']}.bin"
            outcomes.update([capture((name, (url, None)))])
    save_json(RAW / "evidence.json", outcomes)


if __name__ == "__main__":
    run()
