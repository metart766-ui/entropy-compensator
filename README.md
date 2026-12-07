# 递弱代偿实验室 · Entropy Compensator

用元胞自动机检验王东岳《物演通论》中的递弱代偿假设。沿同一个种群的演化轨迹，比较保留和关闭额外资源获取功能后的存续率，观察系统的自存能力和代偿收益如何变化。

[先导实验报告](wandongyu-viz/src/data/paired-pilot/report.md) · [逐种子结果 CSV](wandongyu-viz/src/data/paired-pilot/pairs.csv) · [实验配置](wandongyu-viz/src/data/paired-pilot/config.json)

## 先导实验

实验用 8 个独立随机种子，在两种模型的早期、中期和晚期分别进行配对，得到 48 组有效结果。每组共享起始条件和随机抽样，在暂停繁殖的条件下比较原队列 24 步后的存续率。

在基础可靠性独立演化的模型中，晚期保留代偿的存续率为 **27.34%**，比关闭代偿高 **8.59 个百分点**。关闭代偿后的存续率由早期的 **17.19%** 变为晚期的 **18.75%**。在这组模型、参数和观测窗口下，实验测到了代偿收益，自存能力下降的预测未获支持。

![两个模型在三个阶段保留或关闭代偿后的平均存续率](wandongyu-viz/src/data/paired-pilot/pilot-figure.png)

这里用关闭代偿后的短期存续率作为自存能力的代理指标。检验原著的存在阈公式 $E_d + C_d = T_s$，还需要建立可独立测量且尺度可比的存在度和代偿度指标。 [《物演通论》第十九章](https://www.wuyantonglun.org/2022/655.html) · [第三十四章](https://www.wuyantonglun.org/2023/1742.html)

## 本地启动

### 浏览配对结果

配对实验看板内置先导数据，支持切换模型、查看各阶段逐种子结果，以及下载报告、图表、数据和运行配置。前端启动后即可浏览。

```bash
git clone https://github.com/metart766-ui/entropy-compensator.git
cd entropy-compensator/wandongyu-viz
npm ci
npm run dev
```

打开 `http://localhost:5173`。

### 复现实验或运行仿真

在仓库根目录创建 Python 环境。安装和复现已在 Python 3.14、Node.js 24 上验证。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python paired_compensation_experiment.py --output experiment_runs/paired_pilot
```

输出目录包含 `pairs.csv` 和 `config.json`。每次复现请指定新的输出目录。运行 `python paired_compensation_experiment.py --help` 可查看种子、演化阶段、观测步数和资源供给等参数。

如需在看板的「仿真总览」中运行新仿真，在另一个终端从仓库根目录启动后端。

```bash
source .venv/bin/activate
python -m uvicorn server:app --host 127.0.0.1 --port 8000
```

部分独立分析和性能脚本还依赖 `scipy`、`psutil` 或 `tqdm`。

## 项目结构

| 路径 | 内容 |
| --- | --- |
| [`siyan_experiment.py`](siyan_experiment.py) | 元胞自动机、资源场、繁殖与死亡规则 |
| [`paired_compensation_experiment.py`](paired_compensation_experiment.py) | 保留和关闭资源获取代偿的配对实验 |
| [`mars_mode_stress_test.py`](mars_mode_stress_test.py) | 随时间增大环境扰动的压力测试 |
| [`singularity_evolution.py`](singularity_evolution.py) | 结构重构干预 |
| [`server.py`](server.py) | FastAPI 仿真接口 |
| [`wandongyu-viz/`](wandongyu-viz/) | React 看板、预计算数据和先导报告 |
| [`tests/`](tests/) | 策略、环境和配对复现测试 |

在仓库根目录运行后端测试。

```bash
python -m unittest discover -s tests -v
```

## 参与讨论

欢迎在 Issues 提交可复现的反例、不同的指标定义或模型改进。请附上运行配置、随机种子和用于比较的结果。

## 许可证

MIT
