import unittest
from fractions import Fraction

from release_lab import LabService, evaluate, request_status, run, serve


class ReleaseGateTests(unittest.TestCase):
    def test_budget_boundary(self):
        self.assertTrue(evaluate([200] * 19 + [503], 200)["pass"])
        self.assertFalse(evaluate([200] * 18 + [503, 503], 200)["pass"])

    def test_unready_fails_even_with_successful_requests(self):
        self.assertFalse(evaluate([200] * 20, 503)["pass"])

    def test_transport_failure_counts(self):
        self.assertEqual(evaluate([200, 0], 200)["failed"], 1)

    def test_empty_sample_rejected(self):
        with self.assertRaises(ValueError):
            evaluate([], 200)
        with self.assertRaises(ValueError):
            evaluate([200], 200, Fraction(0))

    def test_fractional_allowance_not_rounded_up(self):
        self.assertFalse(evaluate([200] * 9 + [503], 200)["pass"])

    def test_real_loopback_endpoints(self):
        service = LabService()
        with serve(service) as base:
            self.assertEqual(request_status(base, "/live"), 200)
            self.assertEqual(request_status(base, "/ready"), 200)
            self.assertEqual(request_status(base, "/missing"), 404)

    def test_regression_rolls_back_with_verified_recovery(self):
        result = run("regression")
        self.assertEqual(result["decision"], "rollback")
        self.assertEqual(result["candidate"]["failed"], 3)
        self.assertEqual(result["candidate"]["success_pct"], 85)
        self.assertTrue(result["candidate"]["ready"])
        self.assertEqual(result["recovery"]["failed"], 0)
        self.assertTrue(result["recovery_verified"])

    def test_healthy_release_promotes(self):
        result = run("healthy")
        self.assertEqual(result["decision"], "promote")
        self.assertEqual(result["candidate"]["failed"], 0)
        self.assertNotIn("recovery", result)


if __name__ == "__main__":
    unittest.main()
