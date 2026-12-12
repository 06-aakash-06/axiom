"""Build immutable, blocked splits from the official snapshot and synthetic controls."""
from collections import defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import sqlite3

ROOT = Path(os.environ.get("AXIOM_DATA_ROOT", Path(__file__).resolve().parents[2])).expanduser().resolve()
STORE = ROOT / "data/processed/cpi.sqlite"
OUTPUT = ROOT / "artifacts/phase2"
LAGS = (1, 2, 3, 4, 6, 9, 12)
SPLITS = {"dev": ("2026-01", "2026-07", 1, 25, 8),
          "test": ("2026-08", "2026-10", 26, 37, 18)}
TABLES = ("official_temporal", "official_hierarchy", "synthetic_temporal", "synthetic_hierarchy")


@dataclass(frozen=True)
class Case:
    id: str
    x: float | None
    y: float | None
    history: dict[int, float]
    children: tuple[tuple[float, float], ...]
    input_half: float
    target_half: float
    stratum: str
    source: dict


def digest(path):
    with path.open("rb") as f:
        from hashlib import file_digest
        return file_digest(f, "sha256").hexdigest()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def connect():
    return sqlite3.connect(f"{STORE.as_uri()}?mode=ro&immutable=1", uri=True)


def stable_rank(key):
    return sha256(f"axiom-v1|{key}".encode()).digest()


def keep(rows, cap, group):
    buckets = defaultdict(list)
    for row in rows:
        buckets[group(row)].append(row)
    for label in sorted(buckets):
        yield from sorted(buckets[label], key=lambda r: stable_rank(r[0]))[:cap]


def month_ordinal(period):
    return int(period[:4]) * 12 + int(period[-2:])


def official(db, bounds):
    start, end, low, high, cap = bounds
    labels = db.execute("""
        SELECT o.observation_id, o.period, geography_id, sector_id, category_code, c.level,
               index_centi, yoy_centi
        FROM observation o JOIN category c ON o.category_code=c.code
        WHERE series='Current' AND base_year=2024 AND period BETWEEN ? AND ?
          AND geography_id BETWEEN ? AND ? AND index_centi IS NOT NULL AND yoy_centi IS NOT NULL
    """, (start, end, low, high))
    temporal = []
    for oid, period, geo, sector, code, level, x, y in keep(
            labels, cap, lambda r: (r[1], r[3], r[5])):
        history = {}
        refs = {}
        for ref, when, index in db.execute("""
            SELECT observation_id, period, index_centi FROM observation
            WHERE series='Current' AND base_year=2024 AND geography_id=? AND sector_id=?
              AND category_code=? AND period<? AND index_centi IS NOT NULL
        """, (geo, sector, code, period)):
            lag = month_ordinal(period) - month_ordinal(when)
            if lag in LAGS:
                if lag in history:
                    raise ValueError(f"Duplicate lag operand for {oid}@{lag}")
                history[lag], refs[lag] = index / 100, ref
        temporal.append(Case(f"obs:{oid}", x/100, y/100, history, (), .005, .005, f"{level}:{sector}",
                             {"target": oid, "lags": refs, "period": period, "geo": geo, "series": "Current"}))

    parents = db.execute("""
        SELECT o.observation_id, o.period, geography_id, sector_id, c.code, c.level, index_centi, weight_text
        FROM observation o JOIN category c ON o.category_code=c.code
        WHERE series='Current' AND base_year=2024 AND period BETWEEN ? AND ?
          AND geography_id BETWEEN ? AND ? AND c.level<>'item' AND index_centi IS NOT NULL
    """, (start, end, low, high))
    hierarchy = []
    for oid, period, geo, sector, code, level, y, weight in keep(
            parents, cap, lambda r: (r[1], r[3], r[5])):
        children = db.execute("""
            SELECT o.observation_id, o.category_code, index_centi, weight_text
            FROM observation o JOIN category c ON c.code=o.category_code
            WHERE series='Current' AND base_year=2024 AND period=? AND geography_id=?
              AND sector_id=? AND c.parent_code=? ORDER BY c.code
        """, (period, geo, sector, code)).fetchall()
        if (not children or any(x is None or w is None or float(w) <= 0 for _, _, x, w in children)
                or len({child[1] for child in children}) != len(children)):
            raise ValueError(f"Invalid partition for {oid}")
        values = tuple((x/100, float(w)) for _, _, x, w in children)
        if abs(sum(w for _, w in values) - float(weight)) > 1e-9:
            raise ValueError(f"Weights do not close for {oid}")
        hierarchy.append(Case(f"obs:{oid}", None, y/100, {}, values, .005, .005, f"{level}:{sector}",
                              {"target": oid, "children": [r[0] for r in children],
                               "parent_weight": weight, "period": period, "geo": geo, "series": "Current"}))
    return temporal, hierarchy


def synthetic(seed, count):
    """Ground truth lives here, outside the model payload and search module."""
    rng = random.Random(seed)
    for i in range(count):
        label = ["steady", "varied", "shift"][i % 3]
        center = rng.uniform(35, 220)
        amplitude = (0.08, 13, 40)[i % 3]
        values = {k: center + rng.uniform(-amplitude, amplitude) for k in (0, *LAGS)}
        x, base = values.pop(0), values[4]
        target = round(50 * (x-base) / (x+base), 4)
        children = tuple((rng.uniform(60, 180), rng.uniform(.5, 8)) for _ in range(rng.randint(2, 8)))
        target_b = round(sum(xi*w*w for xi, w in children)/sum(w*w for _, w in children), 4)
        provenance = {"synthetic": True, "generator_seed": seed, "ordinal": i}
        yield (Case(f"sim:{seed}:a:{i}", x, target, values, (), 0, .00005, label, provenance),
               Case(f"sim:{seed}:b:{i}", None, target_b, {}, children, 0, .00005, label, provenance))


def freeze():
    manifest_path = OUTPUT / "split_manifest.json"
    if manifest_path.exists():
        verify()
        return
    manifest = {"design": SPLITS, "lags": LAGS, "snapshot_sha256": digest(STORE),
                "synthetic_seeds": {"dev": 6127, "test": 9281}, "files": {}}
    with connect() as db:
        for split, bounds in SPLITS.items():
            datasets = dict(zip(TABLES[:2], official(db, bounds), strict=True))
            datasets.update(zip(TABLES[2:], zip(*synthetic(manifest["synthetic_seeds"][split], 240)), strict=True))
            for name, cases in datasets.items():
                path = OUTPUT / "fixtures" / f"{name}.{split}.jsonl"
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("w") as f:
                    for case in cases:
                        f.write(json.dumps(asdict(case), separators=(",", ":"), allow_nan=False) + "\n")
                manifest["files"][path.name] = {"count": len(cases), "sha256": digest(path)}
    save(manifest_path, manifest)


def verify():
    manifest = json.loads((OUTPUT / "split_manifest.json").read_text())
    if digest(STORE) != manifest["snapshot_sha256"]:
        raise ValueError("Official snapshot changed")
    for name, spec in manifest["files"].items():
        if digest(OUTPUT / "fixtures" / name) != spec["sha256"]:
            raise ValueError(f"Frozen input changed: {name}")
    return manifest


def load(name, split):
    path = OUTPUT / "fixtures" / f"{name}.{split}.jsonl"
    with path.open() as f:
        for line in f:
            row = json.loads(line)
            row["history"] = {int(k): v for k, v in row["history"].items()}
            row["children"] = tuple(tuple(item) for item in row["children"])
            yield Case(**row)
