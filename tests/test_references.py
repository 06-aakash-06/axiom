"""Assignment numbers are expectations only; measurements come from MoSPI."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import os
import unittest

from src.releases import references_from_pdf
from src.sources import CPI, get_json

REFERENCE = {
    ("2026-10", "All India", "CPI (General)"): ("110.05", "6.09"),
    ("2026-09", "All India", "CPI (General)"): ("109.49", "5.54"),
    ("2026-10", "All India", "Food and beverages"): ("112.78", "8.51"),
    ("2026-10", "Tamil Nadu", "CPI (General)"): ("111.01", "7.29"),
}


class ReferenceValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = "validation"
        if os.environ.get("MOSPI_LIVE_VALIDATION") == "1":
            folder += "/live/" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")

        def load(month):
            data = get_json(
                f"{folder}/division_{month}.json", CPI,
                {"base_year": 2024, "series": "Current", "year": 2026, "month_code": month,
                 "state_code": "1,31", "sector_code": 3, "division_code": "0,1", "viz_req": "true", "page": 1},
            )
            if data["meta_data"]["totalPages"] != 1 or data["meta_data"]["totalRecords"] != len(data["data"]):
                raise ValueError("Validation query is incomplete")
            return data["data"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            pages = list(pool.map(load, (9, 10)))
        cls.responses = {f"2026-{m:02}": records for m, records in zip((9, 10), pages)}
        cls.release = references_from_pdf()

    def check_observation(self, period, geo, category):
        key = period, geo, category
        year, month = period.split("-")
        rows = [r for r in self.responses[period]
                if (r["state"], r["sector"], r["division"]) == (geo, "Combined", category)
                and r["base_year"] == "2024" and r["series"] == "Current" and r["year"] == year
                and r["month"] == {"09": "September", "10": "October"}[month]
                and r["group"] is None]
        self.assertEqual(len(rows), 1, rows)
        observed = Decimal(rows[0]["index"]), Decimal(rows[0]["inflation"])
        self.assertEqual(observed, tuple(map(Decimal, REFERENCE[key])), f"eSankhyiki {key}")
        self.assertEqual(observed, self.release[key], f"November 12 MoSPI release {key}")

    def test_all_india_october_general(self):
        self.check_observation("2026-10", "All India", "CPI (General)")

    def test_all_india_september_general(self):
        self.check_observation("2026-09", "All India", "CPI (General)")

    def test_all_india_october_food_and_beverages(self):
        self.check_observation("2026-10", "All India", "Food and beverages")

    def test_tamil_nadu_october_general(self):
        self.check_observation("2026-10", "Tamil Nadu", "CPI (General)")
