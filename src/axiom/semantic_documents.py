"""Bounded, local-only retrieval over already captured official source documents."""
from hashlib import sha256
from html.parser import HTMLParser
from functools import lru_cache
from pathlib import Path
import re
import shutil
import subprocess

from src.discovery.fixtures import ROOT


_TEXT_EXTRACTS = (
    ("research/phase9a/derived/kerala_price_manual_2025.txt",
     "research/phase9a/samples/kerala_price_manual_2025.pdf"),
    ("research/phase9a/derived/kerala_agri_2024-25.txt",
     "research/phase9a/samples/kerala_agricultural_statistics_2024-25.pdf"),
)
_DOC_ROOTS = ("data/raw/publications", "research/phase9a/samples")
_TOKEN = re.compile(r"[a-z0-9]+", re.I)
_STOPWORDS = frozenset("a an and are as at be been by for from in is it of on or that the this to with".split())


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def _plain(path):
    suffix = path.suffix.casefold()
    if suffix in {".txt", ".md", ".html", ".htm", ".xml"}:
        raw = path.read_bytes()
        decoded = raw.decode("utf-8", errors="replace")
        if suffix in {".html", ".htm", ".xml"}:
            parser = _Text()
            parser.feed(decoded)
            decoded = " ".join(parser.parts)
        return decoded, raw
    if suffix == ".pdf" and shutil.which("pdftotext"):
        result = subprocess.run(
            [shutil.which("pdftotext"), "-layout", "-enc", "UTF-8", str(path), "-"],
            check=True, capture_output=True, timeout=15,
        )
        return result.stdout.decode("utf-8", errors="replace"), path.read_bytes()
    return None, None


def _documents():
    seen = set()
    for relative in _DOC_ROOTS:
        root = ROOT / relative
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if path.is_file() and path.suffix.casefold() in {".txt", ".md", ".html", ".htm", ".xml", ".pdf"}:
                resolved = path.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    yield path, path
    for extract_relative, source_relative in _TEXT_EXTRACTS:
        extract, source = ROOT / extract_relative, ROOT / source_relative
        if extract.is_file() and source.is_file() and extract.resolve() not in seen:
            yield extract, source


@lru_cache(maxsize=1)
def _corpus_pages(file_state):
    corpus = []
    for extract_relative, source_relative, _size, _mtime, _source_size, _source_mtime in file_state:
        extract_path, source_path = ROOT / extract_relative, ROOT / source_relative
        try:
            text, _extract_raw = _plain(extract_path)
            _source_text, source_bytes = _plain(source_path)
        except (OSError, subprocess.SubprocessError):
            continue
        if not text or not source_bytes:
            continue
        source_digest = sha256(source_bytes).hexdigest()
        extract_digest = sha256(text.encode("utf-8")).hexdigest()
        for page_number, page in _pages(text):
            corpus.append((extract_relative, source_relative, source_digest, extract_digest, page_number, page))
    return tuple(corpus)


def _file_state():
    rows = []
    for extract, source in _documents():
        try:
            stat, source_stat = extract.stat(), source.stat()
            rows.append((extract.relative_to(ROOT).as_posix(), source.relative_to(ROOT).as_posix(),
                         stat.st_size, stat.st_mtime_ns, source_stat.st_size, source_stat.st_mtime_ns))
        except OSError:
            continue
    return tuple(rows)


def _pages(text):
    pages = text.split("\f")
    if len(pages) == 1:
        return ((None, text),)
    return tuple((index + 1, page) for index, page in enumerate(pages) if page.strip())


class LocalOfficialDocuments:
    """Search captured documents; returns bounded excerpts with original-byte provenance."""

    def __init__(self):
        self._seen = set()

    def search(self, query, *, limit=4, max_chars=700, known_context=()):
        if (not isinstance(query, str) or not query.strip() or len(query) > 160
                or type(limit) is not int or not 1 <= limit <= 6
                or type(max_chars) is not int or not 100 <= max_chars <= 1200):
            raise ValueError("Document search needs a query, at most six hits and bounded excerpts.")
        tokens = tuple(dict.fromkeys(token.casefold() for token in _TOKEN.findall(query)))
        if not tokens:
            return {"query": query, "matches": (), "status": "no_search_terms"}
        hits = []
        context_tokens = {token.casefold() for value in known_context
                          for token in _TOKEN.findall(str(value)) if len(token) > 2}
        for _extract_relative, source_relative, source_digest, extract_digest, page_number, page in _corpus_pages(_file_state()):
            context = _best_context(page, tokens, max_chars)
            folded = context.casefold()
            exact_count = sum(folded.count(token) for token in tokens)
            present = sum(token in folded for token in tokens)
            if present == 0:
                continue
            phrase = query.casefold() in folded
            score = (int(phrase), present, exact_count)
            terms = _TOKEN.findall(folded)
            score = (*score, -abs(len(terms) - 180))
            evidence_id = sha256((source_digest + str(page_number) + context).encode()).hexdigest()
            passage_tokens = {token.casefold() for token in _TOKEN.findall(context) if len(token) > 2}
            novel_tokens = sorted(passage_tokens - context_tokens - _STOPWORDS)
            hits.append({
                "score": score,
                "match": {
                    "evidence_id": evidence_id,
                    "source": source_relative,
                    "extraction_path": _extract_relative,
                    "source_sha256": source_digest,
                    "extraction_sha256": extract_digest,
                    "locator": (f"page:{page_number}" if page_number is not None else "document:text"),
                    "authority": "captured_official_source",
                    "excerpt": context,
                    "novelty_vs_packet": {
                        "additional_terms": novel_tokens[:20],
                        "additional_term_count": len(novel_tokens),
                        "basis": "lexical comparison with prior run metadata; not semantic novelty",
                    } if context_tokens else {"basis": "metadata context unavailable"},
                },
            })
        hits.sort(key=lambda item: (tuple(-n for n in item["score"]),
                                    item["match"]["source"], item["match"]["locator"],
                                    item["match"]["evidence_id"]))
        output = []
        emitted = set()
        for item in hits:
            match = item["match"]
            if match["evidence_id"] in emitted:
                continue
            emitted.add(match["evidence_id"])
            match["new_document_evidence"] = match["evidence_id"] not in self._seen
            self._seen.add(match["evidence_id"])
            output.append(match)
            if len(output) >= limit:
                break
        return {
            "query": query,
            "matches": tuple(output),
            "status": "matches" if output else "no_local_source_match",
            "search_scope": "already captured local official documents only; no network retrieval",
        }


def validate_document_match(match):
    """Recheck captured document bytes, extracted text and the cited page locally."""
    if not isinstance(match, dict):
        return {"verified": False, "reason": "evidence card is malformed"}
    relative = match.get("source")
    if not isinstance(relative, str):
        return {"verified": False, "reason": "source path is absent"}
    source_path = (ROOT / relative).resolve()
    allowed_source = any((ROOT / folder).resolve() in source_path.parents for folder in _DOC_ROOTS)
    if not allowed_source or not source_path.is_file():
        return {"verified": False, "reason": "source is outside the local captured-document roots"}
    try:
        _source_text, raw = _plain(source_path)
    except (OSError, subprocess.SubprocessError) as error:
        return {"verified": False, "reason": f"source read failed: {type(error).__name__}"}
    extraction_relative = match.get("extraction_path", relative)
    extraction_path = (ROOT / extraction_relative).resolve()
    allowed_extract = any((ROOT / folder).resolve() in extraction_path.parents for folder in _DOC_ROOTS)
    allowed_extract = allowed_extract or any(
        extraction_path == (ROOT / extract).resolve() for extract, _source in _TEXT_EXTRACTS
    )
    if not allowed_extract or not extraction_path.is_file():
        return {"verified": False, "reason": "extraction is outside captured source roots"}
    try:
        text, _extract_raw = _plain(extraction_path)
    except (OSError, subprocess.SubprocessError) as error:
        return {"verified": False, "reason": f"extraction read failed: {type(error).__name__}"}
    if not text or not raw:
        return {"verified": False, "reason": "source text could not be read"}
    source_digest = sha256(raw).hexdigest()
    extraction_digest = sha256(text.encode("utf-8")).hexdigest()
    if source_digest != match.get("source_sha256"):
        return {"verified": False, "reason": "captured source digest mismatch"}
    if extraction_digest != match.get("extraction_sha256"):
        return {"verified": False, "reason": "captured extraction digest mismatch"}
    locator = str(match.get("locator", ""))
    page_number = int(locator[5:]) if locator.startswith("page:") and locator[5:].isdigit() else None
    pages = _pages(text)
    page = next((content for number, content in pages if number == page_number), None)
    if page is None and page_number is None:
        page = text
    excerpt = re.sub(r"\s+", " ", str(match.get("excerpt", "")).strip())
    normalized_page = re.sub(r"\s+", " ", (page or "").strip())
    if not excerpt or excerpt not in normalized_page:
        return {"verified": False, "reason": "cited passage does not match its local source page"}
    return {"verified": True, "reason": "captured artifact and passage match locally",
            "source_sha256": source_digest, "extraction_sha256": extraction_digest,
            "locator": locator, "fresh_publisher_confirmation": False}


def _best_context(page, tokens, max_chars):
    folded = page.casefold()
    positions = [match.start() for token in tokens for match in re.finditer(re.escape(token), folded)]
    if not positions:
        return ""
    candidates = []
    for center in positions:
        start = max(0, center - max_chars // 3)
        end = min(len(page), start + max_chars)
        excerpt = page[start:end]
        excerpt_folded = excerpt.casefold()
        represented = sum(token in excerpt_folded for token in tokens)
        exact = sum(excerpt_folded.count(token) for token in tokens)
        candidates.append(((represented, exact, -start), excerpt))
    excerpt = max(candidates, key=lambda item: item[0])[1]
    excerpt = excerpt.strip()
    return re.sub(r"\s+", " ", excerpt)
