"""用工时调查校准生成式 AI 使用趋势，并模拟短时停用下的条件产出变化。"""

from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass, replace
from datetime import date
from itertools import cycle
from pathlib import Path
from statistics import fmean, median


DEFAULT_DATA = Path(__file__).resolve().parent / 'data' / 'ai_compensation'


@dataclass(frozen=True)
class Observation:
    quarter: int
    assisted_share: float
    saved_share: float


@dataclass(frozen=True)
class CoverageFit:
    anchor_quarter: int
    anchor_share: float
    ceiling: float
    trend_per_year: float
    growth_multiplier: float

    def share_at(self, quarter: float) -> float:
        offset = (quarter - self.anchor_quarter) / 4
        odds = self.anchor_share / (self.ceiling - self.anchor_share)
        log_odds = math.log(odds) + self.trend_per_year * self.growth_multiplier * offset
        if log_odds >= 0:
            return self.ceiling / (1 + math.exp(-log_odds))
        exp_odds = math.exp(log_odds)
        return self.ceiling * exp_odds / (1 + exp_odds)


@dataclass(frozen=True)
class Retention:
    recovery_per_year: float
    decay_per_year: float
    coaching_gain: float

    def __post_init__(self):
        values = (self.recovery_per_year, self.decay_per_year, self.coaching_gain)
        if not all(math.isfinite(value) for value in values):
            raise ValueError('技能情景参数必须为有限值')
        if self.recovery_per_year <= 0 or self.decay_per_year < 0 or self.coaching_gain < 0:
            raise ValueError('技能恢复须为正，委托折损和辅导增益须为非负')

    def step(self, previous: float, assisted: float, delegated: float, years: float) -> float:
        practice_target = 1 + self.coaching_gain * assisted * (1 - delegated)
        adjustment = self.recovery_per_year + self.decay_per_year * assisted * delegated
        equilibrium = self.recovery_per_year * practice_target / adjustment
        return equilibrium + (previous - equilibrium) * math.exp(-adjustment * years)


def quarter_label(quarter: int) -> str:
    year, index = divmod(quarter, 4)
    return f'{year}Q{index + 1}'


def read_observations(path: Path) -> list[Observation]:
    with path.open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    observations = []
    for row in rows:
        start = date.fromisoformat(row['observation_date'])
        if start.day != 1 or (start.month - 1) % 3:
            raise ValueError('观测日期须为所在季度的第一天')
        assisted = float(row['assisted_work_hours_pct']) / 100
        saved = float(row['self_reported_time_saved_pct']) / 100
        if not 0 < assisted < 1 or not 0 <= saved <= 1:
            raise ValueError('辅助工时百分比须介于 0 与 100，省时百分比须在 0 到 100 之间')
        observations.append(Observation(start.year * 4 + (start.month - 1) // 3, assisted, saved))
    if len(observations) < 5:
        raise ValueError('拟合和回测至少需要五个有效季度')
    if any(a.quarter >= b.quarter for a, b in zip(observations, observations[1:])):
        raise ValueError('观测季度须按时间升序排列且不可重复')
    return observations


def fit_coverage(observations: list[Observation], ceiling: float,
                 growth_multiplier: float = 1) -> CoverageFit:
    if len(observations) < 2:
        raise ValueError('拟合增长斜率至少需要两个观测季度')
    if not max(row.assisted_share for row in observations) < ceiling <= 1:
        raise ValueError('扩散上限须高于样本中的最高辅助工时比例，且不高于 100%')
    if not math.isfinite(growth_multiplier) or growth_multiplier < 0:
        raise ValueError('扩散速度倍数须为非负有限值')

    anchor = observations[-1]
    years = [(row.quarter - anchor.quarter) / 4 for row in observations]
    logits = [math.log(row.assisted_share / (ceiling - row.assisted_share)) for row in observations]
    mean_time = fmean(years)
    mean_logit = fmean(logits)
    slope = sum((t - mean_time) * (z - mean_logit) for t, z in zip(years, logits))
    slope /= sum((t - mean_time) ** 2 for t in years)
    return CoverageFit(anchor.quarter, anchor.assisted_share, ceiling, slope, growth_multiplier)


def backtest(observations: list[Observation], coverage_config: dict) -> dict:
    cases = []
    for i in range(4, len(observations)):
        training = observations[:i]
        actual = observations[i]
        predicted = fit_coverage(training, **coverage_config).share_at(actual.quarter)
        cases.append(dict(quarter=quarter_label(actual.quarter), actual_share=actual.assisted_share,
                          predicted_share=predicted, last_observation_share=training[-1].assisted_share))
    return dict(
        cases=cases,
        model_mae_share=fmean(abs(row['actual_share'] - row['predicted_share']) for row in cases),
        last_observation_mae_share=fmean(abs(row['actual_share'] - row['last_observation_share']) for row in cases),
    )


def outputs(assisted: float, delegated: float, autonomy: float, gain: float) -> tuple[float, float]:
    unaffected = 1 - assisted
    collaborative = (1 - delegated) * autonomy
    with_ai = unaffected + assisted * (collaborative + delegated + gain)
    without_ai = unaffected + assisted * autonomy
    return with_ai, without_ai


def forecast_path(fit: CoverageFit, delegated: float, retention: Retention,
                  gain: float, last_quarter: int) -> list[dict]:
    if not 0 <= delegated <= 1:
        raise ValueError('委托比例须在 0 到 1 之间')
    autonomy = 1.0
    rows = []
    for quarter in range(fit.anchor_quarter, last_quarter + 1):
        if quarter > fit.anchor_quarter:
            autonomy = retention.step(autonomy, fit.share_at(quarter - 0.5), delegated, 0.25)
        assisted = fit.share_at(quarter)
        on, off = outputs(assisted, delegated, autonomy, gain)
        rows.append(dict(quarter=quarter_label(quarter), quarter_index=quarter,
                         assisted_work_share=assisted, delegated_work_share=assisted * delegated,
                         offline_skill_index=autonomy, output_with_ai=on, output_without_ai=off,
                         withdrawal_loss_share=(on - off) / on))
    return rows


def save_figure(observations: list[Observation], rows: list[dict], scenarios: dict,
                reference_uptake: str, path: Path):
    import matplotlib

    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    colors = ('#286759', '#285486', '#ad5638')
    adoption_colors = ('#66716c', *colors)
    background = '#f6f8f5'
    figure, axes = plt.subplots(1, 3, figsize=(14.2, 4.6), layout='constrained')
    figure.patch.set_facecolor(background)
    for axis in axes:
        axis.set_facecolor(background)
        axis.spines[['top', 'right', 'left']].set_visible(False)
        axis.spines['bottom'].set_color('#a6b3ae')
        axis.grid(axis='y', color='#dbe3dd')
        axis.tick_params(length=0, colors='#334c42', labelsize=9)

    axes[0].scatter([point.quarter / 4 for point in observations],
                    [point.assisted_share for point in observations], color='#192d25', s=15,
                    label='Historical observations', zorder=4)
    axes[0].axvline(observations[-1].quarter / 4, color='#86968d', linestyle=':', linewidth=1)
    first_workflow = next(iter(scenarios['workflows']))
    for color, (key, config) in zip(cycle(adoption_colors), scenarios['adoption'].items()):
        group = [row for row in rows if row['adoption'] == key and row['workflow'] == first_workflow]
        axes[0].plot([row['quarter_index'] / 4 for row in group], [row['assisted_work_share'] for row in group],
                     color=color, linewidth=2, label=config['label'],
                     linestyle='--' if config['growth_multiplier'] == 0 else '-')

    for color, (key, config) in zip(cycle(colors), scenarios['workflows'].items()):
        group = [row for row in rows if row['adoption'] == reference_uptake and row['workflow'] == key]
        years = [row['quarter_index'] / 4 for row in group]
        axes[1].plot(years, [100 * row['offline_skill_index'] for row in group],
                     color=color, linewidth=2, label=config['label'])
        axes[2].plot(years, [row['withdrawal_loss_share'] for row in group], color=color, linewidth=2)

    axes[1].axhline(100, color='#86968d', linestyle=':', linewidth=1)
    for axis in (axes[0], axes[2]):
        axis.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.set_ylim(bottom=min(0, axis.get_ylim()[0]))
    axes[0].set_title('Active AI-assisted work hours', fontsize=12, loc='left', fontweight='bold')
    axes[1].set_title('Unaided task performance', fontsize=12, loc='left', fontweight='bold')
    axes[2].set_title('Output lost when AI is switched off', fontsize=12, loc='left', fontweight='bold')
    axes[0].set_ylabel('Share of total work hours', fontsize=9)
    axes[1].set_ylabel(f'Index, {quarter_label(observations[-1].quarter)} = 100', fontsize=9)
    axes[2].set_ylabel('Share of modeled output', fontsize=9)
    anchor = observations[-1].quarter
    end = rows[-1]['quarter_index']
    future_ticks = sorted({anchor, end} | {year * 4 + 3 for year in (2030, 2035) if anchor < year * 4 + 3 < end})
    for index, axis in enumerate(axes):
        ticks = [observations[0].quarter, *future_ticks] if index == 0 else future_ticks
        axis.set_xticks([quarter / 4 for quarter in ticks], [quarter_label(quarter) for quarter in ticks])
    axes[0].legend(loc='upper left', frameon=False, fontsize=8)
    axes[1].legend(loc='lower left', frameon=False, fontsize=8)
    figure.suptitle(f'AI compensation scenarios · {scenarios["population"]}',
                    fontsize=16, fontweight='bold', color='#172e25')
    reference_label = scenarios['adoption'][reference_uptake]['label']
    figure.supxlabel(f'The two right panels hold AI uptake at the {reference_label.lower()} scenario.',
                     fontsize=9, color='#3a564b')
    figure.savefig(path, dpi=180, facecolor=background)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--observations', type=Path, default=DEFAULT_DATA / 'observed.csv')
    parser.add_argument('--scenarios', type=Path, default=DEFAULT_DATA / 'scenarios.json')
    parser.add_argument('--through', type=int, default=2035, help='预测到指定年份的第四季度')
    parser.add_argument('--output', type=Path, required=True, help='保存预测、回测及曲线的新目录')
    args = parser.parse_args()

    try:
        observations = read_observations(args.observations)
        scenarios = json.loads(args.scenarios.read_text(encoding='utf-8'))
        retention = Retention(**scenarios['retention'])
        last_quarter = args.through * 4 + 3
        if last_quarter < observations[-1].quarter or args.through > 9999:
            raise ValueError('预测须覆盖最新观测季度，年份不得超过 9999')
        if args.output.exists():
            raise ValueError(f'输出目录须为新目录，当前已存在 {args.output}')
        if not scenarios['adoption'] or not scenarios['workflows']:
            raise ValueError('至少需要一个扩散情景和一个使用情景')
        growth_inputs = {key: dict(ceiling=value['ceiling'], growth_multiplier=value['growth_multiplier'])
                         for key, value in scenarios['adoption'].items()}
        fits = {key: fit_coverage(observations, **value) for key, value in growth_inputs.items()}
        reference_uptake = 'trend' if 'trend' in fits else next(iter(fits))
        reference_usage = 'mixed' if 'mixed' in scenarios['workflows'] else next(iter(scenarios['workflows']))
        validation = backtest(observations, growth_inputs[reference_uptake])
        gain = median(row.saved_share / row.assisted_share for row in observations)
        rows = []
        for uptake, fit in fits.items():
            for usage, config in scenarios['workflows'].items():
                for row in forecast_path(fit, config['delegation_share'], retention, gain, last_quarter):
                    rows.append(dict(adoption=uptake, workflow=usage, **row))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))

    args.output.mkdir(parents=True)
    with (args.output / 'forecast.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    reference_delegation = scenarios['workflows'][reference_usage]['delegation_share']
    sensitivity = []
    for multiplier in (0, 0.5, 1, 2):
        alternative = replace(retention, decay_per_year=retention.decay_per_year * multiplier)
        final = forecast_path(fits[reference_uptake], reference_delegation, alternative, gain, last_quarter)[-1]
        sensitivity.append(dict(decay_multiplier=multiplier, **final))
    calibration = dict(population=scenarios['population'], anchor=quarter_label(observations[-1].quarter),
                       quarterly_observations=len(observations), latest_observation=asdict(observations[-1]),
                       self_reported_gain_per_assisted_hour=gain, rolling_backtest=validation,
                       fits={key: asdict(value) for key, value in fits.items()}, scenarios=scenarios,
                       reference_adoption=reference_uptake, reference_workflow=reference_usage,
                       decay_sensitivity=sensitivity)
    (args.output / 'calibration.json').write_text(json.dumps(calibration, indent=2) + '\n', encoding='utf-8')
    save_figure(observations, rows, scenarios, reference_uptake, args.output / 'forecast.png')
    print(f'预测、历史回测与图表已保存到 {args.output.resolve()}')


if __name__ == '__main__':
    main()
