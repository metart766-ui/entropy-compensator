import { useMemo, useState } from 'react';
import { ArrowUpRight } from 'lucide-react';
import {
  CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import observedCsv from '../../../data/ai_compensation/observed.csv?raw';
import scenarios from '../../../data/ai_compensation/scenarios.json';
import { calibrateAiForecast, forecastAiWork, quarterLabel } from '../aiForecast';
import './AiCompensationForecast.css';

const model = calibrateAiForecast(observedCsv, scenarios);
const anchor = model.observations.at(-1);
const checkpoint = 2030 * 4 + 3;
const lastQuarter = 2035 * 4 + 3;
const reportUrl = 'https://github.com/metart766-ui/entropy-compensator/blob/main/docs/ai-compensation-forecast.md';

const adoptionLabels = {
  flat: '使用比例持平',
  slow: '慢速扩散',
  trend: '趋势延续',
  fast: '加速扩散',
};
const metricDetails = {
  assisted: {
    title: 'AI 辅助工时', unit: '占总工时比例',
  },
  delegated: {
    title: 'AI 委托工时折算', unit: '占总工时比例',
  },
  skill: {
    title: '离线任务能力', unit: '能力指数 · ' + quarterLabel(anchor.quarter) + ' 为 100', ticks: [40, 60, 80, 100, 120],
  },
  loss: {
    title: '停用 AI 的产出损失', unit: '占使用 AI 时产出的比例',
  },
};
const percent = new Intl.NumberFormat('zh-CN', {
  style: 'percent', minimumFractionDigits: 1, maximumFractionDigits: 1,
});
const observedPercent = new Intl.NumberFormat('zh-CN', {
  style: 'percent', minimumFractionDigits: 2, maximumFractionDigits: 2,
});
const wholePercent = new Intl.NumberFormat('zh-CN', { style: 'percent' });
const index = new Intl.NumberFormat('zh-CN', { minimumFractionDigits: 1, maximumFractionDigits: 1 });

function formatMetric(metric, value) {
  return metric === 'skill' ? index.format(value) : percent.format(value);
}

function ForecastChart({ adoption, metric, setMetric, selected, baseline }) {
  const details = metricDetails[metric];
  const showHistory = metric === 'assisted';
  const chartRows = selected.map((row, i) => ({
    quarter: row.quarter,
    selected: row[metric],
    baseline: baseline?.[i][metric],
    observed: showHistory && i === 0 ? anchor.assisted : undefined,
  }));
  if (showHistory) {
    chartRows.unshift(...model.observations.slice(0, -1).map(({ quarter, assisted }) => ({
      quarter, observed: assisted,
    })));
  }
  const firstQuarter = chartRows[0].quarter;
  const maxY = Math.max(0.04, ...chartRows.flatMap(({ selected, baseline, observed }) => [
    selected ?? 0, baseline ?? 0, observed ?? 0,
  ]));
  const percentageStep = Math.ceil(maxY * 100 / 4) / 100;
  const ticks = details.ticks ?? [0, 1, 2, 3, 4].map((offset) => offset * percentageStep);

  return (
    <section className="forecast-panel forecast-plot" aria-labelledby="forecast-chart-title">
      <header className="forecast-panel-heading">
        <div>
          <h2 id="forecast-chart-title">{details.title}</h2>
          <p>{details.unit}</p>
        </div>
        <div className="forecast-field forecast-plot-metric">
          <label htmlFor="forecast-metric">曲线指标</label>
          <select id="forecast-metric" value={metric} onChange={(event) => setMetric(event.target.value)}>
            {Object.entries(metricDetails).map(([key, { title }]) => (
              <option key={key} value={key}>{title}</option>
            ))}
          </select>
        </div>
      </header>
      <div className="forecast-legend" aria-label="图例">
        <span><i className="forecast-swatch forecast-swatch-current" aria-hidden="true" />{adoptionLabels[adoption]}</span>
        {baseline && <span><i className="forecast-swatch forecast-swatch-baseline" aria-hidden="true" />使用比例持平</span>}
        {showHistory && <span><i className="forecast-swatch forecast-swatch-observed" aria-hidden="true" />调查观测</span>}
      </div>
      <div className="forecast-chart">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartRows} margin={{ top: 8, right: 18, bottom: 2, left: 1 }}>
            <CartesianGrid stroke="#e6ece7" vertical={false} />
            <XAxis
              dataKey="quarter"
              type="number"
              domain={[firstQuarter, lastQuarter]}
              ticks={[firstQuarter, checkpoint, lastQuarter]}
              tickFormatter={(quarter) => String(Math.floor(quarter / 4))}
              tick={{ fill: '#4b6257', fontSize: 12 }}
              tickLine={false}
              axisLine={{ stroke: '#d1dfd4' }}
            />
            <YAxis
              domain={[ticks[0], ticks.at(-1)]}
              ticks={ticks}
              tickFormatter={(value) => metric === 'skill' ? String(value) : wholePercent.format(value)}
              tick={{ fill: '#4b6257', fontSize: 12 }}
              width={43}
              axisLine={false}
              tickLine={false}
            />
            {metric === 'skill' && <ReferenceLine y={100} stroke="#a9b7ac" strokeDasharray="3 4" />}
            <Tooltip
              labelFormatter={quarterLabel}
              formatter={(value, name) => [formatMetric(metric, value), name]}
              cursor={{ stroke: '#a9b7ac' }}
            />
            {showHistory && (
              <Line dataKey="observed" name="调查观测" stroke="#8b5f42" strokeWidth={2} dot={{ r: 2.5 }} isAnimationActive={false} />
            )}
            {baseline && (
              <Line dataKey="baseline" name="使用比例持平" stroke="#718278" strokeWidth={2} strokeDasharray="6 5" dot={false} isAnimationActive={false} />
            )}
            <Line dataKey="selected" name={adoptionLabels[adoption]} stroke="#18634f" strokeWidth={2.6} dot={false} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}

export default function AiCompensationForecast() {
  const [adoption, setAdoption] = useState('trend');
  const [delegation, setDelegation] = useState(Math.round(scenarios.workflows.mixed.delegation_share * 100));
  const [decay, setDecay] = useState(1);
  const [metric, setMetric] = useState('loss');

  const { selected, baseline } = useMemo(() => ({
    selected: forecastAiWork(model, adoption, delegation / 100, decay, lastQuarter),
    baseline: adoption === 'flat' ? null : forecastAiWork(model, 'flat', delegation / 100, decay, lastQuarter),
  }), [adoption, delegation, decay]);
  const end = selected.at(-1);
  const earlier = selected[checkpoint - anchor.quarter];

  return (
    <article className="forecast-page" aria-labelledby="forecast-heading">
      <header className="forecast-heading">
        <div>
          <h1 id="forecast-heading">AI 时代的工作代偿预测</h1>
          <p>美国 18–64 岁受雇者 · {model.observations.length} 个季度调查数据 · 情景推演至 2035 年末</p>
        </div>
        <a className="forecast-report" href={reportUrl} target="_blank" rel="noreferrer">
          模型与回测 <ArrowUpRight size={16} aria-hidden="true" />
        </a>
      </header>
      <section className="forecast-outcomes" aria-labelledby="forecast-outcomes-heading">
        <h2 id="forecast-outcomes-heading">2035 年末情景值</h2>
        <dl className="forecast-stats">
          {Object.entries(metricDetails).map(([key, details]) => (
            <div className={key === 'loss' ? 'forecast-stat forecast-stat-emphasis' : 'forecast-stat'} key={key}>
              <dt>{details.title}</dt>
              <dd className="forecast-stat-value" data-forecast-value={key}>{formatMetric(key, end[key])}</dd>
              <dd className="forecast-stat-context">2030 年末 {formatMetric(key, earlier[key])}</dd>
            </div>
          ))}
        </dl>
      </section>
      <div className="forecast-workbench">
        <section className="forecast-panel forecast-controls" aria-labelledby="forecast-controls-title">
          <h2 id="forecast-controls-title">情景设置</h2>
          <div className="forecast-field">
            <label htmlFor="forecast-adoption">AI 扩散情景</label>
            <select id="forecast-adoption" value={adoption} onChange={(event) => setAdoption(event.target.value)}>
              {Object.entries(adoptionLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </div>
          <div className="forecast-field">
            <div className="forecast-range-heading">
              <label htmlFor="forecast-delegation">辅助任务中的 AI 委托比例</label>
              <output htmlFor="forecast-delegation">{delegation}%</output>
            </div>
            <input
              id="forecast-delegation"
              type="range"
              min="0"
              max="100"
              step="1"
              value={delegation}
              onChange={(event) => setDelegation(event.target.valueAsNumber)}
            />
            <div className="forecast-range-endpoints" aria-hidden="true"><span>0% · 保留人工执行</span><span>100% · 全部委托</span></div>
          </div>
          <div className="forecast-field">
            <label htmlFor="forecast-decay">委托后的技能折损假设</label>
            <select id="forecast-decay" value={decay} onChange={(event) => setDecay(Number(event.target.value))}>
              <option value="0">无折损</option>
              <option value="1">基准折损</option>
              <option value="2">两倍折损</option>
            </select>
          </div>
          <p className="forecast-anchor">
            <strong>{observedPercent.format(anchor.assisted)}</strong>
            <span>{quarterLabel(anchor.quarter)} 调查观测的 AI 辅助工时</span>
          </p>
        </section>
        <ForecastChart adoption={adoption} metric={metric} setMetric={setMetric} selected={selected} baseline={baseline} />
      </div>
      <p className="forecast-notes">
        停用损失按人员、工时和任务组合不变估算。技能折损是情景假设。
        <a href={scenarios.sources.assisted_work_hours} target="_blank" rel="noreferrer">辅助工时数据</a>
        <a href={scenarios.sources.self_reported_time_saved} target="_blank" rel="noreferrer">自报省时数据</a>
      </p>
    </article>
  );
}
