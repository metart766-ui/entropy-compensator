import asyncio
import random
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from mars_mode_stress_test import MarsModeStressTest
from paired_compensation_experiment import (
    IndependentReliabilitySimulator,
    capture_stages,
    count_survivors,
    run_pairs,
)
from server import SimulationConfig, run_simulation
from singularity_evolution import SingularityIndividual, SingularitySimulator
from siyan_experiment import SiyanSimulator


class PairedCompensationTests(unittest.TestCase):
    def test_initial_population_and_offspring_keep_the_selected_strategy(self):
        for strategy in ('serial', 'parallel', 'darwin'):
            for singularity in (False, True):
                with self.subTest(strategy=strategy, singularity=singularity):
                    random.seed(7)
                    np.random.seed(7)
                    simulator = SingularitySimulator(grid_size=6, strategy=strategy, r=1.0,
                                                     beta=0.0, base_death=0.0,
                                                     enable_singularity=singularity)
                    self.assertTrue(all(member.strategy == strategy for member in simulator.individuals))
                    simulator.run_simulation(2)
                    offspring = [member for member in simulator.individuals if member.age == 0]
                    self.assertTrue(offspring)
                    self.assertTrue(all(member.strategy == strategy for member in offspring))
                    self.assertEqual(isinstance(offspring[0], SingularityIndividual), singularity)
                    self.assertEqual(len(simulator.history['singularity_events']), 2)

    def test_dual_api_shares_initial_positions_and_environment(self):
        runs = []

        class ObservedSimulator(SingularitySimulator):
            def run_simulation(self, steps):
                positions = [(member.x, member.y) for member in self.individuals]
                initial_field = self.environment.resource_field.copy()
                super().run_simulation(steps)
                runs.append((positions, initial_field, self.environment.resource_field.copy()))

        config = SimulationConfig(grid_size=6, steps=2, dual_mode=True, seed=7)
        with patch('server.SingularitySimulator', ObservedSimulator):
            response = asyncio.run(run_simulation(config))
        self.assertEqual(response['mode'], 'dual')
        self.assertEqual(runs[0][0], runs[1][0])
        np.testing.assert_array_equal(runs[0][1], runs[1][1])
        np.testing.assert_array_equal(runs[0][2], runs[1][2])

    def test_mars_mode_passes_scheduled_volatility_to_the_environment(self):
        applied = []

        class ShortMarsSimulator(SiyanSimulator):
            def __init__(self, **kwargs):
                super().__init__(**{**kwargs, 'grid_size': 6})

            def simulation_step(self):
                applied.append(self.environment.env_sigma)
                super().simulation_step()
                self.history['alive_ratio'][-1] = 0.3 if self.step_count == 1 else 0.0

        with tempfile.TemporaryDirectory() as directory:
            with patch('mars_mode_stress_test.SiyanSimulator', ShortMarsSimulator):
                result = MarsModeStressTest(directory).run_extreme_simulation('Starship')
        self.assertEqual(len(applied), 2)
        self.assertGreater(applied[1], applied[0])
        np.testing.assert_array_equal(applied, result['env_volatility'])

    def test_independent_baseline_has_bidirectional_inherited_reliability(self):
        simulator = IndependentReliabilitySimulator(grid_size=6)
        parent = simulator.individuals[0]
        with patch('paired_compensation_experiment.random.random', return_value=0.0):
            with patch('paired_compensation_experiment.random.choice', return_value=-1):
                lower = simulator.create_individual(0, 0, 8, parent=parent)
            with patch('paired_compensation_experiment.random.choice', return_value=1):
                higher = simulator.create_individual(0, 0, 8, parent=parent)
        self.assertLess(lower.reliability, parent.reliability)
        self.assertGreater(higher.reliability, parent.reliability)
        self.assertEqual(lower.complexity, higher.complexity)
        self.assertEqual(lower.get_environment_death_prob(0.01, 0.5, 0.04),
                         parent.get_environment_death_prob(0.01, 0.5, 0.04))

    def test_assay_leaves_snapshots_intact_and_null_pair_agrees(self):
        stages = (0, 2, 4)
        settings = {'grid_size': 6, 'alpha': 0.0}
        assay = {'cohort_size': 4, 'steps': 8, 'initial_energy': 2, 'resource_mean': 0.2}
        snapshots = capture_stages('independent', settings, stages, 7)
        self.assertEqual([snapshot.step_count for snapshot in snapshots], list(stages))
        cohort = snapshots[0].individuals[:4]
        original = [vars(member).copy() for member in cohort]
        count_survivors(snapshots[0], cohort, assay, 17, alpha=0.0)
        self.assertEqual([vars(member) for member in cohort], original)

        first = list(run_pairs(('independent',), settings, stages, (7,), assay))
        second = list(run_pairs(('independent',), settings, stages, (7,), assay))
        self.assertEqual(first, second)
        self.assertEqual([row['status'] for row in first], ['ok', 'ok', 'ok'])
        self.assertTrue(all(row['p_off'] == row['p_on'] for row in first))

    def test_added_resources_do_not_reduce_survival_with_matched_draws(self):
        settings = {'grid_size': 12, 'initial_complexity': 2}
        assay = {'cohort_size': 16, 'steps': 24, 'initial_energy': 2, 'resource_mean': 0.2}
        rows = list(run_pairs(('coupled', 'independent'), settings, (0, 60, 120), (101, 102), assay))
        self.assertTrue(all(row['status'] == 'ok' for row in rows))
        self.assertTrue(all(row['survivors_on'] >= row['survivors_off'] for row in rows))
        self.assertTrue(any(row['survivors_on'] > row['survivors_off'] for row in rows))


if __name__ == '__main__':
    unittest.main()
