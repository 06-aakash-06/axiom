"""Catalogue evidence and statistical contracts for factual CPI requests."""

import calendar
from dataclasses import dataclass, field
from functools import lru_cache
import re
import unicodedata

from src.axiom.data import QueryError, catalogue, shift

ENTITIES = ("geography", "sector", "category")
FIELDS = (*ENTITIES, "period", "comparison_period", "edition")
OPERATIONS = ("lookup", "difference", "mom", "clarify", "unsupported")
DEFAULTS = {"geography": "All India", "sector": "Combined", "category": "GENERAL",
            "edition": None}
# Apply only to unique catalogue targets. Plural collisions remain ambiguous.
GEOGRAPHY_ALIASES = {"national": "All India", "india": "All India", "delhi": "NCT of Delhi"}
CATEGORY_ALIASES = {"headline": "GENERAL", "general": "GENERAL", "cfpi": "CFPI",
                    "food inflation": "CFPI", "aubergine": "Brinjal", "eggplant": "Brinjal"}
SECTORS = ("Rural", "Urban", "Combined")

MONTHS = {name.lower(): f"{i:02}" for names in (calendar.month_name, calendar.month_abbr)
          for i, name in enumerate(names) if i}
MONTHS["sept"] = "09"
MONTH_PATTERN = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE = re.compile(
    rf"\b(?:(?P<year>20\d{{2}})-(?P<month>\d{{2}})(?P<day>-\d{{2}})?|"
    rf"(?P<name>{MONTH_PATTERN})(?:\.?\s*,?\s+(?P<name_year>20\d{{2}}))?)\b"
)
HISTORICAL = re.compile(
    r"\b(as[- ]of|as at|as known|available (?:on|by)|published (?:by|before|on)|"
    r"known by|vintage|cutoff)\b"
)
OUTSIDE = re.compile(
    r"\b(wpi|gdp|iip|forecast|predict|projected|why|causes?|drivers?|contribution|"
    r"linked|back series|revised|revision|core inflation|wholesale|arrivals|retail prices?|"
    r"average|sum|highest|lowest|rank|seasonally adjusted)\b"
)
MOM = re.compile(r"\b(month[- ]on[- ]month|mom|monthly\s+(?:price\s+)?movement|"
                 r"(?:immediately )?(?:preceding|previous|prior) (?:calendar )?month)\b")
YOY = re.compile(r"\b(yoy|year[- ](?:on|over)[- ]year|annual (?:cpi )?rate|"
                 r"annual inflation|inflation)\b")
CPI = re.compile(r"\b(cpi|consumer price index)\b")
RATE = re.compile(r"\brates?\b")
CPI_RATE = re.compile(
    r"\b(?:cpi|consumer price index) rate\b|"
    r"\brate (?:from|in) [^.!?]*\b(?:cpi|consumer price index) release\b"
)
DIRECTION = re.compile(
    r"\b(?:compared (?:with|to)|relative to|versus|vs|minus|from|than)\s*$"
)
SUBTRACTION = re.compile(r"\b(?:subtract|minus|difference)\b")
PERCENT_CHANGE = re.compile(r"\b(?:percent(?:age)? change|change in percent|by what percent)\b")
CONTEXT_REFERENCE = re.compile(
    r"\b(?:the )?(?:same|previous|established) "
    r"(?:(?:cpi )?index|series|statistic|measure|category|commodity|scope|geography|sector|edition)\b"
)
POINTS = re.compile(r"\b(percentage|index)[ -]points?\b")
INVALID_SECTOR = re.compile(r"\b(suburban|semi[- ]urban|metropolitan)\b")
FOLLOW_UP = re.compile(r"^(?:and\b|what about\b|how about\b|instead\b|same\b|"
                       r"(?:actually|rather)\b)|\b(?:instead|same|it|that figure)\b")
ABANDON = re.compile(r"^(?:cancel|never mind|forget|drop|ignore)"
                     r"(?: (?:it|that|the (?:last|pending) request))?[.!?]*$")


def normalize(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold()
                    .translate(str.maketrans("–—‑", "---")).split())


def plural(word):
    if word.endswith("y") and word[-2] not in "aeiou":
        return word[:-1] + "ies"
    if word.endswith(("o", "s", "x", "ch", "sh")):
        return word + "es"
    return word + "s"


@lru_cache(maxsize=1)
def official_labels():
    labels = {}
    for code, label, level in catalogue()["categories"]:
        labels.setdefault(normalize(label), []).append((code, level))
    return labels


def category_codes(label):
    exact = official_labels().get(label, ())
    items = [code for code, level in exact if level == "item"]
    # A leaf is the ordinary commodity lookup when its own ancestors repeat
    # its complete label. Unrelated homonyms still need clarification.
    if len(items) == 1 and all(code == items[0] or items[0].startswith(code + ".")
                               for code, _ in exact):
        return {items[0]}
    return aliases()["category"][label]


def scope_coverage(question):
    """Check geography modifiers directly, without the reconciler's span mask."""
    text = normalize(question)
    sectors = entity_patterns()["sector"]
    for geography in entity_patterns()["geography"].finditer(text):
        # Some official names include conjunctions and spaces. Match the full
        # catalogue name first, then inspect material next to its boundary.
        tail = text[geography.end():].lstrip()
        if sector := sectors.match(tail):
            tail = tail[sector.end():].lstrip()
        if tail.startswith("("):
            qualifier = re.match(r"\(([^()]*)\)", tail)
            if not qualifier or not sectors.fullmatch(qualifier[1].strip()):
                return Issue("geography", "Specify a supported CPI geography and population scope.")
            tail = tail[qualifier.end():].lstrip()
        if tail.startswith(("-", "/")):
            tail = tail[1:].lstrip()
        if re.match(r"[a-z]", tail) and not (
            entity_patterns()["category"].match(tail) or DATE.match(tail) or re.match(
                r"(?:in|during|for|as|at|on|since|from|to|and|or|versus|vs|instead|"
                r"compared|relative|minus|was|is|of|index|cpi|inflation|rate|only|please)\b", tail)
        ):
            return Issue("geography", "Specify a supported CPI geography and population scope.")
    return None


@lru_cache(maxsize=1)
def aliases():
    data = catalogue()
    categories = {}
    for code, label, level in data["categories"]:
        key = normalize(label)
        categories.setdefault(key, set()).add(code)
        if level == "item" and re.fullmatch(r"[a-z]{3,}", key) and not key.endswith("s"):
            categories.setdefault(plural(key), set()).add(code)
    for alias, target in CATEGORY_ALIASES.items():
        codes = categories.get(normalize(target), {target} if target in {"GENERAL", "CFPI"} else set())
        if len(codes) == 1:
            categories[alias] = codes
            if target == "Brinjal":
                categories[plural(alias)] = codes
    return {
        "geography": {**{normalize(g): {g} for g in data["geographies"]},
                      **{k: {v} for k, v in GEOGRAPHY_ALIASES.items()}},
        "sector": {normalize(s): {s} for s in SECTORS},
        "category": categories,
    }


@lru_cache(maxsize=1)
def entity_patterns():
    return {
        field: re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, sorted(mapping, key=len, reverse=True)))
                          + r")(?!\w)")
        for field, mapping in aliases().items()
    }


@dataclass(frozen=True)
class Issue:
    field: str
    message: str
    status: str = "clarification_required"


@dataclass
class Evidence:
    text: str
    values: dict = field(default_factory=dict)
    spans: dict = field(default_factory=dict)
    issues: list[Issue] = field(default_factory=list)
    dates: tuple = ()
    independent: bool = False
    default_measure: bool = False

    def set(self, name, value, spans):
        self.values[name] = value
        self.spans[name] = list(spans)

    def issue(self, name, message, status="clarification_required"):
        if not any(issue.field == name for issue in self.issues):
            self.issues.append(Issue(name, message, status))


def periods(evidence):
    text = evidence.text
    dates = tuple(hit for hit in DATE.finditer(text)
                  if hit[0] != "may" or not re.match(r"\s+(?:i|we|you|be|have)\b", text[hit.end():]))
    evidence.dates = dates
    if (re.search(r"\b(?:thirteenth|(?:1[3-9]|[2-9]\d)(?:st|nd|rd|th)) month\b", text)
            or re.search(r"\b20\d{2}-\d{2}-\d{2}\b", text)
            or any(m["day"] or (m["month"] and m["month"] not in MONTHS.values()) for m in dates)):
        evidence.issue("period", "Specify a valid CPI reference month and year.")
        return
    if len(dates) > 2:
        evidence.issue("period", "Specify one reference month and at most one comparison month.")
    # A year with no month must never inherit a month from a prior turn.
    consumed = {m["year"] or m["name_year"] for m in dates}
    if set(re.findall(r"\b20\d{2}\b", text)) - consumed:
        evidence.issue("period", "Which month should I use for the stated year?")


def observe(question):
    """Collect explicit evidence before considering the model or conversation."""
    text = normalize(question)
    evidence = Evidence(text)
    if HISTORICAL.search(text):
        evidence.issue("edition", "Historical as-of cutoffs are unsupported. Ask for a named final or provisional edition.", "unsupported")
    if re.search(r"\bbase(?: year)?[ =-]+(?:19\d{2}|20(?!24\b)\d{2})\b", text):
        evidence.issue("series", "This CPI workflow supports the Current series with base year 2024.", "unsupported")
    if OUTSIDE.search(text):
        evidence.issue("request", "This request is outside the supported factual CPI operations.", "unsupported")
    all_hits = []
    for name, pattern in entity_patterns().items():
        hits = list(pattern.finditer(text))
        all_hits.extend(hits)
        labels = list(dict.fromkeys(hit[0] for hit in hits))
        if name == "category" and len(labels) > 1 and "food inflation" in labels:
            if "food and beverages" in labels:
                labels.remove("food inflation")
        codes = {code for label in labels for code in (category_codes(label) if name == "category"
                                                       else aliases()[name][label])}
        if len(codes) > 1:
            evidence.issue(name, f"Choose one CPI {name}. Comparisons across {name} values are unsupported.",
                           "unsupported" if name == "geography" else "clarification_required")
        elif codes:
            evidence.set(name, codes.pop(), labels)

    periods(evidence)
    all_hits.extend(evidence.dates)
    editions = set(re.findall(r"\b(?:provisional|final)\b", text))
    if len(editions) > 1:
        evidence.issue("edition", "Choose one publication edition: final or provisional.")
    elif editions:
        edition = editions.pop()
        evidence.set("edition", edition, [edition])

    mom = MOM.search(text)
    rate = RATE.search(text)
    yoy = YOY.search(text) or CPI_RATE.search(text)
    points = POINTS.search(text)
    # The full dataset name contains “index” even when requesting inflation.
    index = re.search(r"\bindex\b", re.sub(r"\bconsumer price index\b", "consumer price series", text))
    if rate and not (mom or yoy or points):
        evidence.issue("measure", "Which rate do you mean: published year-on-year inflation or month-on-month index change?")
    named_months = len(evidence.dates)
    if mom and (yoy or points):
        evidence.issue("measure", "Do you want adjacent-month index change in percent or a difference between published rates?")
    if re.search(r"\bmonthly inflation\b", text) and not mom and not re.search(r"\byoy\b|year[- ]", text):
        evidence.issue("measure", "Do you want month-on-month index change or the published year-on-year inflation rate?")
    if index and yoy and not mom:
        evidence.issue("measure", "Choose the CPI index or the published year-on-year inflation rate.")
    if points and ((points[1] == "percentage" and index) or (points[1] == "index" and yoy)):
        evidence.issue("measure", "Percentage points compare rates. Index points compare index levels. Which do you want?")
    if mom:
        evidence.set("operation", "mom", [mom[0]])
        evidence.set("measure", "index", [mom[0]])
    if not mom:
        if yoy or (points and points[1] == "percentage"):
            evidence.set("measure", "yoy", [(yoy or points)[0]])
        elif index or points:
            evidence.set("measure", "index", [(index or points)[0]])
        elif not rate and (dataset := CPI.search(text)):
            evidence.set("measure", "index", [dataset[0]])
            evidence.default_measure = True
    if PERCENT_CHANGE.search(text) and not mom:
        evidence.issue("operation", "Specify month-on-month percentage change or a difference in points.")
    if re.search(r"\bbetween\b", text) and named_months >= 2:
        evidence.issue("comparison_period", "Which month should be the reference, and which should be subtracted?")
    if re.search(r"\b(?:not|except|excluding|without)\b", text) and all_hits:
        evidence.issue("request", "Restate the CPI scope to use without exclusions or negated alternatives.")

    if INVALID_SECTOR.search(text):
        evidence.issue("sector", "Choose a supported sector: Rural, Urban or Combined.")
    # Mask trusted labels to expose unrecognized explicit scope, including a model omission.
    mask = list(text)
    all_hits.extend(CONTEXT_REFERENCE.finditer(text))
    all_hits.extend(POINTS.finditer(text))
    all_hits.extend(MOM.finditer(text))
    for hit in all_hits:
        mask[hit.start():hit.end()] = "@" * (hit.end() - hit.start())
    residual = "".join(mask)
    # Strip grammatical links before checking locative complements. A matched
    # entity or date remains masked, so an unknown location cannot borrow its validity.
    location_text = re.sub(r"\b(?:change|movement|rise|fall) in\b|\bthe\b", " ", residual)
    location_text = re.sub(
        r"\bin\s+(?:(?:published\s+)?(?:annual\s+)?inflation|(?:the\s+)?cpi\s+"
        r"(?:data|index\b|@+)|(?:the\s+)?cpi\s*@+|percentage\s+points?)", " ", location_text)
    location_text = re.sub(r"@+\s+areas? of\s+@+", "@", location_text)
    if re.search(r"\b(?:in|across|areas? of|state of|territory of)\s+"
                 r"(?!areas?\b|both\b|percent\b|points?\b|index\b|which\b)[a-z]", location_text) or (
            "geography" in evidence.values and re.search(
                r"(?:in|across)\s+@+\s+(?:and|versus|or)\s+(?!in\b|for\b|during\b)[a-z]", location_text)):
        evidence.issue("geography", "I could not match the stated geography to the CPI catalogue.")
    if re.search(r"\b(?:for|of)\s+(?:the\s+)?(?!the\b|cpi\b|inflation\b|index\b|"
                 r"change\b|movement\b|immediately\b|previous\b|prior\b|latest\b|\w+ month\b)"
                 r"[a-z][\w -]*(?=[?.!,]|$|\s+(?:in|across|during)\b)", residual):
        evidence.issue("category", "I could not match the stated commodity or category to the CPI catalogue.")
    if re.search(r"\b(?:latest|today|yesterday|this month|last month|next month|"
                 r"last year|this year|next year|quarter|fiscal year)\b", text):
        evidence.issue("period", "Specify a calendar reference month and year.")
    if re.search(r"\b[a-z][\w-]*\s+(?:sector|areas)\b", residual):
        evidence.issue("sector", "Specify Rural, Urban or Combined for the requested sector.")
    if re.search(r"(?:^|\b(?:was|is|show|give|report|quote)\s+)(?:the\s+)?"
                 r"(?!(?:the|cpi|consumer|price|annual|monthly|headline|published|rate|how)\b)"
                 r"[a-z][\w-]*\s+(?:cpi|inflation)\b", residual):
        evidence.issue("category", "I could not match the stated commodity or category to the CPI catalogue.")

    # Require a self-contained target. An explicit year alone cannot make an elliptical turn independent.
    anchored = any(m["year"] or m["name_year"] for m in evidence.dates)
    full_target = any(k in evidence.values for k in ("geography", "category"))
    evidence.independent = bool(anchored and ("measure" in evidence.values or RATE.search(text)) and full_target
                                and not FOLLOW_UP.search(text) and not CONTEXT_REFERENCE.search(text))
    return evidence


def comparison_roles(text, hits):
    """Identify reference and baseline by their grammatical links, in mention indices."""
    first, second = hits
    prefix = text[:first.start()]
    link = text[first.end():second.start()]
    if re.search(r"\bfrom\s*$", prefix) and re.search(r"\bto\s*$", link):
        return 1, 0
    roles = r"\s+(?:as (?:the )?)?(starting (?:level|point)|baseline|end(?:ing)?[ -]?(?:level|point))\b"
    first_role = re.match(roles, link)
    second_role = re.match(roles, text[second.end():])
    if first_role and second_role:
        first_is_end, second_is_end = (match[1].startswith("end") for match in (first_role, second_role))
        if first_is_end != second_is_end:
            return (0, 1) if first_is_end else (1, 0)
    marker = DIRECTION.search(link)
    if marker:
        if marker[0].strip() == "from" and re.search(r"\bsubtract\b", prefix):
            return 1, 0
        if marker[0].strip() == "than" and not re.search(r"\b(?:higher|lower|greater|smaller)\b", prefix):
            return None
        return 0, 1
    leading = DIRECTION.search(prefix)
    if leading and leading[0].strip() not in {"from", "minus", "than"}:
        return 1, 0
    return None


def bind_statistics(evidence, previous):
    """Resolve mathematical intent separately from temporal roles."""
    if evidence.values.get("operation") == "mom":
        if POINTS.search(evidence.text):
            evidence.issue("operation", "Choose percentage change or a difference in points.")
        return
    text = evidence.text
    points = POINTS.search(text)
    subtraction = SUBTRACTION.search(text)
    if points and PERCENT_CHANGE.search(text):
        evidence.issue("operation", "Choose percentage change or a difference in points.")
    if points or subtraction:
        evidence.set("operation", "difference", [(points or subtraction)[0]])
        return
    since = len(evidence.dates) == 1 and re.search(
        r"\bsince\s*$", text[:evidence.dates[0].start()]
    )
    if len(evidence.dates) >= 2 or since:
        measure = evidence.values.get("measure", previous.measure if previous else None)
        if measure == "yoy":
            evidence.set("operation", "difference", ["published rate comparison"])
        else:
            evidence.issue("operation", "Do you want an index-point difference or a percentage change?")


def bind_periods(evidence, previous):
    """Bind dates to roles without relying on mention order or chronology."""
    if any(issue.field == "period" for issue in evidence.issues):
        return
    hits = evidence.dates
    if not hits:
        return
    years = {m["year"] or m["name_year"] for m in hits} - {None}
    operation = evidence.values.get("operation")
    if (len(hits) == 2 and len(years) == 1 and operation != "mom"
            and {m["month"] or MONTHS[m["name"]] for m in hits} == {"01", "12"}
            and any(not (m["year"] or m["name_year"]) for m in hits)):
        evidence.issue("comparison_period", "Specify both years for the December and January comparison.")
        return
    year = next(iter(years)) if len(years) == 1 else previous.period[:4] if previous and not years else None
    parsed = []
    for hit in hits:
        own_year = hit["year"] or hit["name_year"]
        if not (own_year or year):
            evidence.issue("period", "Specify the year for each reference or comparison month.")
            return
        month = hit["month"] or MONTHS[hit["name"]]
        parsed.append((f"{own_year or year}-{month}", hit[0]))
    if len(parsed) > 2:
        return
    if len(parsed) == 1:
        value, span = parsed[0]
        if re.search(r"\bsince\s*$", evidence.text[:hits[0].start()]):
            if previous and value > previous.period and not years:
                evidence.issue("comparison_period", "Specify the comparison year for the earlier month.")
            else:
                evidence.set("comparison_period", value, [span])
        else:
            evidence.set("period", value, [span])
        return

    roles = comparison_roles(evidence.text, hits)
    if roles is None:
        evidence.issue("comparison_period", "Which month is the reference, and which is the baseline to be subtracted?")
        return
    reference, span = parsed[roles[0]]
    evidence.set("period", reference, [span])
    comparison, span = parsed[roles[1]]
    if operation == "mom" and not re.search(r"\b20\d{2}\b", span):
        adjacent = shift(reference, -1)
        if comparison[-2:] == adjacent[-2:]:
            comparison = adjacent
    evidence.set("comparison_period", comparison, [span])


def request_issue(values):
    operation, measure = values.get("operation"), values.get("measure")
    reference, comparison = values.get("period"), values.get("comparison_period")
    if not reference:
        return Issue("period", "Which reference month and year should I use?")
    if not measure:
        return Issue("measure", "Do you want the CPI index or published year-on-year inflation?")
    if comparison and values.get("edition"):
        return Issue("edition", "Ask for each as-issued edition separately. Publication-edition comparisons are unsupported.",
                     "unsupported")
    if operation == "difference" and not comparison:
        return Issue("comparison_period", "Which month should I subtract from the reference month?")
    if operation == "lookup" and comparison:
        return Issue("operation", "Two months were stated. Specify a difference or request one month.")
    if operation == "mom" and (measure != "index" or comparison != shift(reference, -1)):
        return Issue("comparison_period", "Month-on-month change uses the index from the immediately preceding calendar month.")
    return None
