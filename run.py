#!/usr/bin/env python3
"""统一量化选股引擎 - 主入口

用法:
  python run.py --strategy all      # 运行全部三套策略
  python run.py --strategy alpha    # 仅运行 AlphaFoundry
  python run.py --strategy rps     # 仅运行 Quant-Trade RPS
  python run.py --strategy minervini  # 仅运行 Minervini
  python run.py --strategy all --symbols AAPL,MSFT,NVDA  # 指定股票池
  python run.py --strategy all --limit 50  # 限制股票数量(测试用)
"""

import argparse
import sys
import os
import yaml
import pandas as pd
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.data_manager import DataManager
from core.backtest import BacktestEngine, calc_metrics
from strategies.alpha_foundry import AlphaFoundryStrategy
from strategies.rps_screener import RpsScreenerStrategy
from strategies.minervini import MinerviniStrategy
from analysis.report import ReportGenerator


def load_config() -> dict:
    config_path = PROJECT_ROOT / "config.yaml"
    with open(config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def build_strategies(config: dict, strategy_names: list[str]) -> list:
    strategies = []
    if "alpha" in strategy_names or "all" in strategy_names:
        cfg = config.get("alpha_foundry", {})
        cfg["enabled"] = config.get("alpha_foundry", {}).get("enabled", True)
        strategies.append(AlphaFoundryStrategy(cfg))
    if "rps" in strategy_names or "all" in strategy_names:
        cfg = config.get("rps_screener", {})
        cfg["enabled"] = config.get("rps_screener", {}).get("enabled", True)
        strategies.append(RpsScreenerStrategy(cfg))
    if "minervini" in strategy_names or "all" in strategy_names:
        cfg = config.get("minervini", {})
        cfg["enabled"] = config.get("minervini", {}).get("enabled", True)
        strategies.append(MinerviniStrategy(cfg))
    return strategies


def run_backtest(config: dict, strategies: list, stock_data: dict,
                 symbols: list[str], start_date: str, end_date: str,
                 spy_data: pd.DataFrame) -> dict:
    engine = BacktestEngine(
        initial_capital=config["common"]["initial_capital"],
        commission=config["common"]["commission"]
    )
    results = {}
    for strategy in strategies:
        print(f"\n{'='*60}")
        print(f"运行策略: {strategy.name}")
        print(f"{'='*60}")
        result = engine.run(strategy, stock_data, symbols, start_date, end_date, spy_data)
        metrics = calc_metrics(result)
        results[strategy.name] = {"result": result, "metrics": metrics}
        print(f"\n  总收益: {metrics['total_return']:+.2f}%")
        print(f"  年化收益: {metrics['cagr']:+.2f}%")
        print(f"  夏普比率: {metrics['sharpe']:.2f}")
        print(f"  最大回撤: {metrics['max_drawdown']:.2f}%")
        print(f"  胜率: {metrics['win_rate']:.1f}%")
        print(f"  总交易数: {metrics['total_trades']}")
    return results


def main():
    parser = argparse.ArgumentParser(description="统一量化选股引擎")
    parser.add_argument("--strategy", type=str, default="all",
                        choices=["all", "alpha", "rps", "minervini"],
                        help="选择策略: all/alpha/rps/minervini")
    parser.add_argument("--symbols", type=str, default=None,
                        help="指定股票池(逗号分隔), 默认使用S&P500")
    parser.add_argument("--limit", type=int, default=None,
                        help="限制股票数量(测试用)")
    parser.add_argument("--start", type=str, default=None,
                        help="回测开始日期 (YYYY-MM-DD)")
    parser.add_argument("--end", type=str, default=None,
                        help="回测结束日期 (YYYY-MM-DD)")
    parser.add_argument("--no-report", action="store_true",
                        help="跳过报告生成")
    args = parser.parse_args()

    config = load_config()
    common = config["common"]
    data_cfg = config["data"]
    report_cfg = config["report"]

    start_date = args.start or common["start_date"]
    end_date = args.end or (datetime.now().strftime("%Y-%m-%d") if common["end_date"] == "auto" else common["end_date"])

    print(f"\n{'#'*60}")
    print(f"#  统一量化选股引擎")
    print(f"#  策略: {args.strategy}")
    print(f"#  回测区间: {start_date} ~ {end_date}")
    print(f"#  初始资金: ${common['initial_capital']:,.0f}")
    print(f"{'#'*60}\n")

    dm = DataManager(data_cfg, PROJECT_ROOT)

    if args.symbols:
        symbols = [s.strip().upper() for s in args.symbols.split(",")]
        sectors = {s: "Unknown" for s in symbols}
    else:
        print("获取 S&P 500 成分股...")
        symbols, sectors = dm.get_sp500()
        if args.limit:
            symbols = symbols[:args.limit]
            print(f"  限制为前 {args.limit} 只股票 (测试模式)")

    download_start = pd.Timestamp(start_date) - pd.Timedelta(days=400)
    print(f"\n下载股票数据 ({len(symbols)} 只)...")
    print(f"  时间范围: {download_start.strftime('%Y-%m-%d')} ~ {end_date}")
    stock_data = dm.download_batch(symbols, download_start.strftime("%Y-%m-%d"), end_date)
    print(f"\n  成功下载: {len(stock_data)} 只股票")

    print("\n下载 SPY 基准数据...")
    spy_data = dm.download_spy(download_start.strftime("%Y-%m-%d"), end_date)
    print(f"  SPY 数据: {'成功' if not spy_data.empty else '失败'} ({len(spy_data)} 天)")

    symbols = [s for s in symbols if s in stock_data]
    print(f"\n有效股票: {len(symbols)} 只")

    strategies = build_strategies(config, [args.strategy])
    if not strategies:
        print("没有可运行的策略!")
        sys.exit(1)

    results = run_backtest(config, strategies, stock_data, symbols,
                           start_date, end_date, spy_data)

    if not args.no_report:
        print(f"\n{'='*60}")
        print("生成报告...")
        print(f"{'='*60}")
        output_dir = PROJECT_ROOT / report_cfg.get("output_dir", "output")
        reporter = ReportGenerator(output_dir, report_cfg.get("dpi", 150))

        spy_nav = None
        if not spy_data.empty:
            spy_cut = spy_data[spy_data.index >= pd.Timestamp(start_date)]
            spy_nav = spy_cut["adj_close"]

        chart_paths = {}
        print("  生成净值曲线...")
        chart_paths["equity"] = reporter.generate_equity_curves(results, spy_nav)

        print("  生成交易分析图...")
        chart_paths["trades"] = reporter.generate_trade_analysis(results)

        print("  生成月度收益图...")
        chart_paths["monthly"] = reporter.generate_monthly_returns(results)

        if report_cfg.get("generate_excel", True):
            print("  生成Excel...")
            excel_path = reporter.generate_excel(results)

        if report_cfg.get("generate_html", True):
            print("  生成HTML报告...")
            html_path = reporter.generate_html_report(results, chart_paths, spy_nav, sectors)
            print(f"\n  HTML报告: {html_path}")

        print("  生成JSON数据...")
        json_path = reporter.generate_json(results)

        print(f"\n{'='*60}")
        print("报告生成完成!")
        print(f"  输出目录: {output_dir}")
        print(f"{'='*60}\n")

    dm.close()
    print("完成!")


if __name__ == "__main__":
    main()
