# AutoStrategyPipeline — 基于 GP + AI + MT5 的全自动策略生成与筛选 GUI

## 1. 项目概述

构建一个跨平台的桌面 GUI 应用程序，实现以下自动化流水线：

1. 使用 **Stratevo**（遗传编程）自动生成交易策略（因子权重 + 阈值）
2. 通过 **LLM**（Claude/DeepSeek/GPT）将策略翻译为 MQL5 EA 代码（`.mq5`）
3. 编译检查 `.mq5` 语法正确性（调用 MetaEditor 或本地 MQL5 编译器）
4. **手动桥接** MT5 回测（用户将 `.mq5` 拷贝至 MT5，跑完回测后将 HTML 报告拖回 GUI）
5. 解析 MT5 HTML 报告，提取 equity 曲线和 KPI
6. 对 equity 执行 **Monte Carlo 仿真 + Walk-Forward 检验**（使用 backtrade 或自写量化库）
7. 根据预设阈值自动决策：**ACCEPT**（通过）或 **REJECT**（拒绝），并记录历史

整个流程由 **状态机** 驱动，每个阶段有明确的输入/输出、错误处理和重试逻辑。

---

## 2. 技术栈

| 类别 | 选型 |
|------|------|
| 语言 | Python 3.12+ |
| GUI 框架 | PySide6 (Qt for Python) |
| 状态管理 | QStateMachine (Qt 原生状态机) |
| 异步任务 | QThreadPool / asyncio |
| 图表绘制 | pyqtgraph (高性能) 或 matplotlib (美观) |
| 外部调用 | subprocess 调用 Stratevo CLI, requests 调用 LLM API, 调用 MQL5 编译器 |
| 数据解析 | BeautifulSoup / lxml 解析 MT5 HTML; pandas/numpy 处理 equity |
| MC 仿真 | 自写 bootstrap 重采样或集成 backtrade 库 |
| 打包 | PyInstaller (可选) |

---

## 3. 项目目录结构

auto_strategy_pipeline/

├── main.py                  # 入口，启动 GUI 应用

├── config.yaml              # 用户配置（品种、TF、GP参数、LLM API key、MC阈值等）

├── state_machine.py         # 状态机定义（QStateMachine 子类）

├── modules/

│   ├── init.py

│   ├── gp_module.py         # 调用 Stratevo 进行 GP 演化

│   ├── ai_translator.py     # 调用 LLM API 生成 .mq5

│   ├── compiler_checker.py  # 编译检查 .mq5

│   ├── report_parser.py     # 解析 MT5 HTML 报告

│   ├── mc_tester.py         # Monte Carlo + Walk-Forward 检验

│   └── decision_engine.py   # 根据阈值做出 ACCEPT/REJECT 决策

├── ui/

│   ├── init.py

│   ├── main_window.py       # 主窗口布局

│   ├── config_panel.py      # 配置面板

│   ├── status_panel.py      # 实时状态显示（当前阶段、进度条、日志）

│   ├── result_panel.py      # 结果显示（equity曲线、MC分布、KPI表格）

│   └── drag_drop_area.py    # 拖拽区域（接收 MT5 HTML）

├── templates/

│   ├── mq5_template.mq5     # 已验证的 MQ5 模板（CTrade, iRSI/iMACD/iBands, Magic, SL/TP）

│   └── prompt_template.txt  # LLM prompt 模板（含 MQ5 约束）

├── outputs/                 # 运行时生成的文件

│   ├── strategies/          # GP 输出的 JSON

│   ├── ea_files/            # 生成的 .mq5 文件

│   └── reports/             # 用户拖入的 HTML 报告副本

├── logs/                    # 日志文件

└── requirements.txt         # 依赖清单


---

## 4. 状态机详细设计

### 4.1 状态列表（按顺序）

| 状态名称 | 输入 | 输出 | 错误处理 |
|---------|------|------|----------|
| INIT | 用户点击“开始” | 加载配置 | 配置缺失则弹出警告 |
| GP_RUNNING | 配置 | strategy.json | Stratevo 崩溃则显示错误并允许重试 |
| AI_TRANSLATING | strategy.json | .mq5 文件 | LLM API 超时/失败则重试最多3次 |
| COMPILING | .mq5 | 编译结果（pass/fail） | fail 时携带错误信息回退至 AI_TRANSLATING 并重试（最多2次） |
| WAITING_FOR_MT5 | .mq5 路径 | 用户拖入 HTML | 无超时，用户可取消 |
| PARSING_REPORT | HTML 文件 | equity 序列 + KPI dict | 解析失败提示用户检查 HTML 格式 |
| MC_TESTING | equity 序列 | MC 结果（置信带、PF分布、MaxDD分布） | 数据不足时提示用户增加回测周期 |
| DECIDING | MC 结果 + 阈值 | ACCEPT 或 REJECT | 阈值无效时使用默认值 |
| FINISH | ACCEPT 或 REJECT | 显示最终报告 | 无 |

### 4.2 状态转移图（纯文本）

主干顺序（正常流转）：

INIT → GP_RUNNING → AI_TRANSLATING → COMPILING → WAITING_FOR_MT5 → PARSING_REPORT → MC_TESTING → DECIDING → FINISH

回退/重试分支（异常流转）：

• 从 GP_RUNNING 可回退到自身（Stratevo 崩溃 → 用户点"重试"，重新演化）

• 从 AI_TRANSLATING 可回退到自身（LLM 超时/报错 → 自动重试最多 3 次；仍失败则用户手动干预）

• 从 COMPILING 失败时可回退到 AI_TRANSLATING（把编译错误喂给 LLM 重生成 .mq5，最多 2 次；2 次仍 fail 则退到 ERROR）

• 从 PARSING_REPORT 失败时可重新进入自身（用户重新拖一个 HTML 进来重解析）

• WAITING_FOR_MT5 无超时，用户可取消 → 回到 INIT 或 ERROR

两个全局额外状态：

• 任意阶段出现不可恢复错误 → 转入 ERROR（显示错误 + "重置"回 INIT）

• 任意阶段用户点"暂停" → 转入 PAUSED（保留上下文，点"继续"回到原状态）

### 4.3 额外状态

- **ERROR**: 任何阶段出现不可恢复错误时进入，显示错误详情，提供“重置”按钮回到 INIT。
- **PAUSED**: 用户可随时暂停流水线（保留当前状态上下文），恢复后继续。

---

## 5. 关键模块实现要求

### 5.1 `gp_module.py`
- 通过 `subprocess` 调用 Stratevo CLI（假设已安装并可全局调用 `stratevo evolve`）
- 解析 Stratevo 输出的 JSON 文件（需确认其输出格式，如 `factors`, `weights`, `thresholds`, `timeframe`, `symbol`）
- 若 Stratevo 未安装或执行失败，抛出异常并在 UI 显示安装指南

### 5.2 `ai_translator.py`
- 读取 `strategy.json`，填充 prompt 模板（`prompt_template.txt`）
- 调用 LLM API（支持 Claude、DeepSeek、GPT，通过配置选择）
- 接收返回的 `.mq5` 代码，写入 `outputs/ea_files/` 目录
- 必须包含重试机制：失败时等待 5 秒后重试，最多 3 次
- 注意：LLM 可能返回 markdown 包裹的代码块，需提取纯代码

### 5.3 `compiler_checker.py`
- 尝试调用本地 MetaEditor.exe（Windows）或 MQL5 命令行编译器（若有）
- 若无法调用编译器，则跳过此步骤（设置配置项 `skip_compilation: true`）
- 捕获编译错误输出，格式化后传递给 AI_TRANSLATING 作为重试反馈

### 5.4 `report_parser.py`
- 解析 MT5 Strategy Tester HTML 报告（英文版）
- 提取字段：Total Net Profit, Profit Factor, Expected Payoff, Max Drawdown, Sharpe Ratio, Total Trades, Win Rate
- 提取 equity 曲线（通常位于 HTML 中 `<table class="equity">` 或 JavaScript 变量中）
- 返回字典和 pandas Series

### 5.5 `mc_tester.py`
- 对 equity 序列执行 bootstrap 重采样（默认 1000 次）
- 计算每次重采样的 PF、MaxDD、Sharpe、恢复因子
- 输出 90% 置信区间、中位数、标准差
- 可选集成 backtrade 的 Walk-Forward 模块（若安装则启用，否则只做 MC）
- 所有结果存入字典供决策引擎使用

### 5.6 `decision_engine.py`
- 读取配置中的阈值（如 `mc_pf_lower_bound: 1.2`, `mc_maxdd_upper_bound: 30`, `wf_min_avg_pf: 1.0`）
- 若 MC 90% 置信区间下限 PF >= 1.2 且 MaxDD <= 30% 则 ACCEPT，否则 REJECT
- 若启用了 WF，则额外要求 WF OOS 平均 PF >= 1.0
- 输出决策结果及原因（哪些指标未达标）

---

## 6. UI 设计要求

- **主窗口分为三个区域**：
  - **左侧配置面板**：品种、时间框架、GP 参数（种群大小、代数）、LLM 选择及 API Key、MC 阈值
  - **中央状态面板**：当前状态名称、进度条、实时日志输出（类似终端滚动）
  - **右侧结果面板**：tab 页签显示 equity 曲线、MC 分布直方图、KPI 表格、决策结果
- **底部工具栏**：“开始”、“暂停”、“重置”、“打开输出文件夹”
- **拖拽区域**：在结果面板中嵌入一个 DropArea，用户可将 MT5 HTML 拖入，触发解析

---

## 7. 注意事项

1. **MT5 回测自动化**：本项目 MVP 不实现 MT5 自动化触发，采用“手动拖拽 HTML”桥接。后续版本可通过 pyautogui 或 MT5 COM 接口扩展。
2. **Stratevo 安装**：用户需提前安装 Stratevo（`pip install stratevo`），程序首次启动时会检查并给出指引。
3. **LLM API 密钥安全**：API Key 存储在本地 config.yaml 中，不提交到版本控制。建议使用系统密钥环（keyring）增强安全性。
4. **MQ5 模板**：提供的模板必须经过实际 MT5 编译验证，确保 `OnTick()` 中 `CopyBuffer` 用法正确、`CTrade` 对象初始化正确、MagicNumber 固定。
5. **错误日志**：所有阶段均记录详细日志到 `logs/` 目录，便于调试。
6. **线程安全**：GP 演化、LLM 调用、MC 仿真均为耗时操作，必须在后台线程执行，通过信号/槽更新 UI。
7. **跨平台**：优先支持 Windows（MT5 生态），但代码应尽量兼容 macOS/Linux（跳过 MT5 相关步骤）。
8. **配置文件**：config.yaml 应包含注释说明每个参数的作用和合法取值范围。

---

## 8. 期望输出

AI 应生成完整的项目代码，包括：

- 所有 Python 文件（main.py, state_machine.py, 各 modules/*.py, ui/*.py）
- 模板文件（mq5_template.mq5, prompt_template.txt）
- 配置文件示例（config.yaml）
- requirements.txt
- README.md（包含安装步骤、使用说明、常见问题）

### 代码风格要求

- 使用类型注解
- 每个函数/类有 docstring（中文或英文均可）
- 遵循 PEP8
- 状态机使用 QStateMachine 的 `addState`/`addTransition` 方法实现
- 异步任务使用 QThread 子类或 QRunnable + QThreadPool

---

## 9. 附加要求

- 在 README 中说明如何配置 LLM API（Claude/DeepSeek/GPT）的 endpoint 和 key
- 提供一份测试用的 config.yaml 示例（针对 EURUSD H1）
- 在 `mq5_template.mq5` 中预留注释标记 `// USER_MODIFY_START` 和 `// USER_MODIFY_END`，标明 LLM 只能修改此区域内的因子计算和阈值逻辑，不得改动其他部分

---

## 10. 开始生成

请根据以上规范，生成完整的项目源代码。首先输出项目目录树，然后逐个文件列出代码内容。确保代码可直接运行（除 LLM API Key 和 Stratevo 安装外无其他外部依赖）。


## 以下为问答参考

问：“然后再给我一个我需要安装，或者是拉取哪些开源库？给我项目地址。”

答：
好，把这条链要装/拉的东西拆成两层：工程内依赖（你的 AutoStrategyPipeline 自己 requirements.txt 里的）和链路外围工具（Stratevo / mt5-portfolio-manager / Trading Analyzer / backtrade 这类独立跑的，不 pip 进你工程）。两层分开列，避免混。


------

📦 一、工程内依赖（AutoStrategyPipeline 的 requirements.txt）

这些是你 GUI 项目自己要 import 的，直接 pip install 即可。

包名	版本建议	用途	安装
PySide6	>=6.5	Qt GUI + QStateMachine	pip install PySide6
pandas	>=2.0	equity 序列 / KPI 表	pip install pandas
numpy	>=1.24	MC 重采样 / 数值计算	pip install numpy
requests	latest	调 LLM API (Claude/DeepSeek/GPT)	pip install requests
beautifulsoup4	latest	解析 MT5 HTML 报告	pip install beautifulsoup4
lxml	latest	BS4 的 HTML parser 后端（比 html.parser 快）	pip install lxml
pyqtgraph	latest	高性能 equity/MC 曲线（可选，也可用 matplotlib）	pip install pyqtgraph
matplotlib	latest	备用图表（MC 分布直方图）	pip install matplotlib
quantstats	latest	MC 仿真 + 绩效指标（Sharpe/Sortino/恢复因子等）	pip install quantstats
empyrical	latest	量化指标库（quantstats 依赖它，单独装也常用）	pip install empyrical
pyyaml	latest	读 config.yaml	pip install pyyaml
keyring	optional	API Key 存系统密钥环（增强安全）	pip install keyring

💡 quantstats 在 Windows 上可能要先装 ta-lib 的 C 库，嫌麻烦可以只装 empyrical + 自写 MC，差别不大。


------

🔗 二、链路外围工具（独立安装/拉取，不进你工程）

这些是整条链路上的"外挂节点"，你 GUI 通过 subprocess / 文件路径监听 / 拖拽 跟它们交互，不是 import。

① Stratevo（GP 演化核）

• Repo: https://github.com/NeuZhou/stratevo 

• License: AGPL-3.0（衍生品必须开源，你自己玩没事，别商业化闭源发布）

• 安装: pip install stratevo （PyPI 最新 6.0.5，2026-04 更新）

• 验证: stratevo evolve --quick 两分钟出 demo

• 注意: 偏 crypto/US 市场，A 股要自己换数据源；因子 484 个，WF+MC 内置

② mt5-portfolio-manager（MT5 HTML 报表诊断）

• Repo: https://github.com/Sebastianlr11/mt5-portfolio-manager

• License: 未明示（Node/React 自用无压力，商用问作者）

• 安装:

git clone https://github.com/Sebastianlr11/mt5-portfolio-manager.git
cd mt5-portfolio-manager && npm install && npm run dev


• 依赖: Node.js 18+ / npm 9+

• 用法: 浏览器打开 localhost，拖 MT5 HTML 进去；你 GUI 可以不装它，让用户自己跑，或者你 GUI 里嵌 subprocess 起它

③ Trading Analyzer（MT5 CSV 实盘诊断，桌面 App）

• Repo: https://github.com/lakjdfalken/trading-analyzer

• License: MIT

• 安装（三种任选）:

  • 推荐: Releases 页下预编译（TradingAnalyzer-macOS.dmg / TradingAnalyzer-Windows-x64.zip），双击即用

  • 源码跑: pip install -r requirements.txt + cd frontend && npm run build + python app.py

• 用法: 你 GUI 不用嵌它，让用户自己看实盘 CSV 就行

④ backtrade（WFO + CPCV + MC + Streamlit，对位 QA4 诊断层）

⚠️ 这里有个坑要先点：backtrade ≠ backtrader，两个完全不同的项目，pip 名字别打错。

• backtrader（cloudQuant/backtrader）是老牌回测框架，pip 名 backtrader 

• backtrade（你要的这个）是 Streamlit 向的 WFO+CPCV+MC 诊断工具，前文提的 utkarshg20/backtrade

由于搜索没精确命中 backtrade 的 repo（被 backtrader 盖了），稳妥做法：你这条链里 MC/WFO 那段其实 quantstats + empyrical + sklearn 自写 80 行就够用，backtrade 作为"可选外挂"先不硬依赖，等你跑通了再决定是否集成。如果要装：

pip install backtrade   # 确认 PyPI 有这个名，没有就 git clone 源码装


如果 PyPI 搜不到，可能是作者没传 PyPI，直接 git clone + pip install -e .。

⑤ MetaEditor / MT5（不在开源里，但你本地必须有）

• MT5 安装时自带 MetaEditor.exe（编译 .mq5 用）

• 你 GUI 的 compiler_checker.py 里要配路径，比如：

C:/Program Files/MetaTrader 5/MetaEditor.exe


• 不用额外装，MT5 装好就有


------

📄 三、整合后的 requirements.txt（给你的工程）

# AutoStrategyPipeline - requirements.txt
# Python 3.12+

# GUI
PySide6>=6.5

# 数据处理
pandas>=2.0
numpy>=1.24

# HTTP / LLM
requests>=2.31

# HTML 解析（MT5 报告）
beautifulsoup4>=4.12
lxml>=5.0

# 图表
pyqtgraph>=0.13
matplotlib>=3.8

# 量化 / MC
quantstats>=0.0.80
empyrical>=0.5

# 配置
pyyaml>=6.0

# 可选：API Key 存系统密钥环
keyring>=24.0


注：Stratevo 不写进这个 requirements.txt，因为它是用户系统级依赖（跟你 GUI 平级），不是你工程 import 的库——你在 gp_module.py 里用 subprocess.call("stratevo evolve ...") 调它，所以让用户自己 pip install stratevo 就行。


------

🛠 四、你本地要装的全景清单（按装的顺序）

# 1. Python 3.12+（自己保证有）
python --version

# 2. 你的工程依赖
pip install -r requirements.txt

# 3. 链路外围（用户侧也要装）
pip install stratevo                    # GP 演化
# Node.js 18+（mt5-portfolio-manager 要）
npm install -g npm                      # 确保 npm 9+
git clone https://github.com/Sebastianlr11/mt5-portfolio-manager.git
# Trading Analyzer 去 Releases 下预编译包，不用 npm

# 4. MT5 + MetaEditor（经纪商那装，自带）
# 5. LLM API Key（Claude / DeepSeek / GPT 任一个）



------

⚠️ 几个容易踩的坑

1. Stratevo 是 AGPL-3.0——你如果只是自己用 + 不发布，没事；如果把 GUI 打包发到 GitHub 让别人用，你的工程不 import Stratevo（只 subprocess 调），所以你的代码可以不 AGPL，但用户那边 Stratevo 本身是 AGPL 跑的，合规没问题。

2. backtrade vs backtrader 别 pip 错——pip install backtrader 装的是 cloudQuant 那个老牌回测框架（MIT），不是你要的 WFO+MC Streamlit 那款。如果 PyPI 搜不到 backtrade，就 git clone 源码装，或者干脆用 quantstats 自写 MC 那段（更可控）。

3. mt5-portfolio-manager 是 Node/React，不是 Python——你 GUI 如果只想"接收用户拖进来的 HTML 然后自己解析"，其实可以不装它，让它作为用户侧的"可选外挂"（用户想看合并报表再去跑它）。这样你工程少一个 Node 依赖。

4. Trading Analyzer 源码跑要 Python + Node 两套——建议直接下 Releases 预编译包，省事。

要不要我顺手把 requirements.txt + config.yaml 示例 + gp_module.py 里那段 subprocess 调 Stratevo 的胶水先写出来？这三块是工程启动最先要的，写完你 python main.py 就能点到"GP_RUNNING"那步了。


问：“然后还有一个问题，就是我的项目是在 MacBook Pro 上进行编写的，但是呢，我这个项目实际是要运行在 Windows 电脑上的。”

答：
这个场景其实非常常见，而且对你这个项目来说是可行的，但要处理几个坑。先给结论：MacBook Pro 写代码没问题，AutoStrategyPipeline 大部分模块在 macOS 上能跑能调试，唯一卡住的是 MT5/MetaEditor 那段（Windows-only），需要用 mock + 条件分支绕过。下面拆给你。


------

🖥️ Mac 开发 → Win 运行的适配清单

1. 开发期在 Mac 上能跑什么、不能跑什么

模块	Mac 能否跑	说明
PySide6 GUI	✅	Qt 跨平台，Mac/Win 表现一致
gp_module.py（Stratevo）	✅	Stratevo 纯 Python + numpy/scipy，pip 直接装
ai_translator.py（LLM API）	✅	网络调用，无平台差异
compiler_checker.py（MQL5 编译）	❌	MetaEditor.exe 是 Windows-only
report_parser.py（HTML 解析）	✅	纯解析，无平台差异
mc_tester.py（MC 仿真）	✅	pandas/numpy/quantstats 全跨平台
decision_engine.py	✅	纯逻辑
MT5 Strategy Tester 回测	❌	MT5 桌面版 macOS 官方已停更（最后一个 build 是 2714 左右，且不支持 Hedging 账户），不建议在 Mac 上用

💡 所以 Mac 开发期的策略是：除了 compiler_checker 和 WAITING_FOR_MT5 两段，其他全部能在 Mac 上闭环调试。这两段用 mock 顶掉。


------

2. 代码层面要做的两件事

2.1 用 platform.system() 做运行时分支

在 compiler_checker.py 和状态机里加平台判断：

import platform

IS_MAC = platform.system() == "Darwin"
IS_WIN = platform.system() == "Windows"


• Mac 上：compiler_checker 直接返回 {"status": "skipped", "reason": "macOS 无 MetaEditor，请在 Windows 上编译"}，状态机从 COMPILING 自动跳到 WAITING_FOR_MT5（或加一个 COMPILING_SKIP 过渡态）

• Win 上：走正常的 MetaEditor.exe 调用

2.2 config.yaml 里把路径做成平台感知

mt5:
  metaeditor_path:
    win: "C:/Program Files/MetaTrader 5/MetaEditor.exe"
    mac: null   # macOS 下自动 skip
  terminal_path:
    win: "C:/Program Files/MetaTrader 5/terminal64.exe"
    mac: null


加载配置时按平台取，Mac 取到 null 就自动切 skip 模式。


------

3. 开发期推荐的"Mock 工作流"

Mac 上调试时，把 WAITING_FOR_MT5 那段改成手动导入 HTML 样例：

• 在 outputs/reports/ 里预先放一份真实 MT5 跑出来的 HTML 样例（你在 Windows 机器上跑一次 MT5 回测，把 HTML 拷回 Mac 放进这个目录）

• Mac 开发时，WAITING_FOR_MT5 状态加一个"Load Sample"按钮，直接读这份样例 HTML → 走 PARSING_REPORT → MC_TESTING → DECIDING

• 这样整条状态机除了"真正调 MT5 回测"那跳，其余全流程能在 Mac 上跑通 UI + 逻辑

等于开发期链路变成：

Mac: INIT → GP → AI → COMPILING(skip) → WAITING(Load Sample HTML) → PARSE → MC → DECIDE → FINISH
                                                                  ↑
                                                             预置样例 HTML



------

4. 部署到 Windows 那步

4.1 依赖一致性

requirements.txt 两边完全一致（PySide6/pandas/numpy 这些都跨平台），Windows 上 pip install -r requirements.txt 就行。唯一要多装的是：

pip install stratevo          # 同上
# MT5 安装（经纪商客户端，自带 MetaEditor）


4.2 打包建议

不要在 Mac 上打 Windows exe（PyInstaller 跨平台打包不稳），到 Windows 机器上再打：

# Windows 上
pip install pyinstaller
pyinstaller -w -F main.py --name AutoStrategyPipeline


-w 隐藏控制台（GUI 用），-F 单文件。Mac 上开发期直接用 python main.py 跑就行，别急着打包。

4.3 Git 同步

Mac → Win 用 Git 同步最顺。.gitignore 里要加的：

outputs/
logs/
config.yaml      # 每台机器自己配（API Key 别提交！）
__pycache__/
*.pyc


config.yaml 提交一个 config.example.yaml 模板，Mac 和 Win 各建自己的 config.yaml。


------

5. 一个 Mac 特有的小坑

PySide6 在 macOS 上的签名问题：如果 Mac 上跑 python main.py 时 GUI 起不来或菜单栏异常，大概率是 Qt 的插件路径问题，解决：

export QT_QPA_PLATFORM_PLUGIN_PATH=$(python -c "import PySide6; print(PySide6.__path__[0])")/Qt/plugins


或者在 main.py 开头加：

import os
os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = os.path.join(
    os.path.dirname(__import__("PySide6").__file__), "Qt", "plugins"
)


Win 上没这问题。


------

6. 给你的开发节奏建议

📌 Mac 上做 80% 的工作：UI 搭建、状态机逻辑、GP→AI→解析→MC→决策全链路跑通（用预置 HTML 样例），LLM prompt 调优也在 Mac 上做（API 调用不分平台）。

📌 Win 上做 20% 的收尾：MetaEditor 编译校验、MT5 回测真实跑一轮、PyInstaller 打包 exe、整体联调。

📌 关键：compiler_checker.py 和 WAITING_FOR_MT5 那两个状态在 Mac 上必须用 mock/skip 保活，否则状态机跑不通，UI 没法调。

要不要我把 compiler_checker.py 那段带 platform 分支 + mock 返回的骨架先写给你？这样你 Mac 上 python main.py 一点就能从 INIT 一路跑到 FINISH（停在 LOAD SAMPLE HTML 那步），UI 全通。
