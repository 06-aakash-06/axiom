"""Capture public HTTP responses and verify cached bytes before using them."""

import gzip
import hashlib
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(os.environ.get("AXIOM_DATA_ROOT", Path(__file__).resolve().parents[1])).expanduser().resolve()
API = "https://api.mospi.gov.in/api"
PORTAL = "https://esankhyiki.mospi.gov.in"
CPI = API + "/cpi/getCPIData"
RAW = ROOT / "data/raw"
PROCESSED = ROOT / "data/processed"
LOCAL = threading.local()


def session():
    if not hasattr(LOCAL, "session"):
        client = requests.Session()
        client.mount("https://", HTTPAdapter(max_retries=Retry(
            total=2, backoff_factor=1, status_forcelist=(429, 502, 503, 504),
            respect_retry_after_header=True, raise_on_status=False,
        )))
        client.headers["User-Agent"] = "MoSPI CPI academic discovery/0.1"
        LOCAL.session = client
    return LOCAL.session


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)


def save_json(path, data):
    put(path, (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode())


def fetch(name, url, params=None, *, refresh=False, accept_error=False):
    path = RAW / name
    sidecar = path.with_name(path.name + ".http.json")
    prepared = requests.Request("GET", url, params=params).prepare().url
    metadata = json.loads(sidecar.read_bytes()) if sidecar.exists() else {}
    use_cache = (not refresh and path.exists() and metadata
                 and (metadata["status"] < 400 or accept_error))
    if use_cache:
        body = path.read_bytes()
        if path.suffix == ".gz":
            body = gzip.decompress(body)
        if metadata["request_url"] != prepared or metadata["sha256"] != hashlib.sha256(body).hexdigest():
            raise ValueError(f"Cached provenance mismatch: {path}")
    else:
        response = session().get(url, params=params, timeout=(12, 90))
        body = response.content
        selected_headers = {"content-type", "content-length", "content-encoding", "last-modified",
                            "etag", "date", "retry-after", "vary", "ratelimit-policy", "ratelimit"}
        metadata = {
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_url": url, "request_url": prepared, "parameters": params or {},
            "resolved_url": response.url, "status": response.status_code,
            "headers": {k.lower(): v for k, v in response.headers.items()
                        if k.lower() in selected_headers or k.lower().startswith("x-ratelimit")},
            "sha256": hashlib.sha256(body).hexdigest(), "decoded_bytes": len(body),
        }
        put(path, gzip.compress(body, compresslevel=4, mtime=0) if path.suffix == ".gz" else body)
        save_json(sidecar, metadata)
    if metadata["status"] >= 400 and not accept_error:
        raise RuntimeError(f"HTTP {metadata['status']} for {prepared}")
    return body


def get_json(name, url, params=None, **options):
    return json.loads(fetch(name, url, params, **options))


def cpi(name, **params):
    return get_json(name, CPI, {"base_year": 2024, **params})


def level(row):
    for name in ("item", "sub_class", "class", "group"):
        if row[name] is not None:
            return name
    return "general" if row["division"] == "CPI (General)" else "division"


def paginated(folder, params, *, viz=False):
    limit = 5000 if viz else 100
    options = {"viz_req": "true"} if viz else {"limit": limit}
    first = cpi(f"{folder}/0001.json.gz", **params, **options, page=1)
    metadata = first["meta_data"]
    total = metadata["totalRecords"]
    pages = max(1, (total + limit - 1) // limit)
    if metadata["totalPages"] != pages or metadata["recordPerPage"] != limit:
        raise ValueError((folder, metadata))

    output = []
    for page in range(1, pages + 1):
        name = f"{folder}/{page:04d}.json.gz"
        result = first if page == 1 else cpi(name, **params, **options, page=page)
        expected = {**metadata, "page": page}
        count = min(limit, total - (page - 1) * limit)
        if (result["statusCode"] is not True or result["meta_data"] != expected
                or len(result["data"]) != count):
            raise ValueError((folder, expected, result.get("meta_data"), len(result["data"])))
        output.extend((name, position, row) for position, row in enumerate(result["data"], 1))
    return output
