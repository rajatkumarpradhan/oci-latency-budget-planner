import unittest
from pathlib import Path

from lbudget.cli import EXIT_CLEAN, EXIT_INPUT_ERROR, EXIT_OVER_BUDGET, main
from lbudget.model import Hop, Plan
from lbudget.simulate import _quantile, attribute, simulate, suggest

HERE = Path(__file__).resolve().parent.parent
PLAN = Plan(name="test", target_p95_ms=800.0, draws=5000, seed=11)


def hop(name="edge", p50=10.0, p95=20.0, samples=100):
    return Hop(name, p50, p95, samples)


class QuantileTests(unittest.TestCase):
    def test_the_median_of_an_odd_list(self):
        self.assertEqual(_quantile([1.0, 2.0, 3.0], 0.5), 2.0)

    def test_interpolates_between_two_values(self):
        self.assertAlmostEqual(_quantile([0.0, 10.0], 0.25), 2.5)

    def test_the_edges(self):
        self.assertEqual(_quantile([5.0, 6.0], 0.0), 5.0)
        self.assertEqual(_quantile([5.0, 6.0], 1.0), 6.0)

    def test_an_empty_list_is_refused(self):
        with self.assertRaises(ValueError):
            _quantile([], 0.5)


class SimulateTests(unittest.TestCase):
    def test_a_single_hop_lands_near_its_own_percentiles(self):
        result = simulate([hop()], PLAN)
        self.assertAlmostEqual(result.p50_ms, 10.0, delta=1.5)
        self.assertAlmostEqual(result.p95_ms, 20.0, delta=4.0)

    def test_the_same_seed_gives_the_same_numbers(self):
        first = simulate([hop(), hop("db", 20, 60)], PLAN)
        second = simulate([hop(), hop("db", 20, 60)], PLAN)
        self.assertEqual(first.p95_ms, second.p95_ms)

    def test_a_different_seed_moves_the_numbers_a_little(self):
        other = Plan(name="other", target_p95_ms=800.0, draws=5000, seed=99)
        first = simulate([hop()], PLAN)
        second = simulate([hop()], other)
        self.assertNotEqual(first.p95_ms, second.p95_ms)
        self.assertAlmostEqual(first.p95_ms, second.p95_ms, delta=4.0)

    def test_percentiles_are_ordered(self):
        result = simulate([hop(), hop("db", 20, 60), hop("api", 30, 90)], PLAN)
        self.assertLess(result.p50_ms, result.p95_ms)
        self.assertLess(result.p95_ms, result.p99_ms)
        self.assertLess(result.p50_ms, result.mean_ms)

    def test_more_hops_mean_more_latency(self):
        one = simulate([hop()], PLAN)
        three = simulate([hop(), hop("b", 10, 20), hop("c", 10, 20)], PLAN)
        self.assertGreater(three.p95_ms, one.p95_ms)

    def test_headroom_is_positive_inside_the_budget(self):
        result = simulate([hop()], Plan(name="loose", target_p95_ms=500.0, draws=5000, seed=5))
        self.assertFalse(result.over_budget)
        self.assertGreater(result.headroom_ms, 0)

    def test_a_target_under_the_projection_is_over_budget(self):
        result = simulate([hop()], Plan(name="tight", target_p95_ms=15.0, draws=5000, seed=5))
        self.assertTrue(result.over_budget)
        self.assertLess(result.headroom_ms, 0)
        self.assertGreater(result.over_by_pct, 0)

    def test_no_hops_is_refused(self):
        with self.assertRaises(ValueError):
            simulate([], PLAN)

    def test_the_result_serialises(self):
        payload = simulate([hop()], PLAN).as_dict()
        self.assertEqual(payload["draws"], 5000)
        self.assertIn("headroom_ms", payload)


class AttributeTests(unittest.TestCase):
    def test_rows_are_sorted_by_mean(self):
        rows = attribute([hop("fast", 5, 8), hop("slow", 50, 200)])
        self.assertEqual([row.name for row in rows], ["slow", "fast"])

    def test_shares_add_up(self):
        rows = attribute([hop("a", 10, 20), hop("b", 30, 60), hop("c", 20, 40)])
        self.assertAlmostEqual(sum(row.share for row in rows), 1.0, places=3)

    def test_the_biggest_hop_holds_the_biggest_share(self):
        rows = attribute([hop("a", 10, 20), hop("b", 80, 400)])
        self.assertEqual(rows[0].name, "b")
        self.assertGreater(rows[0].share, 0.5)

    def test_no_hops_is_refused(self):
        with self.assertRaises(ValueError):
            attribute([])


class SuggestTests(unittest.TestCase):
    def test_inside_the_budget_the_advice_names_the_biggest_hop(self):
        result = simulate([hop("a", 10, 20), hop("b", 80, 400)], Plan("loose", 5000.0, 3000, 3))
        advice = suggest([hop("a", 10, 20), hop("b", 80, 400)], result)
        self.assertIn("headroom", advice[0])
        self.assertIn("b", advice[0])

    def test_over_budget_the_advice_gives_a_percentage(self):
        hops = [hop("a", 10, 20), hop("b", 80, 400)]
        result = simulate(hops, Plan("tight", 100.0, 3000, 3))
        advice = suggest(hops, result)
        self.assertIn("come down", advice[0])
        self.assertIn("b (", advice[1])

    def test_the_advice_names_at_most_three_hops(self):
        hops = [hop(f"h{index}", 10, 20) for index in range(6)]
        result = simulate(hops, Plan("tight", 10.0, 2000, 3))
        advice = suggest(hops, result)
        self.assertEqual(advice[1].count("("), 3)


class CliTests(unittest.TestCase):
    def test_the_sample_plan_is_over_budget(self):
        code = main([str(HERE / "samples" / "hops.csv"), "--plan", str(HERE / "samples" / "plan.json"), "--fail-over"])
        self.assertEqual(code, EXIT_OVER_BUDGET)

    def test_a_loose_target_passes(self):
        code = main([str(HERE / "samples" / "hops.csv"), "--plan", str(HERE / "samples" / "plan.json"), "--target-ms", "5000"])
        self.assertEqual(code, EXIT_CLEAN)

    def test_a_missing_file_is_an_input_error(self):
        self.assertEqual(main([str(HERE / "samples" / "nope.csv")]), EXIT_INPUT_ERROR)

    def test_a_zero_target_is_an_input_error(self):
        self.assertEqual(
            main([str(HERE / "samples" / "hops.csv"), "--target-ms", "0"]),
            EXIT_INPUT_ERROR,
        )

    def test_json_output_is_clean(self):
        self.assertEqual(
            main([str(HERE / "samples" / "hops.csv"), "--plan", str(HERE / "samples" / "plan.json"), "--json"]),
            EXIT_CLEAN,
        )


if __name__ == "__main__":
    unittest.main()
