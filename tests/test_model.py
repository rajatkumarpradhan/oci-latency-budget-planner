import json
import os
import tempfile
import unittest
from pathlib import Path

from lbudget.model import Hop, HopError, Plan, load_hops

HERE = Path(__file__).resolve().parent.parent
HEADER = "name,p50_ms,p95_ms,samples\n"


def write(text, suffix=".csv"):
    handle = tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False)
    handle.write(text)
    handle.close()
    return handle.name


class LoadHopTests(unittest.TestCase):
    def test_reads_the_sample(self):
        hops = load_hops(HERE / "samples" / "hops.csv")
        self.assertEqual(len(hops), 6)
        self.assertEqual(hops[0].name, "edge-tls")
        self.assertEqual(hops[-1].p95_ms, 240.0)

    def test_a_row_is_parsed(self):
        hops = load_hops(write(HEADER + "edge,10,20,100\n"))
        self.assertEqual(hops[0].p50_ms, 10.0)
        self.assertEqual(hops[0].samples, 100)

    def test_extra_columns_are_ignored(self):
        text = "name,p50_ms,p95_ms,samples,note\nedge,10,20,100,x\n"
        self.assertEqual(len(load_hops(write(text))), 1)

    def test_a_missing_column_is_refused(self):
        with self.assertRaisesRegex(HopError, "missing column"):
            load_hops(write("name,p50_ms\nedge,10\n"))

    def test_a_duplicate_hop_is_refused(self):
        with self.assertRaisesRegex(HopError, "appears twice"):
            load_hops(write(HEADER + "edge,10,20,100\nedge,11,21,100\n"))

    def test_a_p95_below_the_median_is_refused(self):
        with self.assertRaisesRegex(HopError, "below p50"):
            load_hops(write(HEADER + "edge,20,10,100\n"))

    def test_a_zero_latency_is_refused(self):
        with self.assertRaisesRegex(HopError, "greater than zero"):
            load_hops(write(HEADER + "edge,0,10,100\n"))

    def test_too_few_samples_is_refused(self):
        with self.assertRaisesRegex(HopError, "too few"):
            load_hops(write(HEADER + "edge,10,20,5\n"))

    def test_a_non_numeric_latency_is_refused(self):
        with self.assertRaisesRegex(HopError, "not a number"):
            load_hops(write(HEADER + "edge,fast,20,100\n"))

    def test_an_empty_name_is_refused(self):
        with self.assertRaisesRegex(HopError, "no name"):
            load_hops(write(HEADER + ",10,20,100\n"))

    def test_an_empty_file_is_refused(self):
        with self.assertRaisesRegex(HopError, "empty"):
            load_hops(write(""))

    def test_a_header_only_file_is_refused(self):
        with self.assertRaisesRegex(HopError, "no hops"):
            load_hops(write(HEADER))


class LognormalTests(unittest.TestCase):
    def test_the_location_is_the_log_of_the_median(self):
        hop = Hop("edge", 10.0, 20.0, 100)
        self.assertAlmostEqual(hop.mu, 2.302585, places=5)

    def test_the_spread_grows_with_the_tail(self):
        tight = Hop("tight", 10.0, 12.0, 100)
        wide = Hop("wide", 10.0, 40.0, 100)
        self.assertGreater(wide.sigma, tight.sigma)

    def test_a_zero_spread_is_floored(self):
        hop = Hop("flat", 10.0, 10.0, 100)
        self.assertGreater(hop.sigma, 0.0)

    def test_the_mean_sits_above_the_median(self):
        hop = Hop("edge", 10.0, 20.0, 100)
        self.assertGreater(hop.mean_ms, 10.0)


class PlanTests(unittest.TestCase):
    def test_the_default_plan(self):
        plan = Plan.from_file(None)
        self.assertEqual(plan.target_p95_ms, 800.0)
        self.assertEqual(plan.draws, 20000)

    def test_a_plan_file_is_read(self):
        path = write(json.dumps({"name": "checkout", "target_p95_ms": 500, "draws": 5000, "seed": 3}), ".json")
        try:
            plan = Plan.from_file(path)
        finally:
            os.unlink(path)
        self.assertEqual(plan.target_p95_ms, 500)
        self.assertEqual(plan.draws, 5000)
        self.assertEqual(plan.seed, 3)

    def test_a_zero_target_is_refused(self):
        path = write(json.dumps({"target_p95_ms": 0}), ".json")
        try:
            with self.assertRaisesRegex(HopError, "greater than zero"):
                Plan.from_file(path)
        finally:
            os.unlink(path)

    def test_too_few_draws_are_refused(self):
        path = write(json.dumps({"draws": 10}), ".json")
        try:
            with self.assertRaisesRegex(HopError, "draws"):
                Plan.from_file(path)
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
