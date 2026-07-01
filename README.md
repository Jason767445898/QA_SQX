# AutoStrategyPipeline

**StrategyQuant X + QuantAnalyzer 4 的开源平替** — 基于 AI + 蒙特卡洛的全自动策略生成与筛选桌面 GUI。

```
策略生成 → AI翻译为EA → MT5回测 → 报告解析 → 蒙特卡洛 → ACCEPT/REJECT
```

---

## 环境要求

| 项目 | 要求 |
|------|------|
| Python | 3.11+ |
| MT5 | Windows 上安装 MetaTrader 5 |
| LLM API | DeepSeek API Key |

---

## 安装

```bash
pip install -r requirements.txt
```

获取 [DeepSeek API Key](https://platform.deepseek.com/)，填入 `config.yaml`。

---

## 启动

```bash
python run.py
```

---

## 配置

所有配置通过左侧面板修改，**点 Start 自动保存**。

```yaml
llm:
  api_key: ""         # DeepSeek API Key
  model: deepseek-chat
  temperature: 0.3
  max_tokens: 256000

stratevo:
  engine: custom      # "custom"（默认）| "stratevo"（GP演化）
  generations: 5

generator:
  population: 20      # 自定义引擎每次生成的策略数

mc:
  engine: custom      # "custom" | "quantstats"
  iterations: 1000
  confidence: 90

decision:
  mc_pf_lower_bound: 1.2
  mc_maxdd_upper_bound: 30

trading:
  symbol: XAUUSD
  timeframe: H1
```

### 双引擎

| 引擎 | 说明 |
|------|------|
| `custom`（默认）| 随机搜索，基于指标参数+权重组合，支持所有品种 |
| `stratevo` | GP 多代演化，需 `pip install stratevo` |

---

## 使用流程

1. 配置参数 → 点 **Start Pipeline**
2. 自动：生成策略 → AI 翻译 MQL5 → 编译检查
3. **手动**：将生成的 `.mq5` 复制到 MT5 回测
4. 将 MT5 的 HTML 报告**拖入**窗口
5. 自动：解析报告 → 蒙特卡洛仿真 → **ACCEPT / REJECT**

结果面板三标签：**KPIs** | **MC Stats** | **Charts**（权益曲线 + 收益分布直方图）

---

## 项目结构

```
├── run.py                   # 入口
├── state_machine.py         # 流水线编排
├── config.yaml / config.example.yaml
├── modules/
│   ├── schemas.py           # 数据类型
│   ├── strategy_generator.py # 自建策略生成器
│   ├── gp_module.py         # Stratevo 调用
│   ├── ai_translator.py     # DeepSeek → EA
│   ├── compiler_checker.py  # MQL5 编译
│   ├── report_parser.py     # MT5 HTML 解析
│   ├── mc_tester.py         # 蒙特卡洛仿真
│   └── decision_engine.py   # ACCEPT/REJECT
├── ui/
│   ├── config_panel.py      # 配置面板
│   ├── status_panel.py      # 状态 + 进度 + 日志
│   ├── drag_drop_area.py    # HTML 拖拽
│   ├── result_panel.py      # 结果 + 图表
│   └── main_window.py       # 主窗口
├── templates/
│   ├── mq5_template.mq5     # MQL5 模板 (6指标)
│   └── prompt_template.txt  # LLM prompt
├── outputs/                 # 运行时生成
│   ├── strategies/
│   ├── ea_files/
│   └── reports/
└── data/                    # 历史 CSV 数据
```

---

## 常见问题

### Q: 自定义生成器 vs Stratevo？
默认 `custom` 直接基于指标参数随机搜索，支持任何品种。如需 GP 多代演化，切换 `engine: stratevo`。

### Q: 如何用真实数据？
```yaml
stratevo:
  demo: false
  data_dir: "data/"
```
CSV 格式：逗号分隔，列名 `Date,Open,High,Low,Close,Volume`。

### Q: macOS 能完整运行吗？
MQL5 编译和 MT5 回测自动跳过。其余模块全平台兼容。

### Q: EA 指标不全？
模板预初始化 6 个指标（RSI/MA/MACD/Bands/Stoch/OBV），LLM 按 GP 权重选择性使用。

---

## 开发测试

```bash
# 测试报告解析
python -c "
from modules.report_parser import parse_mt5_report
kpi, eq = parse_mt5_report('ex_MT5_reports/ReportTester-10011356247.html')
print(f'PF={kpi.profit_factor}, Trades={kpi.total_trades}')
"

# 测试 MC + 决策
python -c "
from modules.report_parser import parse_mt5_report
from modules.mc_tester import run_mc_test
from modules.decision_engine import evaluate
from modules.schemas import StrategyResult, StrategyDNA
kpi, eq = parse_mt5_report('ex_MT5_reports/ReportTester-10011356247.html')
mc = run_mc_test(eq, {'mc': {'iterations': 100}})
r = evaluate(mc, kpi, StrategyResult(dna=StrategyDNA()), {})
print(f'PF CI: [{mc.profit_factor_ci_low:.2f}, {mc.profit_factor_ci_high:.2f}] → {r.reason}')
"
```

---

## Windows 打包

```bash
pip install pyinstaller
pyinstaller -w -F run.py --name AutoStrategyPipeline
```
