"""Configurable general web discovery and conservative extractive evidence.

All search results and documents are untrusted data. Nothing here executes a
command, URL or instruction found in a document. Only the configured search
endpoint and selected result URLs are fetched through the isolated HTTPS worker.
"""
from __future__ import annotations
import base64
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import tempfile
from time import monotonic
from urllib.parse import urlencode, urlsplit

from src.axiom.analytical_contracts import Budget, BudgetExceeded, BudgetTracker, ClaimClass, EvidenceType, ExternalEvidence
from src.axiom.external_research import RetrievalError
from src.axiom.research_claims import assertion_text, enforce_budget_ceiling, subject_matches


class IsolatedFetcher:
    """One killable process per GET, including DNS, TLS, redirects and body read."""
    def __init__(self, budget, *, cancelled=lambda: False, clock=monotonic):
        enforce_budget_ceiling(budget)
        self.budget, self.cancelled, self.clock = budget, cancelled, clock
        self.tracker = BudgetTracker(budget)
        self.start = clock()

    def remaining(self):
        remaining = min(self.budget.max_external_wall_s, self.budget.max_job_wall_s) - (self.clock() - self.start)
        if remaining <= 0:
            raise TimeoutError('External research deadline exceeded.')
        if self.cancelled():
            raise InterruptedError('External research cancelled.')
        return remaining

    def get(self, url, *, document=False):
        return self._run({'url': url}, document=document)

    def tavily(self, query, api_key, domains=None):
        if not api_key or '\n' in api_key or '\r' in api_key:
            raise ValueError('A valid Tavily key must be configured locally.')
        return self._run({'provider': 'tavily', 'query': query, 'api_key': api_key,
                          'domains':domains}, document=False)

    def _run(self, request, *, document):
        self.remaining()
        if document:
            if self.tracker.fetched_docs >= self.budget.max_fetched_docs:
                raise BudgetExceeded('max_fetched_docs', self.budget.max_fetched_docs, self.tracker.fetched_docs + 1)
            # Count attempts, including failed and timed out fetches.
            self.tracker.record_fetched_doc()
        else:
            self.tracker.record_search()
        started = self.clock()
        payload = json.dumps(request | {'budget': asdict(self.budget)}).encode()
        proc = subprocess.Popen([sys.executable, '-m', 'src.axiom.research_web_worker'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True,
            env={'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'PYTHONIOENCODING': 'utf-8'})
        try:
            first = True
            while True:
                timeout = min(.1, self.remaining(), max(.001, self.budget.external_request_timeout_s - (self.clock() - started)))
                if self.clock() - started >= self.budget.external_request_timeout_s:
                    raise TimeoutError('External request deadline exceeded.')
                try:
                    output, _ = proc.communicate(input=payload if first else None, timeout=timeout)
                    break
                except subprocess.TimeoutExpired:
                    first = False
            if proc.returncode:
                raise RetrievalError('External request failed in isolated worker.')
            decoded = json.loads(output)
            data = base64.b64decode(decoded['body'], validate=True)
            if len(data) > self.budget.max_doc_bytes:
                raise RetrievalError('Response exceeds size limit.')
            return decoded['url'], data, decoded['content_type']
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.communicate()


@dataclass(frozen=True)
class SearchHit:
    url: str
    title: str
    snippet: str = ''


def _hit_priority(hit, request):
    """Rank untrusted discovery metadata; verification still uses fetched bodies."""
    text = (hit.title + ' ' + hit.snippet).casefold()
    geo = bool(request.geography and re.search(
        r'(?<!\w)' + re.escape(request.geography.casefold()) + r'(?!\w)', text))
    terms = {t for t in re.findall(r'[a-z]{4,}', request.evidence_need.casefold())
             if t not in {'evidence', 'report', 'about', 'from', 'with'}}
    topic = int(subject_matches(text, request.evidence_need)) + sum(bool(re.search(r'\b' + re.escape(t) + r'\b', text)) for t in terms)
    years = {x[:4] for x in (request.period_start, request.period_end) if x}
    year = bool(years.intersection(re.findall(r'\b(?:19|20)\d{2}\b', text)))
    return (geo, topic > 0, year, topic)


def _discovery_query(query):
    """Translate ISO month tokens into search-friendly calendar words."""
    focused = query.split('\nResearch question: ', 1)[0]
    def month(match):
        year, number = match.groups()
        return datetime(int(year), int(number), 1).strftime('%B %Y')
    return re.sub(r'\b((?:19|20)\d{2})-(0[1-9]|1[0-2])\b', month, focused)


# Source-independent facets keep market observations, policy instruments, and
# economic impacts from competing inside a single broad provider query.
_DISCOVERY_FACETS = {
    'fuel': ('LPG petrol diesel price revision', 'retail fuel prices transport operators'),
    'electricity tariff': ('electricity regulator tariff order domestic commercial', 'power distribution tariff schedule fuel surcharge'),
    'socioeconomic impact': ('household cooking gas commercial LPG costs', 'household energy expenditure business operating costs'),
    'weather': ('observed monsoon rainfall deficit seasonal report', 'rainfall actual departure meteorological centre'),
    'mandi': ('wholesale market arrivals prices', 'APMC mandi supply harvest agricultural marketing'),
}


def _research_queries(request):
    first = _discovery_query(request.query)
    facets = _DISCOVERY_FACETS.get(request.evidence_need)
    if not (request.geography and request.period_start and request.period_end and facets
            and '\nResearch question: ' in request.query):
        return (first,)
    subject = request.query.split('\n', 1)[0]
    subject = subject.removeprefix(request.geography + ' ').removesuffix(
        f' {request.period_start} {request.period_end}').removesuffix(' ' + request.evidence_need)
    if request.evidence_need in {'weather', 'fuel', 'electricity tariff', 'socioeconomic impact'}:
        subject = ''
    year = request.period_end[:4]
    end = _discovery_query(request.period_end)
    return tuple(' '.join(part for part in (request.geography, subject, facet, date) if part)
                 for facet, date in zip(facets, (end, year)))


def _eligible_hits(hits, policy, request):
    by_host = {}
    for hit in sorted(hits, key=lambda hit: _hit_priority(hit, request), reverse=True):
        host = (urlsplit(hit.url).hostname or '').lower()
        domain = next((d for d in sorted(policy, key=len, reverse=True)
                       if host == d or host.endswith('.' + d)), None)
        if domain and policy[domain] in request.permitted_source_types:
            bucket = by_host.setdefault(host, [])
            if all(existing.url != hit.url for existing, _ in bucket):
                bucket.append((hit, policy[domain]))
    depth = max((len(bucket) for bucket in by_host.values()), default=0)
    return [bucket[i] for i in range(depth) for bucket in by_host.values() if i < len(bucket)]


class SearxSearch:
    """SearXNG JSON API; endpoint must be explicitly configured by operator."""
    def __init__(self, endpoint, fetcher):
        parsed = urlsplit(endpoint)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.query or parsed.fragment:
            raise ValueError('Configure a credential-free HTTPS SearXNG endpoint.')
        if parsed.username or parsed.password:
            raise ValueError('Credentials are not permitted in the endpoint.')
        self.endpoint, self.fetcher = endpoint.rstrip('/'), fetcher

    def search(self, query):
        if not query.strip() or len(query) > 600:
            raise ValueError('Search query must have 1–600 characters.')
        url = self.endpoint + '/search?' + urlencode({'q': query, 'format': 'json'})
        _, body, kind = self.fetcher.get(url)
        if kind != 'application/json':
            raise RetrievalError('Search provider did not return JSON.')
        payload = json.loads(body)
        if not isinstance(payload, dict) or not isinstance(payload.get('results'), list):
            raise RetrievalError('Search response has an invalid shape.')
        hits = []
        for item in payload['results'][:20]:
            if not isinstance(item, dict):
                continue
            url, title = item.get('url'), item.get('title')
            if isinstance(url, str) and isinstance(title, str) and urlsplit(url).scheme == 'https':
                hits.append(SearchHit(url, title[:300], str(item.get('content', ''))[:500]))
        return hits


class TavilySearch:
    """Explicitly configured free-tier or authorized account; basic search only."""
    def __init__(self, api_key, fetcher, domains=None):
        self.api_key, self.fetcher, self.domains = api_key, fetcher, domains

    def search(self, query):
        if not query.strip() or len(query) > 600: raise ValueError('Search query must have 1–600 characters.')
        if self.domains:
            _, body, kind = self.fetcher.tavily(query, self.api_key, self.domains)
        else:
            _, body, kind = self.fetcher.tavily(query, self.api_key)
        if kind != 'application/json': raise RetrievalError('Search provider did not return JSON.')
        payload = json.loads(body)
        if not isinstance(payload, dict) or not isinstance(payload.get('results'), list):
            raise RetrievalError('Search response has an invalid shape.')
        return [SearchHit(item['url'], item['title'][:300], str(item.get('content', ''))[:500])
                for item in payload['results'][:20] if isinstance(item, dict)
                and isinstance(item.get('url'), str) and isinstance(item.get('title'), str)
                and urlsplit(item['url']).scheme == 'https']


class _Document(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.meta = [], {}
        self.hidden = 0
        self.title = False
        self.titles = []
        self.json_ld = []
        self.json_ld_script = None
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {'script', 'style', 'noscript', 'svg', 'template'}:
            if tag == 'script' and not self.hidden and attrs.get('type') == 'application/ld+json':
                self.json_ld_script = []
            self.hidden += 1
        if tag == 'title': self.title = True
        if tag == 'meta':
            key = (attrs.get('property') or attrs.get('name') or attrs.get('itemprop') or '').lower()
            if key and attrs.get('content'): self.meta.setdefault(key, attrs['content'])
        if tag in {'p', 'li', 'h1', 'h2', 'h3', 'br'}: self.parts.append('\n')
    def handle_endtag(self, tag):
        if tag in {'script', 'style', 'noscript', 'svg', 'template'} and self.hidden: self.hidden -= 1
        if tag == 'title': self.title = False
        if tag in {'p', 'li', 'h1', 'h2', 'h3'}: self.parts.append('\n')
    def handle_data(self, data):
        if self.title: self.titles.append(data)
        if self.json_ld_script is not None: self.json_ld_script.append(data)
        if not self.hidden: self.parts.append(data)


@dataclass(frozen=True)
class Document:
    url: str
    title: str
    publisher: str
    published_at: str | None
    retrieved_at: str
    digest: str
    text: str
    content_type: str
    body: bytes | None = None


def _valid_date(value):
    if not value: return None
    try:
        return datetime.fromisoformat(value[:10]).date().isoformat()
    except ValueError:
        return None


def _structured_publication_date(records):
    dates = set()
    for record in records:
        try:
            value = json.loads(record)
        except (ValueError, RecursionError):
            continue
        items = value if isinstance(value, list) else [value]
        for item in items[:50]:
            if not isinstance(item, dict):
                continue
            graph = item.get('@graph')
            entries = [item, *graph[:50]] if isinstance(graph, list) else [item]
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                kinds = entry.get('@type', ())
                kinds = [kinds] if isinstance(kinds, str) else kinds
                if isinstance(kinds, (list, tuple)) and any(
                        kind in ('Article', 'NewsArticle', 'Report', 'ScholarlyArticle') for kind in kinds):
                    value = entry.get('datePublished')
                    if isinstance(value, str) and (parsed := _valid_date(value)):
                        dates.add(parsed)
    return next(iter(dates)) if len(dates) == 1 else None


def _explicit_publication_date(text, *, document_header=False):
    """Read publication labels and datelines, never generic event dates."""
    labels = r'(?:(?:first )?published|released|posted)\s*(?:on\s*:?\s*|:\s*)'
    if document_header:
        labels = rf'(?:{labels}|\bdate(?:d)?\s*:\s*)'
        text = ' '.join(text.split())[:600]
    pattern = (r'\b' + labels +
               r'((?:\d{4}-\d{2}-\d{2})|(?:\d{1,2}\.\d{1,2}\.\d{4})|'
               r'(?:\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s+\d{4})|'
               r'(?:[A-Za-z]+\s+\d{1,2},?\s+\d{4}))\b')
    values = set()
    for match in re.finditer(pattern, text, re.I):
        value = re.sub(r'(?<=\d)(?:st|nd|rd|th)\b', '', match.group(1), flags=re.I)
        parsed = _valid_date(value)
        if not parsed:
            for fmt in ('%d.%m.%Y', '%d %B %Y', '%d %b %Y', '%B %d %Y', '%b %d %Y'):
                try:
                    parsed = datetime.strptime(value.replace(',', ''), fmt).date().isoformat()
                    break
                except ValueError:
                    pass
        if parsed:
            values.add(parsed)
    return next(iter(values)) if len(values) == 1 else None


def extract_pdf(body, timeout, *, cancelled=lambda: False):
    if not body.startswith(b'%PDF-'): raise RetrievalError('Invalid PDF signature.')
    with tempfile.TemporaryDirectory(prefix='axiom-pdf-') as root:
        source, target = os.path.join(root, 'input.pdf'), os.path.join(root, 'output.txt')
        with open(source, 'wb') as f: f.write(body)
        deadline = monotonic() + timeout
        proc = subprocess.Popen([sys.executable, '-m', 'src.axiom.research_pdf_worker', source, target],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
            env={'PATH': os.environ.get('PATH', '/usr/bin:/bin'), 'PYTHONIOENCODING': 'utf-8'})
        try:
            while proc.poll() is None:
                if cancelled(): raise InterruptedError('PDF extraction cancelled.')
                remaining = deadline - monotonic()
                if remaining <= 0: raise TimeoutError('PDF extraction timed out.')
                try: proc.wait(timeout=min(.1, remaining))
                except subprocess.TimeoutExpired: pass
            if proc.returncode: raise RetrievalError('PDF extraction failed.')
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
        if os.path.getsize(target) > 2_000_000: raise RetrievalError('Extracted PDF is too large.')
        with open(target, encoding='utf-8', errors='replace') as f:
            text = f.read().replace('\f', '\n\n')
        # Poppler wraps lines visually; join wrapped lines before sentence selection.
        return re.sub(r'(?<!\n)\n(?!\n)', ' ', text)


def retrieve_document(hit, fetcher):
    url, body, kind = fetcher.get(hit.url, document=True)
    retrieved = datetime.now(timezone.utc).isoformat()
    host = urlsplit(url).hostname or ''
    if kind == 'application/pdf':
        text = extract_pdf(body, min(fetcher.remaining(), fetcher.budget.external_request_timeout_s),
                           cancelled=fetcher.cancelled)
        title, publisher = hit.title, host
        date = _explicit_publication_date(text, document_header=True)
    elif kind in {'text/html', 'text/plain'}:
        raw = body.decode('utf-8', errors='replace')
        parser = _Document()
        parser.feed(raw)
        text = '\n'.join(' '.join(line.split()) for line in ''.join(parser.parts).splitlines() if line.strip())
        title = (parser.meta.get('og:title') or ' '.join(parser.titles) or hit.title).strip()[:300]
        publisher = (parser.meta.get('og:site_name') or host).strip()[:200]
        date = _valid_date(parser.meta.get('article:published_time') or parser.meta.get('datepublished') or parser.meta.get('date'))
        if date is None:
            date = _structured_publication_date(parser.json_ld) or _explicit_publication_date(text)
    else:
        raise RetrievalError('Search result is not a supported document.')
    if not title or not publisher or not text.strip(): raise RetrievalError('Document lacks usable metadata or text.')
    return Document(url, title, publisher, date, retrieved, sha256(body).hexdigest(), text[:200_000], kind, body)


@dataclass(frozen=True)
class GroundedPassage:
    citation: ExternalEvidence
    relevance_terms: tuple[str, ...]
    geography_match: bool | None
    period_match: bool | None
    claim: str


def save_evidence_body(root, document):
    """Persist a fetched capture privately by digest; never trust a pre-existing path."""
    if (not isinstance(document.body, bytes) or len(document.body) > 2 * 1024 * 1024
            or sha256(document.body).hexdigest() != document.digest):
        raise ValueError('Evidence capture digest mismatch.')
    directory = Path(root)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = directory.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) & 0o077):
        raise ValueError('Evidence directory must be owner-only and not a symlink.')
    _write_private_once(directory / (document.digest + '.body'), document.body)


def _write_private_once(path, body):
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            existing = os.fstat(stream.fileno())
            if (not stat.S_ISREG(existing.st_mode) or existing.st_uid != os.getuid()
                    or stat.S_IMODE(existing.st_mode) != 0o600
                    or stream.read(2 * 1024 * 1024 + 1) != body):
                raise ValueError('Existing evidence capture is invalid.')
        return
    with os.fdopen(fd, 'wb') as stream:
        stream.write(body)


def save_evidence_metadata(root, document, citation):
    """Preserve the source metadata needed to independently re-extract a citation."""
    if not re.fullmatch(r'web:[0-9a-f]{64}', citation.id):
        raise ValueError('Invalid capture citation identity.')
    metadata = {'citation_id':citation.id, 'canonical_url':document.url, 'title':document.title,
                'publisher':document.publisher, 'published_at':document.published_at,
                'retrieved_at':document.retrieved_at, 'content_type':document.content_type,
                'sha256':document.digest, 'excerpt':citation.excerpt,
                'body_file':document.digest+'.body'}
    body = (json.dumps(metadata, ensure_ascii=False, sort_keys=True, separators=(',',':'))+'\n').encode()
    _write_private_once(Path(root) / (citation.id[4:]+'.json'), body)


def assess_document(document, request, *, evidence_type=EvidenceType.REPORTING):
    """Extract relevant verbatim sentences; matches do not prove entailment or causality."""
    if evidence_type.value not in request.permitted_source_types: return []
    tokens = {x for x in re.findall(r'[a-z]{4,}', request.evidence_need.casefold()) if x not in {'with','from','that','this','about','evidence','report'}}
    if request.evidence_need.casefold() == 'weather' and re.search(r'\bweather\b',request.query,re.I):
        tokens.update(('rainfall','precipitation','monsoon','temperature'))
    if not tokens:
        tokens = set(re.findall(r'[a-z]{4,}', request.query.casefold()))
    chunks = re.split(r'(?<=[.!?])\s+|\n+', document.text)
    scored = []
    for chunk in chunks:
        chunk = ' '.join(chunk.split())
        if not 35 <= len(chunk) <= 800: continue
        if not assertion_text(chunk): continue
        if re.match(r'^(this|that|these|those|it|they|such)\b', chunk, re.I): continue
        # Forecasts are not observations and the shared contract has no forecast class.
        if re.search(r'\b(will|project(?:ed|ion|s)?|forecast\w*|expected|set to)\b', chunk, re.I): continue
        matches = tuple(sorted(t for t in tokens if re.search(r'\b' + re.escape(t) + r'\b', chunk.casefold())))
        if subject_matches(chunk, request.evidence_need):
            geo_score = bool(request.geography and re.search(r'(?<!\w)' + re.escape(request.geography) + r'(?!\w)', chunk, re.I))
            years = {bound[:4] for bound in (request.period_start, request.period_end) if bound}
            date_score = bool(years and any(re.search(r'\b' + re.escape(year) + r'\b', chunk) for year in years))
            scored.append((4 * geo_score + 3 * date_score + len(matches), chunk, matches))
    scored.sort(key=lambda x: -x[0])
    out = []
    for _, passage, matches in scored[:3]:
        geo = None if not request.geography else bool(re.search(r'(?<!\w)' + re.escape(request.geography) + r'(?!\w)', passage, re.I))
        # A publication date does not establish the period described by a passage.
        bounds = [x for x in (request.period_start, request.period_end) if x]
        period = None if not bounds else all(x in passage for x in bounds)
        lower = passage.casefold()
        if re.search(r'\b(caus(?:e|es|ed|al)|effect of|impact of|due to|driven by|helping|led to)\b', lower):
            classification = ClaimClass.ASSOCIATION
            limitations = ('Causal wording in source is not independently established; causal attribution withheld.',)
        elif re.search(r'\b(may|might|could|mechanism|channel)\b', lower):
            classification, limitations = ClaimClass.MECHANISM, ('Mechanism is a reported possibility, not a causal finding.',)
        elif re.search(r'\b(associated|correlat|linked|relationship)\w*', lower):
            classification, limitations = ClaimClass.ASSOCIATION, ('Association does not establish causation.',)
        else:
            classification, limitations = ClaimClass.OBSERVATION, ('Verbatim source statement; factual accuracy not independently verified.',)
        limitations += ('Automated lexical relevance and scope checks do not establish entailment.',)
        scope = (f'Geography mention: {request.geography if geo else "unverified"}; '
                 f'requested period: {" to ".join(bounds) if period else "unverified"}.')
        identity = json.dumps([document.url, document.digest, document.retrieved_at,
                               document.title, document.publisher, document.published_at, passage], ensure_ascii=False,
                              separators=(',', ':')).encode('utf-8')
        ident = 'web:' + sha256(identity).hexdigest()
        evidence = ExternalEvidence(ident, document.url, document.publisher, document.title, document.published_at,
            document.retrieved_at, document.digest, passage, scope, evidence_type, classification, limitations)
        out.append(GroundedPassage(evidence, matches, geo, period, passage))
    return out


class WebResearch:
    """ExternalResearchProtocol adapter. Source types come from operator policy, not search snippets."""
    def __init__(self, endpoint=None, *, source_types=None, max_documents=3, tavily_key=None, evidence_root=None):
        if not 1 <= max_documents <= 12: raise ValueError('max_documents must be 1–12.')
        self.endpoint = endpoint
        self.tavily_key = tavily_key
        if bool(endpoint) == bool(tavily_key):
            raise ValueError('Configure exactly one search provider.')
        self.source_types = dict(source_types or {})
        self.max_documents = max_documents
        self.evidence_root = evidence_root
        self.fetcher = None
        self.errors = []
        self.documents = {}

    def begin_job(self, budget, *, cancelled=lambda: False):
        self.fetcher = IsolatedFetcher(budget, cancelled=cancelled)
        self.errors = []
        self.documents = {}

    def search(self, request, *, budget):
        return self.search_with_reserve(request, budget=budget, remaining_requests=0)

    def search_with_reserve(self, request, *, budget, remaining_requests):
        if self.fetcher is None:
            self.begin_job(budget)
        if type(self.fetcher) is not IsolatedFetcher:
            raise RetrievalError('Web research requires the isolated budgeted fetcher.')
        self.errors = []
        policy = {domain: kind for domain, kind in self.source_types.items()
                  if kind in request.permitted_source_types}
        if not policy:
            self.errors.append('No configured source domains match the requested source types.')
            return []
        # Scope enforcement is local. Provider preferences use documented plain
        # domains and preserve a free-tier basic search for each strategy.
        restricted = TavilySearch(self.tavily_key, self.fetcher, list(policy)) if self.tavily_key else None
        first = restricted or SearxSearch(self.endpoint, self.fetcher)
        broad = TavilySearch(self.tavily_key, self.fetcher) if self.tavily_key else first
        queries = _research_queries(request)
        doc_limit = min(self.max_documents, max(0, budget.max_fetched_docs -
                        self.fetcher.tracker.fetched_docs - remaining_requests))
        attempted = set()
        out = []
        for index, query in enumerate(queries):
            if budget.max_searches - self.fetcher.tracker.searches <= remaining_requests:
                break
            provider = first if index == 0 else broad
            try:
                hits = _eligible_hits(provider.search(query), policy, request)
            except InterruptedError:
                raise
            except (OSError, ValueError) as exc:
                self.errors.append(f'Search unavailable ({type(exc).__name__}).')
                continue
            self.errors.append(f'Discovery strategy {index + 1} found {len(hits)} eligible candidates.')
            # Reserve a document attempt for refinement when no selected
            # passage has both geography and a relevant event year.
            retry = index + 1 < len(queries) and budget.max_searches - self.fetcher.tracker.searches > remaining_requests
            limit = doc_limit - int(retry and doc_limit > 1)
            for hit, configured in hits:
                if len(attempted) >= limit:
                    break
                if hit.url in attempted:
                    continue
                attempted.add(hit.url)
                try:
                    document = retrieve_document(hit, self.fetcher)
                    final_host = (urlsplit(document.url).hostname or '').lower()
                    if not any((final_host == d or final_host.endswith('.' + d)) and k == configured
                               for d, k in policy.items()):
                        self.errors.append('Redirect left the configured source policy.')
                        continue
                    if self.evidence_root is not None:
                        save_evidence_body(self.evidence_root, document)
                    for item in assess_document(document, request, evidence_type=EvidenceType(configured)):
                        if self.evidence_root is not None:
                            save_evidence_metadata(self.evidence_root, document, item.citation)
                        self.documents[item.citation.id] = document
                        out.append(item)
                except BudgetExceeded:
                    raise
                except InterruptedError:
                    raise
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    self.errors.append(f'Document unavailable ({type(exc).__name__}).')
            if any(item.geography_match and item.citation.published_at and
                   request.period_start and request.period_start[:4] in item.claim for item in out):
                break
        out.sort(key=lambda item: (bool(item.geography_match), bool(item.citation.published_at),
                                   bool(request.period_start and request.period_start[:4] in item.claim)), reverse=True)
        return [item.citation for item in out]
