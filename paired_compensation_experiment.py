"""检验同一种群在演化的不同阶段对资源获取代偿的依赖。"""

import argparse
import copy
import csv
import json
import platform
import random
from pathlib import Path
from statistics import fmean

import numpy as np

from siyan_experiment import Environment, Individual, SiyanSimulator


INITIAL_RELIABILITY = 0.98
RELIABILITY_MUTATION_RATE = 0.10
RELIABILITY_MUTATION_STEP = 0.01
COMPLEXITY_MUTATION_RATE_PER_DIRECTION = 0.05
MODEL_SETTINGS = {
    'coupled': {'gamma': 1.5, 'beta': 0.5, 'n_scale': 0.6},
    'independent': {'gamma': 0.0, 'beta': 0.5, 'n_scale': 0.0},
}
RESULT_FIELDS = (
    'model', 'seed', 'evolution_seed', 'assay_seed', 'stage', 'evolution_step',
    'population_size', 'cohort_size', 'status', 'mean_complexity', 'mean_reliability',
    'survivors_off', 'survivors_on', 'p_off', 'p_on', 'compensation_effect',
)


class IndependentReliabilityIndividual(Individual):
    def __init__(self, x, y, complexity, energy, reliability):
        super().__init__(x, y, complexity, energy)
        self.reliability = reliability

    def get_reliability_survival_prob(self, r, n0, n_scale):
        return self.reliability

    def get_environment_death_prob(self, base_death, beta, delta_e):
        return min(1.0, base_death + beta * delta_e)


class IndependentReliabilitySimulator(SiyanSimulator):
    def create_individual(self, x, y, complexity, parent=None):
        reliability = INITIAL_RELIABILITY if parent is None else parent.reliability
        if parent is not None and random.random() < RELIABILITY_MUTATION_RATE:
            change = random.choice((-1, 1)) * RELIABILITY_MUTATION_STEP
            reliability = min(0.999, max(0.01, reliability + change))
        return IndependentReliabilityIndividual(x, y, complexity, self.initial_energy, reliability)


def seed_simulation(seed):
    random.seed(seed)
    np.random.seed(seed)


def capture_stages(model, settings, stages, seed):
    seed_simulation(seed)
    simulator_class = IndependentReliabilitySimulator if model == 'independent' else SiyanSimulator
    simulator = simulator_class(**settings)
    snapshots = []
    for stage in stages:
        while simulator.step_count < stage:
            simulator.simulation_step()
        snapshots.append(copy.deepcopy(simulator))
    return snapshots


def count_survivors(snapshot, cohort, assay, seed, alpha):
    seed_simulation(seed)
    simulator = copy.copy(snapshot)
    simulator.alpha = alpha
    simulator.birth_energy_threshold = float('inf')
    simulator.step_count = 0
    simulator.history = {key: [] for key in snapshot.history}
    grid_size = simulator.grid_size
    simulator.environment = Environment(grid_size, assay['resource_mean'], simulator.r_noise,
                                        simulator.env_sigma, simulator.resource_clustering)
    simulator.grid = [[None for _ in range(grid_size)] for _ in range(grid_size)]
    simulator.individuals = copy.deepcopy(cohort)

    # 每个阶段用同一组位置和起始能量，存续指标只统计原队列。
    positions = random.Random(seed).sample(range(grid_size * grid_size), len(cohort))
    for position, individual in zip(positions, simulator.individuals):
        individual.x, individual.y = divmod(position, grid_size)
        individual.energy = assay['initial_energy']
        simulator.grid[individual.x][individual.y] = individual

    survival_rng = np.random.default_rng(np.random.SeedSequence([seed, 1]))
    for _ in range(assay['steps']):
        draws = survival_rng.random((grid_size, grid_size, 2))
        simulator.simulation_step(survival_draws=draws)
    return len(simulator.individuals)


def run_pairs(models, settings, stages, seeds, assay):
    for seed in seeds:
        evolution_seed, assay_seed = map(int, np.random.SeedSequence(seed).generate_state(2))
        for model in models:
            snapshots = capture_stages(model, {**settings, **MODEL_SETTINGS[model]}, stages, evolution_seed)
            for stage, snapshot in zip(('early', 'middle', 'late'), snapshots):
                population_size = len(snapshot.individuals)
                cohort_size = assay['cohort_size']
                row = dict(model=model, seed=seed, evolution_seed=evolution_seed, assay_seed=assay_seed,
                           stage=stage, evolution_step=snapshot.step_count, population_size=population_size,
                           cohort_size=0, status='extinct' if population_size == 0 else 'insufficient_population')
                if population_size >= cohort_size:
                    cohort = random.Random(assay_seed).sample(snapshot.individuals, cohort_size)
                    survivors_off = count_survivors(snapshot, cohort, assay, assay_seed, alpha=0.0)
                    survivors_on = count_survivors(snapshot, cohort, assay, assay_seed, alpha=snapshot.alpha)
                    row.update(cohort_size=cohort_size, status='ok',
                               mean_complexity=fmean(member.complexity for member in cohort),
                               mean_reliability=fmean(member.get_reliability_survival_prob(
                                   snapshot.r, snapshot.n0, snapshot.n_scale) for member in cohort),
                               survivors_off=survivors_off, survivors_on=survivors_on,
                               p_off=survivors_off / cohort_size, p_on=survivors_on / cohort_size,
                               compensation_effect=(survivors_on - survivors_off) / cohort_size)
                yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('experiment_runs/paired_pilot'))
    parser.add_argument('--model', choices=('both', 'coupled', 'independent'), default='both')
    parser.add_argument('--seeds', nargs='+', type=int, default=[101, 102, 103, 104, 105, 106, 107, 108])
    parser.add_argument('--stages', nargs=3, type=int, default=[0, 60, 120], metavar=('EARLY', 'MIDDLE', 'LATE'))
    parser.add_argument('--grid-size', type=int, default=12)
    parser.add_argument('--cohort-size', type=int, default=16)
    parser.add_argument('--probe-steps', type=int, default=24)
    parser.add_argument('--probe-resource', type=float, default=0.2)
    parser.add_argument('--probe-energy', type=float, default=2.0)
    args = parser.parse_args()

    if args.output.exists():
        parser.error(f'输出目录已存在，请指定新目录: {args.output}')
    if min(args.seeds) < 0 or len(set(args.seeds)) != len(args.seeds):
        parser.error('--seeds 必须是互不相同的非负整数')
    if not 0 <= args.stages[0] < args.stages[1] < args.stages[2]:
        parser.error('--stages 必须是严格递增的三个非负整数')
    if args.grid_size < 2 or not 1 <= args.cohort_size <= args.grid_size ** 2 or args.probe_steps < 1:
        parser.error('网格至少为 2×2，队列人数须在网格容量内，测试步数须大于零')
    if not np.isfinite(args.probe_resource) or args.probe_resource < 0:
        parser.error('--probe-resource 必须是有限的非负数')
    if not np.isfinite(args.probe_energy) or args.probe_energy <= 0:
        parser.error('--probe-energy 必须是有限的正数')

    models = tuple(MODEL_SETTINGS) if args.model == 'both' else (args.model,)
    settings = dict(grid_size=args.grid_size, initial_complexity=2, r=INITIAL_RELIABILITY,
                    p_up=COMPLEXITY_MUTATION_RATE_PER_DIRECTION,
                    p_down=COMPLEXITY_MUTATION_RATE_PER_DIRECTION / (1 - COMPLEXITY_MUTATION_RATE_PER_DIRECTION))
    assay = dict(cohort_size=args.cohort_size, steps=args.probe_steps,
                 resource_mean=args.probe_resource, initial_energy=args.probe_energy)
    rows = list(run_pairs(models, settings, args.stages, args.seeds, assay))

    args.output.mkdir(parents=True)
    with (args.output / 'pairs.csv').open('w', encoding='utf-8', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    config = dict(seeds=args.seeds, stages=args.stages, assay=assay,
                  models={model: {**settings, **MODEL_SETTINGS[model]} for model in models},
                  independent_reliability=dict(mutation_rate=RELIABILITY_MUTATION_RATE,
                                               mutation_step=RELIABILITY_MUTATION_STEP),
                  runtime=dict(python=platform.python_version(), numpy=np.__version__))
    (args.output / 'config.json').write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')
    complete = sum(row['status'] == 'ok' for row in rows)
    print(f'有效配对 {complete}/{len(rows)}，结果保存在 {args.output.resolve()}')


if __name__ == '__main__':
    main()
