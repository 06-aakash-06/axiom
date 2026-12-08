"""Frozen adapter, compatibility and adversarial evidence checks."""
import unittest
from dataclasses import replace
from fractions import Fraction

from src.axiom.data import QueryError
from src.axiom.dataset_qualification import Status, qualify
from src.axiom.datasets import CoverageError, FrozenDatasets, Metadata, Request, compare_observations


OCT = "2026-10"
SEP = "2026-09"
ONION = "01.1.7.4.1.01"
CRUDE = Request("wpi", "1204010001", "All India", OCT, "index_point")
PETROL = Request("ppac", "petrol", "Chennai", OCT, "INR/litre")
DES = Request("kerala_des", "4500", "Kerala", OCT, "INR/kg")
TRANSPORT = Request("cpi", "07", "Tamil Nadu", OCT, "index_point", population="Combined")
KERALA_ONION = Request("cpi", ONION, "Kerala", OCT, "index_point", population="Combined")


class DatasetsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = FrozenDatasets()

    def test_wpi_native_codes_base_and_units(self):
        for code, expected in (("1204010001", "151.3"), ("1101020103", "270.3"), ("1101020104", "113.3")):
            with self.subTest(code=code):
                row = self.store.retrieve(replace(CRUDE, code=code))
                self.assertEqual(row.value, Fraction(expected))
                self.assertEqual((row.series.base_year, row.series.granularity), ("2022-23", "national"))
                self.assertEqual(row.publication_status, Metadata.UNKNOWN)
                self.assertIn(f"item_code={code}", row.source.url)

    def test_kerala_grades_and_measure(self):
        results = [self.store.retrieve(replace(DES, code=code)) for code in ("4500", "4487", "4501")]
        self.assertEqual([r.value for r in results], list(map(Fraction, ("59.80", "119.62", "46.12"))))
        self.assertEqual(len({r.id for r in results}), 3)
        self.assertEqual(results[0].series.base_year, Metadata.NOT_APPLICABLE)
        self.assertEqual(results[0].series.population, Metadata.UNKNOWN)
        self.assertIn("weights unknown", results[0].method)

    def test_ppac_monthly_and_daily_city_prices(self):
        for city in ("Chennai", "Delhi", "Mumbai", "Kolkata"):
            for fuel in ("petrol", "diesel"):
                request = replace(PETROL, geography=city, code=fuel)
                month = self.store.retrieve(request)
                days = [self.store.retrieve(replace(request, frequency="daily", period=f"{OCT}-{day:02}"))
                        for day in range(1, 32)]
                self.assertEqual(month.value, sum(d.value for d in days) / 31)
                self.assertEqual((month.observed, month.expected, len(month.locators)), (31, 31, 31))
                self.assertEqual(month.series.granularity, "city")
                self.assertEqual(month.vintage, "2026-11-06")
        self.assertEqual(self.store.retrieve(PETROL).value, Fraction("107.77"))

    def test_coverage_and_malformed_scope(self):
        with self.assertRaisesRegex(CoverageError, "6/30"):
            self.store.retrieve(replace(PETROL, period="2026-11"))
        with self.assertRaises(CoverageError):
            self.store.retrieve(replace(CRUDE, period="2026-11"))
        with self.assertRaises(CoverageError):
            self.store.retrieve(replace(TRANSPORT, period="2025-09", unit="percent_yoy"))
        for args in ({"geography": "Tamil Nadu"}, {"unit": "INR/kg"}, {"code": "crude"}):
            with self.subTest(args=args), self.assertRaises(QueryError):
                self.store.retrieve(replace(PETROL, **args))
        for period in ("2026-13", "2026-1", "0000-01", "2026-10-32", 202610):
            with self.subTest(period=period), self.assertRaises(QueryError):
                replace(PETROL, period=period)

    def test_source_replay_checks_scope_identity_and_derivation(self):
        for request in (CRUDE, PETROL, DES, TRANSPORT):
            with self.subTest(dataset=request.dataset):
                row = self.store.retrieve(request)
                self.assertTrue(self.store.verify(request, row))
                for corrupted in (replace(row, source=replace(row.source, digest="0" * 64)),
                                  replace(row, locators=("wrong row",)),
                                  replace(row, value=row.value + 1),
                                  replace(row, expected=row.expected + 1),
                                  replace(row, series=replace(row.series, unit="percent"))):
                    self.assertFalse(self.store.verify(request, corrupted))
                self.assertFalse(self.store.verify(replace(request, period=SEP), row))

    def test_same_series_comparisons_check_base_units_and_arithmetic(self):
        prior = replace(CRUDE, period=SEP)
        result = self.store.compare(CRUDE, prior, "percent_change")
        self.assertEqual(result.value, Fraction(352, 57))
        self.assertTrue(self.store.verify_comparison(CRUDE, prior, result))
        self.assertFalse(self.store.verify_comparison(CRUDE, prior, replace(result, unit="index_point")))
        self.assertFalse(self.store.verify_comparison(CRUDE, prior, replace(result, value=0)))
        row = result.baseline
        with self.assertRaises(QueryError):
            compare_observations(result.reference, replace(row, series=replace(row.series, base_year="2012")),
                                 "difference")
        with self.assertRaises(QueryError):
            self.store.compare(CRUDE, replace(TRANSPORT, period=SEP), "difference")
        with self.assertRaises(QueryError):
            self.store.compare(DES, replace(DES, period=SEP, code="4487"), "difference")

    def test_qualification_has_explainable_statuses(self):
        def assessment(candidate, target=TRANSPORT, periods=(SEP, OCT), **options):
            return qualify(candidate, target, periods, datasets=self.store, **options)

        self.assertEqual(assessment(TRANSPORT).status, Status.DIRECT)
        for request in (CRUDE, PETROL):
            result = assessment(request)
            self.assertEqual(result.status, Status.CONTEXT)
            reason = next(r for r in result.findings if r.dimension == "geography")
            self.assertEqual(reason.status, Status.CONTEXT)
            self.assertIn("Tamil Nadu", reason.reason)
        self.assertEqual(assessment(DES, KERALA_ONION).status, Status.CONTEXT)
        self.assertEqual(assessment(DES).status, Status.INCOMPATIBLE)
        self.assertEqual(assessment(replace(PETROL, geography="Delhi")).status, Status.INCOMPATIBLE)
        self.assertEqual(assessment(CRUDE, require_final=True).status, Status.UNKNOWN)
        self.assertEqual(assessment(TRANSPORT, require_final=True).status, Status.INSUFFICIENT)
        self.assertEqual(assessment(PETROL, periods=(OCT, "2026-11")).status, Status.INSUFFICIENT)
