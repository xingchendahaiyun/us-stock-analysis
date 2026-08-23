#!/usr/bin/env python3
"""使用缓存数据运行回测并生成报告"""
import sys
import pickle
import pandas as pd
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.backtest import BacktestEngine, calc_metrics
from strategies.alpha_foundry import AlphaFoundryStrategy
from strategies.rps_screener import RpsScreenerStrategy
from strategies.minervini import MinerviniStrategy
from analysis.report import ReportGenerator
import yaml

def main():
    with open(PROJECT_ROOT / "config.yaml", "r", encoding="utf-8") as f:
        config = yaml.safe_load(f)

    print(f"\n{'#'*60}")
    print(f"#  统一量化选股引擎 (缓存数据模式)")
    print(f"#  初始资金: ${config['common']['initial_capital']:,.0f}")
    print(f"{'#'*60}\n")

    data_path = PROJECT_ROOT / "data" / "stock_data.pkl"
    with open(data_path, "rb") as f:
        cached = pickle.load(f)
    stock_data = cached["stocks"]
    spy_data = cached["spy"]
    symbols = list(stock_data.keys())
    print(f"Loaded {len(symbols)} stocks + SPY ({len(spy_data)} bars)\n")

    start_date = "2024-06-01"
    end_date = "2026-08-23"

    alpha_cfg = config["alpha_foundry"]
    rps_cfg = config["rps_screener"]
    minervini_cfg = config["minervini"]

    strategies = [
        AlphaFoundryStrategy(alpha_cfg),
        RpsScreenerStrategy(rps_cfg),
        MinerviniStrategy(minervini_cfg),
    ]

    engine = BacktestEngine(
        initial_capital=config["common"]["initial_capital"],
        commission=config["common"]["commission"]
    )

    results = {}
    for strategy in strategies:
        print(f"{'='*60}")
        print(f"运行: {strategy.name}")
        print(f"{'='*60}")
        result = engine.run(strategy, stock_data, symbols, start_date, end_date, spy_data)
        metrics = calc_metrics(result)
        results[strategy.name] = {"result": result, "metrics": metrics}
        print(f"\n  累计收益: {metrics['total_return']:+.2f}%")
        print(f"  年化收益: {metrics['cagr']:+.2f}%")
        print(f"  夏普比率: {metrics['sharpe']:.2f}")
        print(f"  最大回撤: {metrics['max_drawdown']:.2f}%")
        print(f"  胜率: {metrics['win_rate']:.1f}%")
        print(f"  盈亏比: {metrics['profit_factor']:.2f}")
        print(f"  总交易数: {metrics['total_trades']}")
        if metrics['sell_reasons']:
            for reason, count in sorted(metrics['sell_reasons'].items(), key=lambda x: -x[1]):
                print(f"    {reason}: {count}")

    print(f"\n{'='*60}")
    print("生成报告...")
    print(f"{'='*60}")
    output_dir = PROJECT_ROOT / "output"
    reporter = ReportGenerator(output_dir, config["report"].get("dpi", 150))

    spy_nav = spy_data[spy_data.index >= pd.Timestamp(start_date)]["adj_close"]

    chart_paths = {}
    print("  净值曲线...")
    chart_paths["equity"] = reporter.generate_equity_curves(results, spy_nav)
    print("  交易分析...")
    chart_paths["trades"] = reporter.generate_trade_analysis(results)
    print("  月度收益...")
    chart_paths["monthly"] = reporter.generate_monthly_returns(results)
    print("  Excel...")
    excel_path = reporter.generate_excel(results)
    print("  HTML报告...")
    html_path = reporter.generate_html_report(results, chart_paths, spy_nav)
    print("  JSON...")
    json_path = reporter.generate_json(results)

    print(f"\n{'='*60}")
    print("报告生成完成!")
    print(f"  输出目录: {output_dir}")
    print(f"{'='*60}")

if __name__ == "__main__":
    main()
