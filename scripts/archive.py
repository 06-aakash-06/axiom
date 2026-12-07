"""Collect omitted CPI release editions via the official PIB attachments."""

from concurrent.futures import ThreadPoolExecutor
import re

from scripts.evidence import PIB
from src.sources import RAW, fetch, save_json

RELEASES = {
    "february": "2238889",
    "march": "2251519",
    "april": "2260251",
    "may": "2272112",
    "june": "2284125",
    "july": "2298247",
}


def run():
    def download(item):
        month, identifier = item
        try:
            body = fetch(f"publications/{month}.html", PIB + identifier)
            if month == "june":
                url = "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2284125&reg=48&lang=1"
                html = fetch("publications/june_official.html", url)
                if b"FOR JUNE, 2026" not in html or b"CPI (General)" not in html:
                    raise ValueError("June PIB release table unavailable")
                return month, {"pib_id": identifier, "html_url": url,
                               "note": "Used official HTML table; no PDF attachment exposed"}
            pdfs = list(dict.fromkeys(re.findall(
                rb'https://static\.pib\.gov\.in/WriteReadData/specificdocs/documents/[^"\s<]+\.pdf', body,
            )))
            url, = pdfs
            downloaded = fetch(f"publications/{month}.pdf", url.decode())
            if not downloaded.startswith(b"%PDF-"):
                raise ValueError("Attachment did not return a PDF")
            return month, {"pib_id": identifier, "pdf_url": url.decode()}
        except Exception as error:
            return month, {"pib_id": identifier, "error": str(error)}

    with ThreadPoolExecutor(max_workers=3) as pool:
        result = dict(pool.map(download, RELEASES.items()))
    save_json(RAW / "release_archive.json", result)
    print(result)
    if any("error" in item for item in result.values()):
        raise SystemExit("Some release editions require a separate official attachment URL")


if __name__ == "__main__":
    run()
