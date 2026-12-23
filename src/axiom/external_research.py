"""External research provider and HTTPS client; retrieved text is untrusted data.

Crossref is a no-key bibliographic search provider. Abstracts and metadata are
not proof of geographic/temporal scope; they remain candidates until verified.
"""
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import http.client
import ipaddress
import json
import re
import socket
import ssl
from time import monotonic
from urllib.parse import urlencode, urljoin, urlsplit

from src.axiom.analytical_contracts import ClaimClass, EvidenceType, ExternalEvidence


class RetrievalError(ValueError):
    pass


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() in {'script', 'style', 'noscript'}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag.lower() in {'script', 'style', 'noscript'} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def plain_text(text):
    parser = _Text()
    parser.feed(text)
    return ' '.join(' '.join(parser.parts).split())


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, ip, timeout):
        super().__init__(host, port=443, timeout=timeout, context=ssl.create_default_context())
        self.ip = ip

    def connect(self):
        raw = socket.create_connection((self.ip, 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


class _SafeHTTPS:
    """Connect to a validated public IP while authenticating the original TLS hostname."""
    def get(self, url, *, budget):
        return self._request(url, budget=budget)

    def post_tavily(self, query, api_key, *, budget, domains=None):
        payload = {'query': query, 'search_depth': 'basic', 'auto_parameters': False, 'max_results': 10,
                   'include_answer': False, 'include_raw_content': False}
        if domains:
            if (not isinstance(domains, list) or len(domains) > 20 or
                    any(not isinstance(d,str) or not re.fullmatch(r'(?:\*\.)?[a-z0-9.-]+',d) for d in domains)):
                raise ValueError('Invalid provider domain policy.')
            payload['include_domains'] = domains
        body = json.dumps(payload).encode()
        return self._request('https://api.tavily.com/search', budget=budget, body=body, api_key=api_key)

    def _request(self, url, *, budget, body=None, api_key=None):
        start = monotonic()
        for redirect in range(budget.max_redirects + 1):
            remaining = min(budget.external_request_timeout_s, budget.max_external_wall_s - (monotonic() - start))
            if remaining <= 0:
                raise TimeoutError('External wall time exceeded.')
            p = urlsplit(url)
            try:
                valid = p.scheme == 'https' and p.hostname and not p.username and not p.password and p.port in (None, 443)
            except ValueError:
                valid = False
            if not valid:
                raise RetrievalError('Only credential-free HTTPS on port 443 is permitted.')
            addresses = socket.getaddrinfo(p.hostname, 443, type=socket.SOCK_STREAM)
            ips = {entry[4][0] for entry in addresses}
            if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):
                raise RetrievalError('Host resolves to a non-public address.')
            conn = _PinnedHTTPS(p.hostname, sorted(ips)[0], remaining)
            try:
                path = p.path or '/'
                if p.query:
                    path += '?' + p.query
                headers = {'Accept': 'application/json, text/html, text/plain, application/pdf',
                           'Accept-Encoding': 'identity', 'User-Agent': 'AxiomResearch/1.0'}
                if api_key is not None:
                    headers.update({'Authorization': 'Bearer ' + api_key, 'Content-Type': 'application/json'})
                conn.request('POST' if body is not None else 'GET', path, body=body, headers=headers)
                response = conn.getresponse()
                if response.status in (301, 302, 303, 307, 308):
                    if api_key is not None:
                        raise RetrievalError('Authenticated provider redirects are forbidden.')
                    location = response.getheader('Location')
                    if not location or redirect == budget.max_redirects:
                        raise RetrievalError('Redirect limit or missing location.')
                    url = urljoin(url, location)
                    continue
                if response.status != 200:
                    raise RetrievalError(f'Provider returned HTTP {response.status}.')
                if response.getheader('Content-Encoding', 'identity').lower() not in ('', 'identity'):
                    raise RetrievalError('Compressed responses are not accepted.')
                content_type = response.getheader('Content-Type', '').split(';')[0].strip().lower()
                if content_type not in {'application/json', 'text/html', 'text/plain', 'application/pdf'}:
                    raise RetrievalError('Unsupported content type.')
                length = response.getheader('Content-Length')
                if length and (not length.isdigit() or int(length) > budget.max_doc_bytes):
                    raise RetrievalError('Response exceeds size limit.')
                data = response.read(budget.max_doc_bytes + 1)
                if len(data) > budget.max_doc_bytes:
                    raise RetrievalError('Response exceeds size limit.')
                if monotonic() - start > budget.max_external_wall_s:
                    raise TimeoutError('External wall time exceeded.')
                return url, data, content_type
            finally:
                conn.close()
        raise RetrievalError('Redirect limit exceeded.')


class CrossrefResearch:
    """Read-only Crossref search; no API key. Excerpts never become instructions."""
    def __init__(self):
        self.client = None

    def begin_job(self, budget, *, cancelled=lambda: False):
        from src.axiom.research_web import IsolatedFetcher
        self.client = IsolatedFetcher(budget, cancelled=cancelled)

    def search(self, request, *, budget):
        from src.axiom.research_web import IsolatedFetcher
        if self.client is None:
            self.begin_job(budget)
        if type(self.client) is not IsolatedFetcher:
            raise RetrievalError('Crossref requires the isolated budgeted fetcher.')
        if 'research' not in request.permitted_source_types:
            return []
        url = 'https://api.crossref.org/works?' + urlencode({'query.bibliographic': request.query, 'filter': 'has-abstract:true', 'rows': min(5, budget.max_fetched_docs)})
        _, body, _ = self.client.get(url)
        payload = json.loads(body)
        out = []
        for item in payload.get('message', {}).get('items', []):
            abstract = plain_text(item.get('abstract', ''))
            title = plain_text((item.get('title') or [''])[0])
            doi = item.get('DOI', '')
            publisher = item.get('publisher', '')
            if not all((abstract, title, doi, publisher)):
                continue
            parts = (item.get('published', {}).get('date-parts') or [[]])[0]
            date = '-'.join(str(x).zfill(2 if i else 4) for i, x in enumerate(parts)) or None
            digest = sha256(abstract.encode()).hexdigest()
            out.append(ExternalEvidence('crossref:' + doi, 'https://doi.org/' + doi, publisher,
                title, date, datetime.now(timezone.utc).isoformat(), digest, abstract[:2000],
                'Scope not independently established', EvidenceType.RESEARCH, ClaimClass.OBSERVATION,
                ('Bibliographic abstract is untrusted; scope and claims require independent review.',)))
        return out
