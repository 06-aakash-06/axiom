"""Acquire a fixed 2026-12-04 research scope, retaining each official response."""

from concurrent.futures import ThreadPoolExecutor, as_completed

from src.sources import API, PORTAL, RAW, cpi, get_json, level, paginated, save_json

FILTER = API + "/cpi/getCpiFilterByLevelAndBaseYear"
CODES = ("division", "group", "class", "sub_class", "item")
MONTHS = [(2025, n) for n in range(1, 13)] + [(2026, n) for n in range(1, 11)]


def run():
    get_json("metadata/base_years.json", API + "/cpi/getCpiBaseYear")
    filters = {}
    for series in ("Current", "Back"):
        filters[series] = get_json(
            f"metadata/{series.lower()}_filters.json", FILTER,
            {"base_year": 2024, "level": "null", "series_code": series},
        )["data"][0]
    current = filters["Current"]
    code_sets = {
        name + "_code": ",".join(str(row[name + "_code"])
                                  for row in current["Class" if name == "class" else name])
        for name in CODES
    }
    tasks = []
    for year, month in MONTHS:
        for i, name in enumerate(CODES):
            # Chart mode chooses a level via the deepest supplied code list.
            # Group is required to reach class; keep all ancestor code domains.
            params = {key: code_sets[key] for key in list(code_sets)[:i + 1]}
            tasks.append((f"cpi/current/{year}-{month:02}/{name}",
                          {"series": "Current", "year": year, "month_code": month, **params}, name))
    tasks.append(("cpi/back", {"series": "Back"}, "general"))

    def acquire(task):
        folder, params, expected = task
        records = paginated(folder, params, viz=True)
        allowed = {"general", "division"} if expected == "division" else {expected}
        if not records or any(level(row) not in allowed for _, _, row in records):
            raise ValueError(f"{folder}: empty or wrong hierarchy level")
        return folder, len(records)

    errors = {}
    counts = {}
    with ThreadPoolExecutor(max_workers=3) as workers:
        results = {workers.submit(acquire, task): task[0] for task in tasks}
        for future in as_completed(results):
            folder = results[future]
            try:
                _, count = future.result()
                counts[folder] = count
                print(folder, count, flush=True)
            except Exception as error:
                errors[folder] = str(error)
                print(folder, error, flush=True)
    save_json(RAW / "coverage.json", {"counts": dict(sorted(counts.items())), "errors": errors})
    if errors:
        raise SystemExit(f"{len(errors)} failed partition(s)")


if __name__ == "__main__":
    run()
