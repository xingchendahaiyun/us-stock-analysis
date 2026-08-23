# 统一量化选股引擎 — CLI 命令参考

## 命令一览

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

## 参数说明

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `--strategy` | `all\|alpha\|rps\|minervini` | `all` | 选择运行的策略 |
| `--symbols` | 字符串 (逗号分隔) | S&P 500 | 指定股票池代码 |
| `--limit` | 整数 | 无 | 限制股票数量，用于快速测试 |
| `--start` | `YYYY-MM-DD` | `2024-04-01` | 回测开始日期 |
| `--end` | `YYYY-MM-DD` | 今天 | 回测结束日期 |
| `--no-report` | 标志 | 关 | 跳过报告生成，仅输出回测结果 |

## 使用示例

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
