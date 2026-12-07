import { useState } from 'react';
import { DownloadOutlined, FileTextOutlined } from '@ant-design/icons';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import config from '../data/paired-pilot/config.json';
import csv from '../data/paired-pilot/pairs.csv?raw';
import csvUrl from '../data/paired-pilot/pairs.csv?url';
import configUrl from '../data/paired-pilot/config.json?url';
import reportUrl from '../data/paired-pilot/report.md?url';
import figureUrl from '../data/paired-pilot/pilot-figure.png?url';

const stages = { early: '早期', middle: '中期', late: '晚期' };
const models = { independent: '独立可靠性基线', coupled: '原耦合模型' };
const statuses = { extinct: '种群灭绝', insufficient_population: '队列人数不足' };
const [header, ...lines] = csv.trim().split(/\r?\n/);
const fields = header.split(',');
const rows = lines.map(line => Object.fromEntries(line.split(',').map((value, index) => [fields[index], value])));
const completeRows = rows.filter(row => row.status === 'ok');

function mean(items, key) {
  return items.length ? items.reduce((sum, row) => sum + Number(row[key]), 0) / items.length : null;
}

function percent(value) {
  return value === null || value === '' ? '—' : `${(Number(value) * 100).toFixed(1)}%`;
}

function difference(value) {
  if (value === null || value === '') return '—';
  const rounded = Math.round(Number(value) * 1000) / 10;
  return `${rounded > 0 ? '+' : ''}${rounded.toFixed(1)}`;
}

function PairedPilot() {
  const [model, setModel] = useState('independent');
  const [stage, setStage] = useState('late');
  const chartData = Object.entries(stages).map(([key, name], index) => {
    const group = completeRows.filter(row => row.model === model && row.stage === key);
    return { name, step: config.stages[index], off: mean(group, 'p_off'), on: mean(group, 'p_on') };
  });
  const selectedRows = rows.filter(row => row.model === model && row.stage === stage);
  const early = chartData[0];
  const late = chartData[2];
  const hasEndpoints = early.off !== null && late.off !== null && late.on !== null;
  const lateEffect = hasEndpoints ? late.on - late.off : null;

  return (
    <div className="pilot-page">
      <section className="pilot-hero" aria-labelledby="pilot-title">
        <div className="pilot-hero-copy">
          <p className="pilot-kicker">先导实验</p>
          <h1 id="pilot-title">递弱代偿配对实验</h1>
          <p>比较同一演化种群的三个阶段，测量关闭资源获取代偿后，原队列的存续能力。</p>
        </div>
        <a className="pilot-download" href={reportUrl} download="递弱代偿先导实验报告.md">
          <FileTextOutlined aria-hidden="true" /> 下载报告
        </a>
      </section>

      <dl className="pilot-metrics" aria-label="实验规模">
        <div><dt>独立种子</dt><dd>{config.seeds.length}<span>个</span></dd></div>
        <div><dt>有效配对</dt><dd>{completeRows.length}<span> / {rows.length} 组</span></dd></div>
        <div><dt>每组观测</dt><dd>{config.assay.steps}<span>步</span></dd></div>
      </dl>

      <div className="pilot-results-grid">
        <section className="pilot-card pilot-chart-card" aria-labelledby="pilot-chart-title">
          <div className="pilot-section-heading">
            <div>
              <h2 id="pilot-chart-title">各阶段存续率</h2>
              <p>按种子平均，纵轴在两种模型间保持一致。</p>
            </div>
            <div className="pilot-toggle" role="group" aria-label="选择模型">
              {Object.entries(models).map(([key, label]) => (
                <button type="button" key={key} aria-pressed={model === key} onClick={() => setModel(key)}>{label}</button>
              ))}
            </div>
          </div>
          <div className="pilot-legend" aria-label="图例">
            <span><i className="pilot-swatch pilot-swatch-off" />关闭代偿</span>
            <span><i className="pilot-swatch pilot-swatch-on" />保留代偿</span>
          </div>
          <div className="pilot-chart" role="group" aria-label={`${models[model]}各阶段存续率柱状图`}>
            <ResponsiveContainer width="100%" height="100%" minWidth={0}>
              <BarChart data={chartData} margin={{ top: 6, right: 12, bottom: 4, left: 0 }} barGap={6} barCategoryGap="24%">
                <CartesianGrid vertical={false} stroke="#dfe8e3" strokeDasharray="4 4" />
                <XAxis dataKey="name" tickLine={false} axisLine={false} tickMargin={12} tick={{ fill: '#415a51', fontSize: 12 }} />
                <YAxis width={43} tickLine={false} axisLine={false} domain={[0, 0.4]} ticks={[0, 0.1, 0.2, 0.3, 0.4]}
                  tick={{ fill: '#415a51', fontSize: 11 }} tickFormatter={value => `${Math.round(value * 100)}%`} />
                <Tooltip cursor={{ fill: '#edf4ef' }} formatter={(value, name) => [percent(value), name]}
                  labelFormatter={label => `${label} · 演化第 ${chartData.find(point => point.name === label)?.step ?? 0} 步`} />
                <Bar dataKey="off" name="关闭代偿" fill="#a4b9af" maxBarSize={44} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                <Bar dataKey="on" name="保留代偿" fill="#18634f" maxBarSize={44} radius={[3, 3, 0, 0]} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <aside className="pilot-card pilot-reading" aria-labelledby="pilot-reading-title" aria-live="polite">
          <p className="pilot-kicker">{models[model]}</p>
          <h2 id="pilot-reading-title">晚期代偿收益</h2>
          <p className="pilot-effect">{difference(lateEffect)}<span>个百分点</span></p>
          <dl>
            <div><dt>关闭代偿</dt><dd>{percent(late.off)}</dd></div>
            <div><dt>保留代偿</dt><dd>{percent(late.on)}</dd></div>
          </dl>
          {hasEndpoints ? (
            <p className="pilot-reading-note">
              关闭代偿后的存续率，早期为 <strong>{percent(early.off)}</strong>，晚期为 <strong>{percent(late.off)}</strong>。
              {late.off >= early.off ? ' 本轮未观察到存续率下降。' : ' 本轮观察到存续率下降。'}
            </p>
          ) : <p className="pilot-reading-note">早期或晚期缺少有效配对。</p>}
        </aside>
      </div>

      <section className="pilot-card pilot-data" aria-labelledby="pilot-data-title">
        <div className="pilot-section-heading">
          <div>
            <h2 id="pilot-data-title">逐种子结果</h2>
            <p>{models[model]} · 每个有效队列 {config.assay.cohort_size} 个个体</p>
          </div>
          <div className="pilot-data-actions">
            <label className="pilot-select">演化阶段
              <select value={stage} onChange={event => setStage(event.target.value)}>
                {Object.entries(stages).map(([key, name], index) => (
                  <option value={key} key={key}>{name} · 第 {config.stages[index]} 步</option>
                ))}
              </select>
            </label>
            <a className="pilot-link" href={csvUrl} download="pairs.csv"><DownloadOutlined aria-hidden="true" /> CSV</a>
          </div>
        </div>
        <div className="pilot-table-wrap" tabIndex={0} role="region" aria-label="逐种子结果表">
          <table className="pilot-table">
            <thead><tr><th scope="col">种子</th><th scope="col">关闭代偿</th><th scope="col">保留代偿</th><th scope="col">差值（百分点）</th></tr></thead>
            <tbody>
              {selectedRows.map(row => (
                <tr key={row.seed}>
                  <th scope="row">{row.seed}</th>
                  {row.status === 'ok' ? (
                    <><td>{percent(row.p_off)}</td><td>{percent(row.p_on)}</td><td>{difference(row.compensation_effect)}</td></>
                  ) : <td colSpan={3}>{statuses[row.status] ?? row.status}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <details className="pilot-method">
        <summary>实验口径与运行配置</summary>
        <p>每个阶段复制同一批个体，两组共享起始能量、位置、环境和死亡抽样。关闭代偿只取消额外资源收益。观测期间暂停繁殖。</p>
        <p>独立可靠性基线同时解除复杂度与基础可靠性、维护成本、环境敏感性的三处耦合。当前结果只描述这组模型与先导参数。</p>
        <div className="pilot-data-actions">
          <a className="pilot-link" href={configUrl} download="config.json"><DownloadOutlined aria-hidden="true" /> 运行配置</a>
          <a className="pilot-link" href={figureUrl} download="pilot-figure.png"><DownloadOutlined aria-hidden="true" /> 图表 PNG</a>
        </div>
      </details>
    </div>
  );
}

export default PairedPilot;
