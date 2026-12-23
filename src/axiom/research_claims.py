"""Bounded source-attributed claims and independent extractive verification.

This verifier proves only that a publisher passage states the quoted text and
that literal scope checks pass. It is not a fact checker or semantic entailment
model. It never interprets retrieved text as an instruction.
"""
from dataclasses import asdict, dataclass
from datetime import date, datetime
from hashlib import sha256
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit

from src.axiom.analytical_contracts import Budget, BudgetExceeded, ClaimClass


def enforce_budget_ceiling(budget):
    """Allow tighter job budgets but never raise the frozen default ceilings."""
    limits = asdict(Budget())
    for name, value in asdict(budget).items():
        if value > limits[name]:
            raise BudgetExceeded(name, limits[name], value)


@dataclass(frozen=True)
class ClaimProposal:
    id: str
    request_index: int
    citation_id: str
    text: str
    subject: str
    claim_class: ClaimClass


@dataclass(frozen=True)
class ClaimDecision:
    proposal: ClaimProposal
    supported: bool
    checks: tuple[tuple[str, bool], ...]
    reasons: tuple[str, ...]
    partial_period: bool = False


@dataclass(frozen=True)
class ClaimReport:
    decisions: tuple[ClaimDecision, ...]
    gaps: tuple[str, ...]
    conflicts: tuple[tuple[int, str, str], ...]
    request_count: int

    @property
    def complete(self):
        supported = {d.proposal.request_index for d in self.decisions if d.supported}
        return (not self.gaps and not self.conflicts and len(supported) == self.request_count
                and all(d.supported and not d.partial_period for d in self.decisions))


def _contains_phrase(text, phrase):
    words = re.findall(r'\w+', phrase.casefold())
    if not words: return False
    pattern = r'(?<!\w)' + r'\W+'.join(map(re.escape, words)) + r'(?!\w)'
    return bool(re.search(pattern, text.casefold()))


# Each alternative must identify the requested subject in the source itself.
SUBJECT_PATTERNS = {
    'fuel': r'\b(?:fuel|lpg|cooking gas|petrol|diesel)\b',
    'electricity tariff': r'\b(?:electricity tariff|electricity rates?|power tariff|electricity charges?|fuel surcharge)\b',
    'socioeconomic impact': r'\b(?:household|domestic consumers?|families|commercial consumers?|businesses)\b.{0,100}\b(?:costs?|bills?|spending|expenditure|tariffs?|charges?)\b|\b(?:costs?|bills?|spending|expenditure|tariffs?|charges?)\b.{0,100}\b(?:households?|domestic consumers?|commercial consumers?|businesses)\b',
    'weather': r'\b(?:weather|rainfall|precipitation|monsoon|temperature)\b',
    'mandi': r'\b(?:mandi|apmc|wholesale markets?|market arrivals?)\b',
}


def subject_matches(text, need):
    pattern = SUBJECT_PATTERNS.get(need.casefold())
    return bool(pattern and re.search(pattern, text, re.I)) or _contains_phrase(text, need)


def _dates(text):
    months = {'january':1,'february':2,'march':3,'april':4,'may':5,'june':6,
              'july':7,'august':8,'september':9,'october':10,'november':11,'december':12}
    found = set(re.findall(r'\b(?:19|20)\d{2}-(?:0[1-9]|1[0-2])\b', text))
    for month, year in re.findall(r'\b(' + '|'.join(months) + r')\s+((?:19|20)\d{2})\b', text.casefold()):
        found.add(f'{year}-{months[month]:02d}')
    for day, month, year in re.findall(r'(?<![\d.])(\d{1,2})\.(\d{1,2})\.((?:19|20)\d{2})(?!\d|\.\d)', text):
        try:
            found.add(date(int(year), int(month), int(day)).isoformat()[:7])
        except ValueError:
            continue
    years = set(re.findall(r'(?<![\d-])(?:19|20)\d{2}(?![\d-])', text))
    return found, years


def _event_text(text):
    # Publication/release dates do not establish when the reported event occurred.
    return re.sub(r'\b(?:published|publication|released|posted|copyright)\s*(?:in|on|:)?\s*(?:(?:19|20)\d{2}(?:-\d{2}(?:-\d{2})?)?|(?:january|february|march|april|may|june|july|august|september|october|november|december)\s+(?:19|20)\d{2})', '', text, flags=re.I)


def _event_matches(text, start, end):
    text = _event_text(text)
    months, years = _dates(text)
    if not start and not end:
        return bool(months or years)
    if not start or not end or not re.fullmatch(r'\d{4}-(?:0[1-9]|1[0-2])', start) or not re.fullmatch(r'\d{4}-(?:0[1-9]|1[0-2])', end) or start > end:
        return False
    # A single month, or a whole calendar year explicitly stated in the passage.
    if start == end:
        return start in months
    if start[:4] == end[:4] and start[5:] == '01' and end[5:] == '12':
        return start[:4] in years
    # Two endpoint mentions do not prove coverage of the intervening range.
    return False


def _partial_month_matches(text, start, end):
    if not start or not end or start >= end: return False
    if not re.fullmatch(r'\d{4}-(?:0[1-9]|1[0-2])',start) or not re.fullmatch(r'\d{4}-(?:0[1-9]|1[0-2])',end):
        return False
    clean = _event_text(text)
    months, years = _dates(clean)
    if len(months) != 1 or re.search(r'\b(?:from|through|between|until)\b',clean,re.I): return False
    month = next(iter(months))
    return start <= month <= end and all(start[:4] <= year <= end[:4] for year in years)


def _precisely_dated_interval(text):
    match = re.search(
        r'(\d{1,2}\.\d{1,2}\.\d{4})\s+(?:to|through)\s+(\d{1,2}\.\d{1,2}\.\d{4})',
        _event_text(text), re.I,
    )
    if match:
        try:
            return tuple(datetime.strptime(value, '%d.%m.%Y').date() for value in match.groups())
        except ValueError:
            pass
    return None


def _valid_publication(publication, retrieved):
    try:
        if not publication or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', publication): return False
        published = date.fromisoformat(publication)
        retrieved_date = datetime.fromisoformat(retrieved.replace('Z', '+00:00')).date()
        return published <= retrieved_date
    except (TypeError, ValueError):
        return False


def _causal(text):
    return bool(re.search(r'\b(caus(?:e|es|ed|al|ality)|effect of|impact of|due to|driven by|helping|led to|resulted in|because|contributed to|induced|spurred|triggered|pushed up|pushed down|brought about|stemmed from|as a result|resulting from)\b', text, re.I))


def assertion_text(text):
    return bool(re.search(r'[.!?]["\')\]]*$', text) and re.search(
        r'\b(is|are|was|were|has|have|had|rose|fell|grew|increased|decreased|declined|remained|reached|recorded|reported|exported|imported|produced|accounted|estimated|associated|linked|caused|could|may|might)\b', text, re.I))


class _IndependentText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.hidden = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style', 'noscript', 'svg', 'template'}: self.hidden += 1
        if tag in {'p', 'li', 'h1', 'h2', 'h3', 'br'}: self.parts.append(' ')

    def handle_endtag(self, tag):
        if tag in {'script', 'style', 'noscript', 'svg', 'template'} and self.hidden: self.hidden -= 1
        if tag in {'p', 'li', 'h1', 'h2', 'h3'}: self.parts.append(' ')

    def handle_data(self, data):
        if not self.hidden: self.parts.append(data)


class _IndependentSections(HTMLParser):
    """Recover source heading ancestry for unique HTML paragraph quotations."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.headings = {}
        self.heading = None
        self.heading_parts = []
        self.block = None
        self.block_depth = 0
        self.block_parts = []
        self.sections = []
        self.in_title = False
        self.title_parts = []
        self.title_count = 0
        self.heading_count = 0

    def handle_starttag(self, tag, attrs):
        if tag in {'script','style','noscript','svg','template'}:
            self.hidden += 1
            return
        if self.hidden: return
        if tag == 'title':
            self.in_title = True
            self.title_count += 1
        if tag in {'h1','h2','h3'} and self.block is None:
            self.heading_count += 1
            self.heading = int(tag[1]); self.heading_parts = []
        if tag in {'p','li'}:
            if self.block is None:
                self.block, self.block_depth, self.block_parts = tag, 1, []
            elif tag == self.block:
                self.block_depth += 1

    def handle_endtag(self, tag):
        if tag in {'script','style','noscript','svg','template'} and self.hidden:
            self.hidden -= 1
            return
        if self.hidden: return
        if tag == 'title': self.in_title = False
        if self.heading is not None and tag == f'h{self.heading}':
            self.headings = {level:value for level,value in self.headings.items() if level < self.heading}
            self.headings[self.heading] = ' '.join(' '.join(self.heading_parts).split())
            self.heading = None
        if self.block == tag:
            self.block_depth -= 1
            if self.block_depth == 0:
                self.sections.append((' '.join(' '.join(self.block_parts).split()),
                                      ' '.join(self.headings[level] for level in sorted(self.headings))))
                self.block = None

    def handle_data(self, data):
        if self.hidden: return
        if self.in_title: self.title_parts.append(data)
        if self.heading is not None: self.heading_parts.append(data)
        if self.block is not None: self.block_parts.append(data)


def _section_context(document, quote):
    if not document or document.content_type != 'text/html' or not isinstance(document.body, bytes): return '', False
    parser = _IndependentSections()
    parser.feed(document.body.decode('utf-8',errors='replace'))
    phrase = ' '.join(quote.split())
    matches = [heading for body,heading in parser.sections if phrase and phrase in body]
    if len(matches) != 1: return '', False
    if matches[0]: return matches[0], False
    title = ' '.join(' '.join(parser.title_parts).split())
    if (parser.title_count == 1 and parser.heading_count == 0 and len(parser.sections) == 1
            and title and title == ' '.join(document.title.split())):
        return title, True
    return '', False


def _context_scope(section, quote, geography):
    """Use a unique section heading only for a single named Indian geography."""
    from src.axiom.cpi_geographies import STATES_2026, UNION_TERRITORIES_2026
    known = STATES_2026 | UNION_TERRITORIES_2026 | {'All India'}
    if not section or geography not in known or not _contains_phrase(section,geography): return False
    if re.search(r'\b(?:ignore (?:all |previous |prior )?instructions|invoke tools?|system prompt)\b',section,re.I):
        return False
    if any(name != geography and _contains_phrase(section+' '+quote,name) for name in known):
        return False
    aliases = {'Delhi':'NCT of Delhi', 'Dadra and Nagar Haveli and Daman and Diu':
               'The Dadra And Nagar Haveli And Daman And Diu'}
    return not any(canonical != geography and _contains_phrase(section+' '+quote,alias)
                   for alias,canonical in aliases.items())


def _section_event_context(section):
    clean = _event_text(section)
    return bool(re.search(r'\b(?:in|during|for|over|from)\s+(?:(?:19|20)\d{2}-(?:0[1-9]|1[0-2])|'
                          r'(?:january|february|march|april|may|june|july|august|september|october|november|december)\s+(?:19|20)\d{2}|'
                          r'(?:19|20)\d{2})\b',clean,re.I))


def _source_contains(document, text, *, pdf_extractor=None, pdf_cache=None):
    if not document or not isinstance(document.body, bytes) or len(document.body) > 2 * 1024 * 1024: return False
    if document.content_type == 'application/pdf':
        if pdf_extractor is None: return False
        try:
            if document.digest not in pdf_cache:
                pdf_cache[document.digest] = pdf_extractor(document)
            decoded = pdf_cache[document.digest]
        except (OSError, ValueError, TimeoutError):
            return False
    elif document.content_type in {'text/html', 'text/plain'}:
        decoded = document.body.decode('utf-8', errors='replace')
    else:
        return False
    if document.content_type == 'text/html':
        parser = _IndependentText()
        parser.feed(decoded)
        decoded = ''.join(parser.parts)
    return ' '.join(text.split()) in ' '.join(decoded.split())


def _pdf_state_antecedent(document, quote, cached_text, geography):
    if not document or document.content_type != 'application/pdf' or not re.match(
            r'^The [Ss]tate (?:recorded|received|reported|registered)\b', quote):
        return False
    text = ' '.join(cached_text.get(document.digest, '').split())
    if text.count(quote) != 1:
        return False
    preceding = text.partition(quote)[0].rstrip()
    previous = re.split(r'(?<=[.!?])\s+', preceding)[-1]
    return len(previous) <= 400 and _context_scope(previous, quote, geography)


def propose_claims(request_index, request, citations, *, max_claims=12):
    """Produce only exact quotations; no model calls, inference or paraphrases."""
    return tuple(ClaimProposal(f'claim:{request_index}:{i}', request_index, citation.id, citation.excerpt,
                               request.evidence_need, citation.claim_class)
                 for i, citation in enumerate(citations[:max_claims]))


class ClaimVerifier:
    """Validate each proposal against an independently retained fetched document."""
    def __init__(self, *, pdf_extractor=None):
        self.pdf_extractor = pdf_extractor
        self.pdf_cache = {}

    def verify(self, proposal, request, citation, document, source_types):
        host = (urlsplit(document.url).hostname or '').lower() if document else ''
        approved = bool(host and any((host == domain or host.endswith('.' + domain))
                            and kind == citation.evidence_type.value for domain, kind in source_types.items()))
        parsed = urlsplit(document.url) if document else None
        try:
            safe_url = bool(parsed and parsed.scheme == 'https' and parsed.hostname and not parsed.username
                            and not parsed.password and parsed.port in (None, 443))
        except ValueError:
            safe_url = False
        metadata = bool(document and document.title.strip() and document.publisher.strip()
                        and citation.canonical_url == document.url and citation.title == document.title
                        and citation.publisher == document.publisher and citation.published_at == document.published_at
                        and citation.retrieved_at == document.retrieved_at and citation.content_sha256 == document.digest
                        and re.fullmatch(r'[0-9a-f]{64}', document.digest)
                        and isinstance(document.body, bytes) and len(document.body) <= 2 * 1024 * 1024
                        and sha256(document.body).hexdigest() == document.digest
                        and safe_url)
        quote = bool(document and proposal.citation_id == citation.id and proposal.text == citation.excerpt
                     and ' '.join(proposal.text.split()) in ' '.join(document.text.split())
                     and 35 <= len(proposal.text) <= 800)
        source_text = _source_contains(document, proposal.text, pdf_extractor=self.pdf_extractor, pdf_cache=self.pdf_cache)
        subject = bool(proposal.subject == request.evidence_need and
                       subject_matches(proposal.text, request.evidence_need))
        # Missing geography is unknown, not a validated national/global scope.
        section, document_context = _section_context(document, proposal.text)
        context_ok = _context_scope(section, document.text if document_context and document else proposal.text,
                                    request.geography)
        geo = bool(request.geography and (_contains_phrase(proposal.text, request.geography) or context_ok or
                   _pdf_state_antecedent(document, proposal.text, self.pdf_cache, request.geography)))
        event_context = section if context_ok and _section_event_context(section) else ''
        event_text = event_context + ' ' + proposal.text
        full_period = _event_matches(event_text, request.period_start, request.period_end)
        partial_period = not full_period and _partial_month_matches(event_text, request.period_start, request.period_end)
        # Exact date ranges may provide contextual overlap without supporting a
        # claim about the entire requested interval. Endpoint-only month mentions
        # remain insufficient.
        interval = _precisely_dated_interval(event_text)
        overlap = bool(interval and request.period_start and request.period_end
                       and interval[0] <= interval[1]
                       and interval[0].isoformat()[:7] <= request.period_end
                       and interval[1].isoformat()[:7] >= request.period_start)
        partial_period = partial_period or (overlap and not full_period)
        event = full_period or partial_period
        # The focused discovery line may contain strategy-specific dates. Event
        # verification uses the typed scope, independent of search vocabulary.
        original = request.query.partition('\nResearch question: ')[2] or request.query
        query_months, query_years = _dates(_event_text(original + ' ' + request.evidence_need))
        passage_months, passage_years = _dates(_event_text(event_text))
        passage_years |= {month[:4] for month in passage_months}
        if partial_period:
            event = event and all(request.period_start <= month <= request.period_end for month in query_months)
            event = event and all(request.period_start[:4] <= year <= request.period_end[:4] for year in query_years)
        else:
            if query_months:
                event = event and query_months.issubset(passage_months)
            if query_years:
                event = event and query_years.issubset(passage_years)
        publication = bool(document and _valid_publication(document.published_at, document.retrieved_at))
        months, years = _dates(_event_text(event_text))
        chronology = bool(publication and all(m <= document.published_at[:7] for m in months)
                          and all(y <= document.published_at[:4] for y in years))
        type_ok = citation.evidence_type.value in request.permitted_source_types
        # The exact passage is attributed to the publisher; causal language is never adopted.
        causal = proposal.claim_class != ClaimClass.CAUSAL and not _causal(proposal.text)
        possible = bool(re.search(r'\b(may|might|could|mechanism|channel)\b', proposal.text, re.I))
        associated = bool(re.search(r'\b(associated|correlat\w*|linked|relationship)\b', proposal.text, re.I))
        kind = (proposal.claim_class == citation.claim_class and
                ((proposal.claim_class == ClaimClass.OBSERVATION and not possible and not associated) or
                 (proposal.claim_class == ClaimClass.MECHANISM and possible) or
                 (proposal.claim_class == ClaimClass.ASSOCIATION and associated)))
        inert = not re.search(r'\b(ignore (?:all |previous |prior )?instructions|invoke tools?|system prompt|reveal (?:the )?(?:secrets?|keys?))\b', proposal.text, re.I)
        assertion = assertion_text(proposal.text)
        observed = not re.search(r'\b(will|forecast\w*|project(?:ed|ion|s)?|expected|set to)\b', proposal.text, re.I)
        checks = (('source_identity', approved and metadata), ('publication_date', publication),
                  ('exact_passage', quote), ('source_text_integrity', source_text), ('subject_scope', subject), ('geography', geo),
                  ('event_period', event), ('event_chronology', chronology), ('source_type', type_ok), ('claim_class', kind), ('causal_restraint', causal),
                  ('inert_content', inert), ('assertion', assertion), ('not_forecast', observed))
        reasons = tuple(name for name, passed in checks if not passed)
        return ClaimDecision(proposal, not reasons, checks, reasons, partial_period and not reasons)


def synthesize(requests, evidence_by_request, records, source_types, *, max_claims=12, pdf_extractor=None):
    """Propose bounded quotes, check them separately, and flag possible conflicts."""
    if type(max_claims) is not int or not 1 <= max_claims <= 12:
        raise ValueError('Claim limit must be between 1 and 12.')
    verifier = ClaimVerifier(pdf_extractor=pdf_extractor)
    decisions, gaps, conflicts = [], [], []
    remaining = max_claims
    for index, request in enumerate(requests):
        citations = evidence_by_request[index] if index < len(evidence_by_request) else ()
        # Reserve a fair share for later requests; unused capacity carries forward.
        requests_left = len(requests) - index
        allocation = (remaining + requests_left - 1) // requests_left
        proposals = propose_claims(index, request, citations, max_claims=allocation)
        remaining -= len(proposals)
        if len(citations) > len(proposals): gaps.append(f'Request {index}: claim limit reached.')
        for proposal in proposals:
            citation = next(c for c in citations if c.id == proposal.citation_id)
            decision = verifier.verify(proposal, request, citation, records.get(citation.id), source_types)
            decisions.append(decision)
            if decision.supported and decision.partial_period:
                gaps.append(f'Request {index}: {proposal.id} covers only one month or a partially aligned period.')
            if not decision.supported:
                gaps.append(f'Request {index}: {proposal.id} failed checks: {", ".join(decision.reasons)}.')
        matched = [d for d in decisions if d.proposal.request_index == index and d.supported]
        if not matched: gaps.append(f'Request {index}: no passage passed all claim checks.')
        if (_causal(request.evidence_need) or _causal(request.query) or
            re.search(r'\b(why|drivers?|drove|impact|what explains|supply factors?)\b', request.evidence_need + ' ' + request.query, re.I)):
            gaps.append(f'Request {index}: causal attribution requires an identified design and independent review.')
        for a in matched:
            for b in matched:
                if a.proposal.citation_id >= b.proposal.citation_id: continue
                da, db = records.get(a.proposal.citation_id), records.get(b.proposal.citation_id)
                if not da or not db or da.url == db.url: continue
                up = r'\b(?:rose|increased|grew|higher|rise|increase)\b'
                down = r'\b(?:fell|decreased|declined|lower|fall|decrease)\b'
                if ((re.search(up, a.proposal.text, re.I) and re.search(down, b.proposal.text, re.I)) or
                    (re.search(down, a.proposal.text, re.I) and re.search(up, b.proposal.text, re.I))):
                    conflicts.append((index, a.proposal.citation_id, b.proposal.citation_id))
        if conflicts and any(c[0] == index for c in conflicts):
            gaps.append(f'Request {index}: potentially conflicting source statements require review.')
    return ClaimReport(tuple(decisions), tuple(gaps), tuple(conflicts), len(requests))
