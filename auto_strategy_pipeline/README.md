# AutoStrategyPipeline

基于 **遗传编程（Stratevo）+ AI（DeepSeek）+ MT5** 的全自动策略生成与筛选桌面 GUI。

```
GP演化 → LLM翻译 → 编译检查 → MT5回测 → 报告解析 → 蒙特卡洛仿真 → ACCEPT/REJECT
```

---

## 环境要求

| 项目 | 要求 |
|------|------|
| Python | 3.11+（推荐 3.12+） |
| 操作系统 | macOS（开发）/ Windows（完整运行） |
| MT5 | Windows 上安装 MetaTrader 5（含 MetaEditor） |
| LLM API | DeepSeek API Key |
| Stratevo | 系统级安装 `pip install stratevo` |

> ⚠️ **Mac 限制**：macOS 上无法运行 MQL5 编译和 MT5 回测，程序会自动跳过相关步骤，其余模块（GP演化、AI翻译、报告解析、MC仿真、决策）均可正常调试。

---

## 安装

### 1. 安装 Python 依赖

```bash
cd auto_strategy_pipeline
pip install -r requirements.txt
```

### 2. 安装 Stratevo（GP 演化引擎）

```bash
pip install stratevo
```

验证：

```bash
stratevo --help
```

> Stratevo 仓库：https://github.com/NeuZhou/stratevo（AGPL-3.0）

### 3. Windows 上安装 MT5

从经纪商下载 MetaTrader 5，安装后 MetaEditor.exe 通常位于：
```
C:/Program Files/MetaTrader 5/MetaEditor.exe
```

### 4. 获取 DeepSeek API Key

1. 注册 [DeepSeek Platform](https://platform.deepseek.com/)
2. 创建 API Key
3. 填入配置文件

---

## 配置

### config.yaml 说明

编辑 `config.yaml`，以下为完整配置项：

```yaml
# ─── MT5 路径（仅 Windows 需要） ───
mt5:
  metaeditor_path:
    win: "C:/Program Files/MetaTrader 5/MetaEditor.exe"
    mac: null          # macOS 上自动跳过编译

# ─── LLM 配置 ───
llm:
  provider: "deepseek"
  api_key: ""          # ← 填入你的 DeepSeek API Key
  model: "deepseek-chat"
  base_url: "https://api.deepseek.com/v1"
  temperature: 0.3     # 0=确定性, 1=创造性
  max_tokens: 4096

# ─── Stratevo GP 参数 ───
stratevo:
  cmd: "stratevo"
  results_dir: "evolution_results"
  market: "us"         # cn / us / crypto / a-share
  generations: 50      # 演化代数（越大越精细，越慢）
  demo: true           # demo 模式：使用内置样例数据，30 秒跑通验证
  # data_dir: ""       # 真实数据 CSV 目录（demo: false 时必填）

# ─── 蒙特卡洛仿真 ───
mc:
  engine: "custom"     # "custom" (numpy bootstrap) / "quantstats"
  iterations: 1000     # bootstrap 重采样次数
  confidence: 95       # 置信区间 (%)

# ─── ACCEPT/REJECT 决策阈值 ───
decision:
  mc_pf_lower_bound: 1.2      # MC Profit Factor 置信区间下限
  mc_maxdd_upper_bound: 30    # MC 最大回撤上限 (%)
  wf_min_avg_pf: 1.0          # Walk-Forward OOS 平均 PF

# ─── 交易品种 ───
trading:
  symbol: "XAUUSD"
  timeframe: "H1"

# ─── 编译跳过 ───
skip_compilation: false  # macOS 上设为 true 或自动跳过
```

> 🔒 **安全提示**：`config.yaml` 包含 API Key，已加入 `.gitignore`，不会提交到版本控制。分发时使用 `config.example.yaml`（不含真实 Key）。

---

## 使用指南

### 启动程序

```bash
# 从项目根目录
cd /path/to/QA_SQX
python run.py

# 或以模块方式
python -m auto_strategy_pipeline.main
```

启动后，你会看到 **三区布局** 的 GUI 窗口：

```
┌─────────────┬──────────────────────────┬──────────────────┐
│  配置面板    │    状态面板 + 进度条      │    结果面板       │
│  (左侧)     │    (中央)                │    (右侧)         │
│             │                          │                   │
│ LLM 参数    │  State: INIT             │  ACCEPT / REJECT  │
│ Stratevo    │  ████████░░ 70%         │  ┌──────┬──────┐  │
│ MC 参数     │                          │  │ KPIs │ MC   │  │
│ 决策阈值    │  日志输出                │  │      │ Stats│  │
│ 交易品种    │  [10:30:00] State → GP   │  └──────┴──────┘  │
│             │  [10:30:05] GP complete  │                   │
│ [Save]     │  [10:30:10] Translating  │                   │
│ [Load]     │  ...                     │                   │
└─────────────┴──────────────────────────┴──────────────────┘
        工具栏: [Start Pipeline] [Cancel]
        拖拽区: Drop MT5 HTML Report Here
```

### 完整操作流程

#### Step 1：配置参数

在左侧配置面板中修改参数，点击 **Save Config** 保存。

至少需要填入：
- `api_key`：你的 DeepSeek API Key
- `symbol`：交易品种（如 XAUUSD, EURUSD）
- `market`：Stratevo 市场类型（us / cn / crypto）

#### Step 2：启动流水线

点击工具栏的 **Start Pipeline**。

程序会自动执行：

| 阶段 | 状态显示 | 说明 |
|------|---------|------|
| 1 | `GP_RUNNING` | Stratevo 遗传编程演化策略（后台线程，数分钟） |
| 2 | `AI_TRANSLATING` | DeepSeek 将策略翻译为 MQL5 EA 代码 |
| 3 | `COMPILING` | 编译检查 .mq5 文件（Windows 上） |
| 4 | `WAITING_FOR_MT5` | **等待用户手动操作** |

#### Step 3：MT5 回测（手动桥接）

此时程序进入等待状态：

1. 在程序输出目录找到生成的 `.mq5` 文件：
   ```
   auto_strategy_pipeline/outputs/ea_files/EA_XAUUSD_20260701_103000.mq5
   ```

2. 将该文件复制到 MT5 的 `Experts` 目录

3. 在 MT5 中打开 **策略测试器**（Ctrl+R），选择该 EA，设置品种和时间框架，点击 **开始**

4. 回测完成后，在策略测试器中右键 → **报告** → 保存为 HTML

5. 将 HTML 文件 **拖拽** 到程序的拖拽区域

#### Step 4：自动分析

拖入 HTML 后，程序自动完成剩余步骤：

| 阶段 | 说明 |
|------|------|
| `PARSING_REPORT` | 解析 HTML 报告，提取 KPI 和 equity 曲线 |
| `MC_TESTING` | 蒙特卡洛仿真 + Walk-Forward 检验 |
| `DECIDING` | 根据阈值输出 ACCEPT 或 REJECT |
| `FINISH` | 显示完整结果 |

#### Step 5：查看结果

右侧结果面板显示：

- **ACCEPT（绿色）/ REJECT（红色）** 决策 + 置信度百分比
- **KPIs 标签页**：Profit Factor, Sharpe, Max Drawdown, Win Rate 等
- **MC Stats 标签页**：VaR 95%, CVaR 95%, Ruin Probability, PF/Sharpe 置信区间

---

## 状态机流转图

```
                    ┌──────────────────────────────┐
                    │          ERROR                │
                    └──────────────────────────────┘
                      ↑          ↑          ↑
                      │          │          │
INIT → GP_RUNNING → AI_TRANSLATING → COMPILING → WAITING_FOR_MT5
                                                    │ (用户拖入HTML)
                                                    ↓
FINISH ← DECIDING ← MC_TESTING ← PARSING_REPORT ←──┘
  │                     ↑ 回退分支:
  │           COMPILING ──→ AI_TRANSLATING (重试最多2次)
  │           AI_TRANSLATING ──→ 自身 (重试最多3次)
```

- **PAUSED**：任意阶段可暂停/恢复
- **ERROR**：不可恢复错误时进入，提供"重置"按钮

---

## 目录结构

```
auto_strategy_pipeline/
├── main.py                  # 入口
├── state_machine.py         # QStateMachine 编排器
├── config.yaml              # 用户配置（不提交）
├── config.example.yaml      # 配置模板
├── requirements.txt         # 依赖清单
├── modules/
│   ├── schemas.py           # 数据类型定义
│   ├── gp_module.py         # Stratevo 调用
│   ├── ai_translator.py     # DeepSeek 翻译
│   ├── compiler_checker.py  # MQL5 编译检查
│   ├── report_parser.py     # MT5 HTML 解析
│   ├── mc_tester.py         # 蒙特卡洛仿真
│   └── decision_engine.py   # ACCEPT/REJECT 决策
├── ui/
│   ├── config_panel.py      # 配置面板
│   ├── status_panel.py      # 状态面板
│   ├── drag_drop_area.py    # 拖拽区
│   ├── result_panel.py      # 结果面板
│   └── main_window.py       # 主窗口
├── templates/
│   ├── mq5_template.mq5     # MQL5 模板
│   └── prompt_template.txt  # LLM prompt 模板
├── outputs/                 # 运行时生成
│   ├── strategies/          # GP 输出 JSON
│   ├── ea_files/            # 生成的 .mq5
│   └── reports/             # HTML 报告副本
└── logs/                    # 日志文件
```

---

## Monte Carlo 引擎对比

| 特性 | `custom` (numpy bootstrap) | `quantstats` |
|------|---------------------------|--------------|
| 依赖 | 仅 numpy | quantstats + 其依赖链 |
| 速度 | 快 | 快（回退到 custom） |
| 指标 | VaR, CVaR, PF CI, Sharpe CI, Ruin Prob | 同上 + quantstats 指标 |
| 跨平台 | ✅ 无额外依赖 | ⚠️ Windows 上可能需 ta-lib |

在 UI 配置面板中切换 `mc.engine` 即可。

---

## 常见问题

### Q: 如何从 Demo 模式切换到真实数据？

A: 编辑 `config.yaml`：

```yaml
stratevo:
  demo: false                    # 关闭 demo 模式
  data_dir: "/path/to/csv"       # 指定 CSV 数据目录
  market: "us"                   # 对应市场类型
```

Stratevo 支持 `crypto`、`us`、`cn`（A 股）市场。数据目录需包含对应市场的 CSV 文件。首次运行可加 `download: true` 自动下载。

> 💡 **调试建议**：先用 `demo: true` 验证流水线全链路跑通（~30秒），再切换到真实数据。

### Q: macOS 上能完整运行吗？

A: 编译和 MT5 回测步骤会自动跳过（返回 `Compilation skipped`）。其余所有模块（GP、AI、解析、MC、决策）均可正常运行。开发/调试时建议使用 `outputs/reports/` 中预置的 HTML 样例。

### Q: 如何在没有 Stratevo 的情况下测试？

A: `gp_module.py` 会尝试调用 `stratevo evolve`，如果未安装会抛出异常。你可以手动放置一个 `evolution_results/latest.json` 文件来测试后续流程。

### Q: DeepSeek API 调用失败怎么办？

A: 程序内置 3 次自动重试（间隔 2 秒）。检查：
- `api_key` 是否正确
- 网络是否可达 `https://api.deepseek.com`
- API 余额是否充足

### Q: 生成的 .mq5 文件在哪里？

A: `outputs/ea_files/EA_<symbol>_<timestamp>.mq5`

### Q: 如何重置流水线？

A: 点击工具栏 **Cancel**，再点 **Start Pipeline** 重新开始。

### Q: Python 版本必须 3.12+ 吗？

A: 当前代码兼容 Python 3.11+。推荐升级到 3.12+ 以获取更好的性能。

---

## 开发与调试

### 运行测试

```bash
# 测试报告解析器（需要 ex_MT5_reports/ 目录）
python -c "
from auto_strategy_pipeline.modules.report_parser import parse_mt5_report
kpi, equity = parse_mt5_report('../ex_MT5_reports/ReportTester-10011356247.html')
print(f'PF={kpi.profit_factor}, Trades={kpi.total_trades}, Points={len(equity)}')
"

# 测试 MC 仿真
python -c "
from auto_strategy_pipeline.modules.report_parser import parse_mt5_report
from auto_strategy_pipeline.modules.mc_tester import run_mc_test
kpi, equity = parse_mt5_report('../ex_MT5_reports/ReportTester-10011356247.html')
mc = run_mc_test(equity, {'mc': {'iterations': 100, 'confidence': 90}})
print(f'VaR 95%: {mc.var_95:.4f}, Ruin: {mc.ruin_probability:.2%}')
"
```

### 日志

所有阶段日志输出到 `logs/` 目录和 GUI 日志窗口。

### 打包为 Windows exe

```bash
# 在 Windows 机器上
pip install pyinstaller
pyinstaller -w -F main.py --name AutoStrategyPipeline
```

---

## 外部工具链

| 工具 | 用途 | 地址 |
|------|------|------|
| Stratevo | GP 演化引擎 | https://github.com/NeuZhou/stratevo |
| MT5 | 回测平台 | 经纪商下载 |
| DeepSeek | LLM API | https://platform.deepseek.com |
| mt5-portfolio-manager | HTML 报表诊断（可选） | https://github.com/Sebastianlr11/mt5-portfolio-manager |
| Trading Analyzer | 实盘 CSV 诊断（可选） | https://github.com/lakjdfalken/trading-analyzer |
