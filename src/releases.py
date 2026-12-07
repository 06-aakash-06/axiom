"""Extract official as-issued observations with their publication provenance."""

from decimal import Decimal
import re
import subprocess

from src.sources import RAW

# Column order is read from each release's Key Statistics table header.
RELEASES = {
    "2026-01": ("2026-02-12", "launch.pdf", ("provisional",)),
    "2026-02": ("2026-03-12", "february.pdf", ("provisional", "final")),
    "2026-03": ("2026-04-13", "march.pdf", ("provisional", "final")),
    "2026-04": ("2026-05-12", "april.pdf", ("provisional", "final")),
    "2026-05": ("2026-06-12", "may.pdf", ("provisional", "final")),
    "2026-06": ("2026-07-13", "june_official.html", ("provisional", "final")),
    "2026-07": ("2026-08-12", "july.pdf", ("provisional", "final")),
    "2026-08": ("2026-09-14", "august.pdf", ("final", "provisional")),
    "2026-09": ("2026-10-12", "september.pdf", ("final", "provisional")),
    "2026-10": ("2026-11-12", "october.pdf", ("final", "provisional")),
}
NUMBER = re.compile(r"(?<!\S)-?\d+\.\d{2}(?!\S)")
SECTORS = ("Rural", "Urban", "Combined")


def layout_pages(path):
    return subprocess.run(
        ["pdftotext", "-layout", str(path), "-"], check=True, capture_output=True, text=True,
    ).stdout.split("\f")


def key_statistics(filename):
    path = RAW / "publications" / filename
    if path.suffix == ".html":
        first_table = next(table for table in re.findall(r"<table\b.*?</table>", path.read_text(), re.S | re.I)
                           if "CPI (General)" in table and "CFPI" in table)
        lines = [re.sub(r"<[^>]+>", " ", row).replace("&nbsp;", " ")
                 for row in re.findall(r"<tr\b.*?</tr>", first_table, re.S | re.I)]
        return [(None, " ".join(line.split())) for line in lines]
    return [(i, line.replace(".`", ".")) for i, page in enumerate(layout_pages(path)[:2], 1)
            for line in page.splitlines()]


def vintages(only=None):
    for reference, (event, filename, order) in RELEASES.items():
        if only is not None and filename != only:
            continue
        prior = f"2026-{int(reference[-2:]) - 1:02}"
        data = key_statistics(filename)
        header = next(i for i, (_, line) in enumerate(data) if re.search(r"Rural\s+Urban\s+Combined", line))
        number_rows = [(page, NUMBER.findall(line)) for page, line in data[header+1:]]
        table_rows = [(page, cells) for page, cells in number_rows if len(cells) == 3 * len(order)][:4]
        if len(table_rows) != 4:
            raise ValueError((filename, table_rows))
        for i, category in enumerate(("CPI (General)", "CFPI")):
            rate_page, rates = table_rows[i]
            index_page, indices = table_rows[i + 2]
            if min(map(Decimal, indices)) <= 40 or max(map(Decimal, rates)) >= 40:
                raise ValueError((filename, category, rates, indices))
            section = "Key Statistics, national table"
            if rate_page != index_page:
                section += f" (rates p. {rate_page})"
            for block, status in enumerate(order):
                period = reference if status == "provisional" else prior
                for i, sector in enumerate(SECTORS, 3 * block):
                    yield (event, period, status, "All India", sector, category,
                           indices[i], rates[i], filename, index_page, section)

        if reference in {"2026-08", "2026-09", "2026-10"}:
            pages = layout_pages(RAW / "publications" / filename)
            for category, state, pattern, table in (
                ("Food and beverages", "All India", r"\s*01\s+Food and beverages\s", "Annexure I"),
                ("CPI (General)", "Tamil Nadu", r"\s*30\.\s+Tamil Nadu\s", "Annexure III"),
            ):
                page, line = next((i, line) for i, page in enumerate(pages, 1)
                                  for line in page.splitlines() if re.match(pattern, line))
                values = NUMBER.findall(line)[-6:]
                if len(values) != 6:
                    raise ValueError(line)
                for i, sector in enumerate(SECTORS):
                    yield (event, reference, "provisional", state, sector, category, values[i],
                           values[i + 3], filename, page, table)


def references_from_pdf():
    return {(period, geo, category): (Decimal(index), Decimal(inflation))
            for _, period, _, geo, sector, category, index, inflation, *_ in vintages("october.pdf")
            if sector == "Combined"}
