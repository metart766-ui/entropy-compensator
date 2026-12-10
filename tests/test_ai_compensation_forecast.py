import math
import unittest
from dataclasses import replace

from ai_compensation_forecast import (
    DEFAULT_DATA,
    CoverageFit,
    Observation,
    Retention,
    backtest,
    fit_coverage,
    forecast_path,
    outputs,
    read_observations,
)


class AICompensationForecastTests(unittest.TestCase):
    def test_coverage_fit_recovers_a_known_logit_trend(self):
        initial = CoverageFit(8100, 0.05, 0.35, 0.25, 1)
        points = [Observation(q, initial.share_at(q), 0.02) for q in range(8100, 8107)]
        fit = fit_coverage(points, ceiling=0.35)
        self.assertAlmostEqual(fit.trend_per_year, 0.25)
        self.assertAlmostEqual(fit.share_at(fit.anchor_quarter), points[-1].assisted_share)
        self.assertAlmostEqual(fit.share_at(8109), initial.share_at(8109))
        flat = fit_coverage(points, ceiling=0.35, growth_multiplier=0)
        self.assertAlmostEqual(flat.share_at(8150), points[-1].assisted_share)

    def test_backtest_does_not_fit_the_held_out_observation(self):
        points = read_observations(DEFAULT_DATA / 'observed.csv')
        altered = [*points[:-1], replace(points[-1], assisted_share=0.07)]
        settings = {'ceiling': 0.35, 'growth_multiplier': 1}
        original = backtest(points, settings)['cases'][-1]
        changed = backtest(altered, settings)['cases'][-1]
        self.assertEqual(original['predicted_share'], changed['predicted_share'])
        self.assertNotEqual(original['actual_share'], changed['actual_share'])

    def test_removed_ai_costs_output_even_with_no_skill_loss(self):
        self.assertEqual(outputs(0, 0.8, 0.6, 0.3), (1, 1))
        on, off = outputs(0.20, 0.45, 1, 0.35)
        self.assertAlmostEqual((on - off) / on, 0.07 / 1.07)
        self.assertEqual(off, 1)

    def test_identical_uptake_can_produce_improved_or_reduced_autonomy(self):
        fit = CoverageFit(8100, 0.20, 0.35, 0.25, 0)
        retention = Retention(recovery_per_year=0.40, decay_per_year=0.65, coaching_gain=0.35)
        practice = forecast_path(fit, 0.15, retention, 0.35, 8140)[-1]
        delegation = forecast_path(fit, 0.75, retention, 0.35, 8140)[-1]
        self.assertAlmostEqual(practice['assisted_work_share'], delegation['assisted_work_share'])
        self.assertGreater(practice['offline_skill_index'], 1)
        self.assertLess(delegation['offline_skill_index'], 1)
        self.assertGreater(delegation['withdrawal_loss_share'], practice['withdrawal_loss_share'])
        self.assertTrue(math.isfinite(delegation['output_with_ai']))


if __name__ == '__main__':
    unittest.main()
