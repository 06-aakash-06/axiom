"""Typed local retrieval for the frozen Phase 6C dataset catalogue."""
import calendar
import csv
import io
import json
import re
import subprocess
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from fractions import Fraction
from functools import cached_property
from hashlib import sha256
from urllib.parse import parse_qs, urlsplit

from src.axiom.data import Plan, QueryError, catalogue, checked_bytes, inputs
from src.axiom.verifier import raw_check
from src.discovery.fixtures import ROOT


class Metadata(StrEnum):
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"


U = Metadata.UNKNOWN
NA = Metadata.NOT_APPLICABLE
PHASE = ROOT / "research/phase6a"
PPAC = ROOT / "data/raw/publications/retail_sample.pdf"
PPAC_HASH = "9803a1123bf1a78b29d0a07b4e87201e649f1359e4793af7db08d994de0bce47"
KERALA_CAPTURE = "verify2_kerala_monthly_essential_dataset_download"
WPI = {
    "1204010001": ("Crude Petroleum", "crude", "crude_petroleum"),
    "1101020103": ("Onion", "onion", "onion"),
    "1101020104": ("Brinjal", "brinjal", "brinjal"),
}
DES = {"4500": ("Onion big (Kg.)", "onion"), "4487": ("Onion small (Kg.)", "onion"),
       "4501": ("Brinjal (Kg.)", "brinjal"), "4496": ("Potato (Kg.)", "potato"),
       "4513": ("Tomato (Kg.)", "tomato")}
CITIES = ("Delhi", "Mumbai", "Chennai", "Kolkata")
MONTH = re.compile(r"[0-9]{4}-(?:0[1-9]|1[0-2])")
MONTH_NUMBERS = {name: number for number, name in enumerate(calendar.month_name) if number}


class CoverageError(QueryError):
    """A supported scope has missing or incomplete observations."""


@dataclass(frozen=True)
class Dataset:
    id: str
    publisher: str
    construct: str
    limitations: tuple[str, ...]


CATALOGUE = {
    item.id: item for item in (
        Dataset("cpi", "MoSPI", "consumer price index",
                ("Current series, base 2024", "Snapshot values may include imputation")),
        Dataset("wpi", "Office of the Economic Adviser, DPIIT", "wholesale price index",
                ("National item indices via MoSPI eSankhyiki", "Release revision status is unknown")),
        Dataset("ppac", "Petroleum Planning & Analysis Cell", "metro retail selling price",
                ("City reference prices", "Calendar means are unweighted by sales")),
        Dataset("kerala_des", "Department of Economics and Statistics, Government of Kerala",
                "monthly retail commodity price",
                ("Publisher's statewide monthly averages", "Contributing market counts and weights are unknown")),
    )
}


@dataclass(frozen=True)
class Series:
    dataset: str
    code: str
    label: str
    concept: str
    geography: str
    granularity: str
    population: str | Metadata
    frequency: str
    measure: str
    unit: str
    base_year: str | Metadata


@dataclass(frozen=True)
class Request:
    dataset: str
    code: str
    geography: str
    period: str
    unit: str
    frequency: str = "monthly"
    population: str | Metadata = NA

    def __post_init__(self):
        if any(not isinstance(value, str) or not value for value in vars(self).values()):
            raise QueryError("Request dimensions must be nonempty strings.")
        if self.frequency not in {"monthly", "daily"}:
            raise QueryError("Use monthly or daily frequency.")
        try:
            if self.frequency == "daily":
                if date.fromisoformat(self.period).isoformat() != self.period:
                    raise ValueError
            elif not MONTH.fullmatch(self.period):
                raise ValueError
            else:
                date.fromisoformat(self.period + "-01")
        except ValueError as error:
            raise QueryError("Use a canonical ISO reference period for the frequency.") from error


@dataclass(frozen=True)
class Source:
    url: str
    path: str
    digest: str
    retrieved_at: str | Metadata


@dataclass(frozen=True)
class Observation:
    series: Series
    period: str
    value: Fraction
    source: Source
    locators: tuple[str, ...]
    method: str
    observed: int
    expected: int
    publication_status: str | Metadata
    edition: str | Metadata
    vintage: str | Metadata
    status_sources: tuple[Source, ...] = ()

    @property
    def id(self):
        s = self.series
        return "|".join((s.dataset, s.code, s.geography, s.population, s.frequency, s.measure,
                         s.base_year, self.period, self.source.digest, *self.locators))


@dataclass(frozen=True)
class Comparison:
    reference: Observation
    baseline: Observation
    operation: str
    unit: str
    value: Fraction


def read_capture(path, meta, pinned_hash=None):
    body = path.read_bytes()
    digest = sha256(body).hexdigest()
    if digest != meta["sha256"] or (pinned_hash and digest != pinned_hash):
        raise QueryError(f"Frozen source hash mismatch for {path.name}.")
    source = Source(meta.get("request_url") or meta["source_url"], str(path.relative_to(ROOT)),
                    digest, meta.get("requested_at_utc") or meta.get("retrieved_at_utc") or U)
    return body, source


def phase_capture(name, extension):
    meta = json.loads((PHASE / "metadata" / f"{name}.json").read_text())
    return read_capture(PHASE / "samples" / f"{name}.{extension}", meta)


def insert(rows, key, value):
    if key in rows:
        raise QueryError(f"Duplicate source observation for {key}.")
    rows[key] = value


def recorded(series, period, value, source, locator, *, vintage=U, status=U, edition=U,
             method="publisher reported"):
    return Observation(series, period, Fraction(value), source, (str(locator),), method,
                       1, 1, status, edition, vintage)


class FrozenDatasets:
    """Validate scope first, then read only the corresponding trusted local capture."""

    def series(self, request):
        if not isinstance(request, Request):
            raise QueryError("A typed dataset request is required.")
        r = request
        if (r.dataset == "wpi" and r.code in WPI and r.geography == "All India"
                and r.frequency == "monthly" and r.population == NA and r.unit == "index_point"):
            label, _, concept = WPI[r.code]
            return Series(r.dataset, r.code, label, concept, r.geography, "national", NA,
                          r.frequency, "index", r.unit, "2022-23")
        if (r.dataset == "kerala_des" and r.code in DES and r.geography == "Kerala"
                and r.frequency == "monthly" and r.population == NA and r.unit == "INR/kg"):
            label, concept = DES[r.code]
            return Series(r.dataset, r.code, label, concept, r.geography, "state", U,
                          r.frequency, "retail_price", r.unit, NA)
        if (r.dataset == "ppac" and r.code in {"petrol", "diesel"} and r.geography in CITIES
                and r.population == NA and r.unit == "INR/litre"):
            return Series(r.dataset, r.code, r.code.title(), r.code, r.geography, "city", NA,
                          r.frequency, "retail_price", r.unit, NA)
        if (r.dataset == "cpi" and r.frequency == "monthly" and r.geography in catalogue()["geographies"]
                and r.population in {"Rural", "Urban", "Combined"}
                and r.unit in {"index_point", "percent_yoy"}):
            labels = {code: label for code, label, _ in catalogue()["categories"]}
            if r.code in labels:
                label = labels[r.code]
                return Series(r.dataset, r.code, label, label.casefold(), r.geography,
                              "national" if r.geography == "All India" else "state_or_ut",
                              r.population, r.frequency, "index" if r.unit == "index_point" else "yoy",
                              r.unit, "2024")
        raise QueryError("Dataset, commodity, geography, population, frequency or unit is unsupported.")

    def retrieve(self, request):
        series = self.series(request)
        match request.dataset:
            case "wpi":
                body, source = self.wpi(request.code)
                row = body.get(request.period)
                if row:
                    locator, value = row
                    return recorded(series, request.period, value, source, locator)
            case "kerala_des":
                row = self.kerala[0].get((request.code, request.period))
                if row:
                    locator, value = row
                    return recorded(series, request.period, value, self.kerala[1], locator,
                                    method="publisher monthly average; market weights unknown")
            case "ppac":
                return self.fuel(request, series)
            case "cpi":
                return self.cpi(request, series)
        raise CoverageError(f"No {request.dataset} observation for {request.period}.")

    def wpi(self, code):
        label, stem, _ = WPI[code]
        body, source = phase_capture(f"mospi_wpi_{stem}_2025_26", "json")
        query = parse_qs(urlsplit(source.url).query)
        if query.get("item_code") != [code] or query.get("base_year") != ["2022-23"]:
            raise QueryError("WPI capture request does not bind the item code and base.")
        rows = {}
        for i, row in enumerate(json.loads(body)["data"], 1):
            if (row["item"], row["base_year"]) != (label, "2022-23"):
                raise QueryError("Unexpected WPI item or index base in frozen capture.")
            period = f"{row['year']:04}-{MONTH_NUMBERS[row['month']]:02}"
            insert(rows, period, (i, row["index_value"]))
        return rows, source

    @cached_property
    def kerala(self):
        body, source = phase_capture(KERALA_CAPTURE, "csv")
        codes = {label: code for code, (label, _) in DES.items()}
        rows = {}
        for i, row in enumerate(csv.DictReader(io.StringIO(body.decode("utf-8-sig"))), 2):
            code = codes.get(row["Item"])
            if code is None:
                continue
            day = date.fromisoformat(row["Month Begin Date"])
            if (row["Interval"], row["Current Interval Average Price Unit"], day.day) != ("MONTHLY", "Rs.", 1):
                raise QueryError("Unexpected Kerala DES frequency or price unit.")
            insert(rows, (code, day.isoformat()[:7]), (i, row["Current Interval Average Price"]))
        return rows, source

    @cached_property
    def ppac(self):
        meta = json.loads(PPAC.with_suffix(".pdf.http.json").read_text())
        body, source = read_capture(PPAC, meta, PPAC_HASH)
        text = subprocess.run(["pdftotext", "-layout", "-", "-"], input=body,
                              capture_output=True, check=True).stdout.decode()
        posted = re.search(r"Table Posted:\s*(\d{1,2}-[A-Za-z]{3}-\d{2})", text)
        if not posted:
            raise QueryError("Missing PPAC table edition date.")
        vintage = datetime.strptime(posted[1], "%d-%b-%y").date().isoformat()
        day = r"(\d{1,2}-[A-Za-z]{3}-\d{2})"
        price = r"\s+(\d+\.\d+)"
        row_pattern = re.compile(r"\s*" + day + price * 4 + r"\s+" + day + price * 4 + r"\s*")
        rows = {}
        for page, section in enumerate(text.split("\f"), 1):
            for line, text_row in enumerate(section.splitlines(), 1):
                match = row_pattern.fullmatch(text_row)
                if not match:
                    continue
                if match[1] != match[6]:
                    raise QueryError("PPAC petrol and diesel dates differ.")
                period = datetime.strptime(match[1], "%d-%b-%y").date().isoformat()
                insert(rows, period, (f"page {page} layout line {line}", match.groups()))
        if not rows:
            raise QueryError("No PPAC daily rows could be parsed.")
        return rows, source, vintage

    def fuel(self, request, series):
        rows, source, vintage = self.ppac
        column = CITIES.index(request.geography) + (1 if request.code == "petrol" else 6)
        period = request.period
        days = (period,)
        if request.frequency == "monthly":
            count = calendar.monthrange(*map(int, period.split("-")))[1]
            days = tuple(f"{period}-{day:02}" for day in range(1, count + 1))
        present = [day for day in days if day in rows]
        if len(present) != len(days):
            raise CoverageError(f"PPAC {period} contains {len(present)}/{len(days)} required dates.")
        values = [Fraction(rows[day][1][column]) for day in days]
        locators = tuple(f"{day} {rows[day][0]} column {column + 1}" for day in days)
        method = "arithmetic mean of all calendar days" if request.frequency == "monthly" else "publisher reported"
        return Observation(series, period, sum(values) / len(days), source, locators, method,
                           len(present), len(days), U, "posted table", vintage)

    @staticmethod
    def cpi(request, series, *, native_edition="Current", publication_edition=None):
        plan = Plan("fact", request.period, request.geography, request.population, request.code,
                    series.measure, series=native_edition, edition=publication_edition)
        try:
            (ref,), documents = inputs(plan)
        except QueryError as error:
            raise CoverageError(str(error)) from error
        key = "index_centi" if series.measure == "index" else "yoy_centi"
        if ref[key] is None:
            raise CoverageError("The publisher's CPI measure is missing in the frozen snapshot.")
        raw_check(ref, {})
        raw = ref["source"]
        source = Source(raw["url"], raw["path"], raw["sha256"], ref["vintage"] if ref["kind"] == "api" else U)
        status_sources = []
        for document in documents:
            checked_bytes(document)
            status_sources.append(Source(document["url"], document["path"], document["sha256"], U))
        locator = f"row {raw['row']}" if ref["kind"] == "api" else f"page {raw['page']}"
        return Observation(series, request.period, Fraction(ref[key], 100), source,
                           (f"{locator}; {ref['id']}",), "publisher reported", 1, 1,
                           ref["status"] or U, f"{native_edition} snapshot" if ref["kind"] == "api" else "as issued",
                           ref["vintage"], tuple(status_sources))

    def compare(self, reference, baseline, operation):
        if self.series(reference) != self.series(baseline):
            raise QueryError("Comparisons require the same native series, scope, frequency, unit and base.")
        return compare_observations(self.retrieve(reference), self.retrieve(baseline), operation)

    def verify(self, request, evidence):
        """Rebind the request to frozen source bytes and check the entire evidence record."""
        try:
            return isinstance(evidence, Observation) and self.retrieve(request) == evidence
        except (QueryError, OSError, ValueError, subprocess.SubprocessError):
            return False

    def verify_comparison(self, reference, baseline, comparison):
        if not isinstance(comparison, Comparison):
            return False
        try:
            return self.compare(reference, baseline, comparison.operation) == comparison
        except (QueryError, OSError, ValueError, subprocess.SubprocessError):
            return False


def compare_observations(reference, baseline, operation):
    series = reference.series
    if series != baseline.series or reference.period == baseline.period:
        raise QueryError("Comparisons require distinct periods of the same native series.")
    if reference.observed != reference.expected or baseline.observed != baseline.expected:
        raise CoverageError("Comparison requires complete operands.")
    delta = reference.value - baseline.value
    if operation == "difference":
        unit = "percentage_point" if series.measure == "yoy" else series.unit
        return Comparison(reference, baseline, operation, unit, delta)
    if operation == "percent_change" and series.measure != "yoy" and baseline.value > 0:
        return Comparison(reference, baseline, operation, "percent", delta * 100 / baseline.value)
    raise QueryError("Unsupported calculation for the native measure or baseline.")
