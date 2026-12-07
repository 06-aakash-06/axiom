"""Acquire matching 2012-base national headline for the 2024 Back diagnostic."""

from math import ceil

from src.sources import CPI, get_json


def read_legacy():
    params = {
        "base_year": 2012, "level": "Group", "series": "Current",
        "year": ",".join(str(y) for y in range(2013, 2025)),
        "state_code": 99, "group_code": 0, "limit": 100,
    }

    def page(n):
        return get_json(f"bridge/legacy_page_{n}.json.gz", CPI, {**params, "page": n})

    first = page(1)
    stats = first["meta_data"]
    pages = ceil(stats["totalRecords"] / params["limit"])
    if pages != stats["totalPages"] or stats["recordPerPage"] != params["limit"]:
        raise ValueError(stats)
    records = []
    for n in range(1, pages + 1):
        response = first if n == 1 else page(n)
        if response["meta_data"] != {**stats, "page": n} or not response["statusCode"]:
            raise ValueError(response["meta_data"])
        records.extend(response["data"])
    if len(records) != stats["totalRecords"]:
        raise ValueError("Incomplete legacy bridge sample")
    return records


if __name__ == "__main__":
    print(f"{len(read_legacy())} national General legacy records")
