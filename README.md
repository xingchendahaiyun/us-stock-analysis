# 统一量化选股引擎 (Unified Quant Screener)

三大量化选股策略整合为一个可运行的项目。

## 集成的策略

| 策略 | 方法论 | 持仓周期 | 仓位上限 |
|------|--------|---------|---------|
| **AlphaFoundry** | Fama-French五因子 + 多因子评分 | 月度调仓 | 50只 |
| **Quant-Trade RPS** | 多周期RPS排名 + MACD退出 + 移动止损 | 1-4周 | 5只 |
| **Minervini** | 4阶段周期 + 8项趋势模板 + RS评级 | 数周-数月 | 10只 |

## 项目结构

```
unified_quant_screener/
├── config.yaml              # 统一配置文件
├── requirements.txt         # Python依赖
├── run.py                   # 主入口 (CLI)
├── core/
│   ├── data_manager.py      # 数据下载 (yfinance + 批量 + 重试)
│   └── backtest.py          # 回测引擎 + 绩效指标计算
├── strategies/
│   ├── __init__.py          # BaseStrategy接口 + Position/Trade数据类
│   ├── alpha_foundry.py     # 多因子选股策略
│   ├── rps_screener.py     # RPS相对强度策略
│   └── minervini.py         # 趋势模板选股策略
├── analysis/
│   └── report.py            # 报告生成 (HTML + Excel + 图表 + JSON)
├── data/cache/              # 数据缓存 (自动创建)
└── output/                 # 输出目录 (自动创建)
```

## 快速开始

```bash
pip install -r requirements.txt
```

### CLI 命令一览

| 命令 | 说明 |
|------|------|
| `python run.py --strategy all` | 运行全部三套策略 (S&P 500 股票池) |
| `python run.py --strategy alpha` | 仅运行 AlphaFoundry 多因子选股 |
| `python run.py --strategy rps` | 仅运行 Quant-Trade RPS 选股 |
| `python run.py --strategy minervini` | 仅运行 Minervini 趋势模板选股 |
| `python run.py --strategy all --symbols AAPL,MSFT,NVDA` | 指定股票池 (逗号分隔) |
| `python run.py --strategy all --limit 50` | 限制股票数量 (测试模式) |
| `python run.py --strategy all --start 2023-01-01` | 自定义回测开始日期 |
| `python run.py --strategy all --start 2023-01-01 --end 2026-08-23` | 自定义完整回测区间 |
| `python run.py --strategy all --no-report` | 跳过报告生成 (仅回测) |

### 参数说明

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `--strategy` | `all\|alpha\|rps\|minervini` | `all` | 选择运行的策略 |
| `--symbols` | 字符串 (逗号分隔) | S&P 500 | 指定股票池代码 |
| `--limit` | 整数 | 无 | 限制股票数量，用于快速测试 |
| `--start` | `YYYY-MM-DD` | `2024-04-01` | 回测开始日期 |
| `--end` | `YYYY-MM-DD` | 今天 | 回测结束日期 |
| `--no-report` | 标志 | 关 | 跳过报告生成，仅输出回测结果 |

### 使用示例

```bash
# 全部策略 + 默认参数
python run.py --strategy all

# 指定 3 只股票 + 自定义起始日期
python run.py --strategy all --symbols AAPL,MSFT,NVDA --start 2024-01-01

# 测试模式：仅取前 50 只股票快速验证
python run.py --strategy all --limit 50

# 仅运行 Minervini 策略 + 跳过报告
python run.py --strategy minervini --no-report
```

## 输出文件

运行后在 `output/` 目录生成:

| 文件 | 说明 |
|------|------|
| `策略对比报告.html` | HTML综合报告 (KPI卡片 + 净值曲线 + 交易分析 + 对比表) |
| `策略对比结果.xlsx` | Excel多工作表 (策略对比 + 各策略交易记录) |
| `策略对比结果.json` | 结构化JSON数据 |
| `equity_curves.png` | 三策略净值曲线 + 回撤对比 |
| `{策略名}_trades.png` | 各策略交易分析 (P&L + 退出原因 + 持仓周期 + Top标的) |
| `{策略名}_monthly.png` | 各策略月度收益柱状图 |

## 架构设计

### 统一策略接口

```python
class BaseStrategy(ABC):
    def screen(self, current_date, stock_data, spy_data) -> list[ScreenResult]
    def check_exit(self, position, current_date, df, days_held) -> str | None
```

三套策略实现同一接口，回测引擎和报告生成器无需感知策略细节。

### 数据层

- 使用 yfinance 免费数据源
- 批量下载 (默认25只/批，间隔3秒)
- 自动重试 (rate limit时等待递增时间)
- SPY 作为市场基准

### 回测引擎

- 日度遍历，支持多策略并行回测
- 仓位管理: 等权重分配，考虑交易成本
- 退出逻辑: 止损/止盈/移动止损/时间止损/信号退出
- 绩效指标: CAGR、夏普、最大回撤、胜率、盈亏比等

## 配置说明

`config.yaml` 包含所有参数:

```yaml
common:
  initial_capital: 100000    # 初始资金
  commission: 0.001           # 交易成本 0.1%
  start_date: "2024-04-01"    # 回测开始日期

alpha_foundry:
  factor_weights:             # 因子权重
    value: 0.25
    profitability: 0.25
    investment: 0.25
    momentum: 0.25
  top_n: 50                   # 选股数量
  rebalance_days: 20          # 调仓周期(天)

rps_screener:
  rps_periods: [20, 60, 120] # RPS计算周期
  rps_threshold: 85           # RPS阈值
  max_positions: 5            # 最大持仓数
  use_macd_exit: true         # MACD死叉退出

minervini:
  sma_periods: [50, 150, 200] # 均线周期
  rps_threshold: 70           # RS评级阈值
  stop_loss_pct: 7            # 止损百分比
```

## 注意事项

1. yfinance 免费数据源有请求频率限制，大量下载时需要等待
2. 回测结果仅供研究参考，不构成投资建议
3. 实盘使用前需接入付费数据源 (如 Alpha Vantage, IEX Cloud, Bloomberg)
4. Minervini 策略需要至少 260 天历史数据才能判断趋势阶段
