"""Derive statistical compatibility from resolved source operands."""
from functools import lru_cache

from src.axiom.data import QueryError, shift
from src.discovery.fixtures import STORE, digest


@lru_cache(maxsize=2)
def _snapshot_digest(signature):
    return digest(STORE)


def snapshot_digest():
    s=STORE.stat()
    return _snapshot_digest((s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns))


def metadata(p,rows,spec=None):
    operation=p.operation
    if not rows:
        raise QueryError("No source operands.")
    dims=("base_year","series","geography","sector","category")
    vintages={r["vintage_kind"] for r in rows}
    # Snapshot request timestamps are transport times within one pinned database.
    # As-issued rows are publication editions and are handled separately.
    same_snapshot=vintages=={"snapshot_retrieved_at"}
    if spec:
        policy=spec["policy"]
        if policy["reject"] or any(r["series"] in policy["exclude"] for r in rows):
            raise QueryError("Reviewed rule scope excludes this series or operation.")
    for i,r in enumerate(rows):
        g=p.other_geography if i==1 and p.other_geography else p.geography
        s=p.other_sector if i==1 and p.other_sector else p.sector
        if (r["base_year"],r["series"],r["geography"],r["sector"])!=(2024,p.series,g,s):
            raise QueryError("Source observation dimensions are incompatible.")
    if operation=="yoy":
        if len(rows)!=2:
            raise QueryError("Expected two annual operands.")
        a,b=rows
        aligned=all(a[k]==b[k] for k in dims)
        lag=12 if b["period"]==shift(a["period"],-12) else None
        mapped=a["category"]==b["category"]==p.category and a["period"]==p.period
        if not (aligned and lag and mapped and same_snapshot):
            raise QueryError("Source metadata cannot establish a compatible annual pair.")
        return {"same_dimensions":aligned,"same_vintage":same_snapshot,"lag_months":lag,
                "correct_mapping":mapped,"basis_hint":"linked_index_tenths" if a["series"]=="Back" else "index_hundredths"}
    if operation=="comparison":
        if (len(rows)!=2 or any(r["category"]!=p.category for r in rows) or not same_snapshot
                or [r["period"] for r in rows]!=[p.period,p.comparison_period]):
            raise QueryError("Comparison requires the same series, category, measure and pinned publication basis.")
    if operation.startswith("contribution"):
        expect=[p.period,shift(p.period,-12)]
        if operation=="contribution_change":
            expect.extend([shift(p.period,-1),shift(p.period,-13)])
        if (len(rows)!=13*len(expect) or not same_snapshot
                or any(r["period"]!=expect[i//13] for i,r in enumerate(rows))):
            raise QueryError("Contribution requires complete compatible periods from one pinned snapshot.")
    return {}
