import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path
from datetime import datetime


class ReportGenerator:
    def __init__(self, output_dir: Path, dpi: int = 150):
        self.output_dir = output_dir
        self.dpi = dpi
        self.output_dir.mkdir(parents=True, exist_ok=True)
        plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "Arial", "DejaVu Sans"]
        plt.rcParams["axes.unicode_minus"] = False

    def _color_for_strategy(self, name: str) -> str:
        if "Alpha" in name or "alpha" in name:
            return "#3C2ECA"
        elif "RPS" in name or "Quant" in name:
            return "#6F6FFF"
        elif "Minervini" in name or "minervini" in name:
            return "#22A5F7"
        return "#888888"

    def generate_equity_curves(self, results: dict, spy_nav: pd.Series = None) -> str:
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8), gridspec_kw={"height_ratios": [3, 1]})
        for name, data in results.items():
            nav = data["metrics"]["nav_series"]
            color = self._color_for_strategy(name)
            (nav / nav.iloc[0] * 100).plot(ax=ax1, label=name, color=color, linewidth=1.8)
        if spy_nav is not None and not spy_nav.empty:
            (spy_nav / spy_nav.iloc[0] * 100).plot(ax=ax1, label="SPY 基准", color="#999999", linewidth=1.2, linestyle="--")
        ax1.set_title("策略净值曲线对比", fontsize=14, fontweight="bold")
        ax1.set_ylabel("净值 (基准=100)")
        ax1.legend(fontsize=10)
        ax1.grid(True, alpha=0.3)
        for name, data in results.items():
            dd = data["metrics"]["drawdown_series"] * 100
            color = self._color_for_strategy(name)
            dd.plot(ax=ax2, label=name, color=color, alpha=0.7, linewidth=1)
        ax2.set_title("回撤对比", fontsize=12)
        ax2.set_ylabel("回撤 (%)")
        ax2.legend(fontsize=9)
        ax2.grid(True, alpha=0.3)
        plt.tight_layout()
        path = str(self.output_dir / "equity_curves.png")
        plt.savefig(path, dpi=self.dpi)
        plt.close()
        return path

    def generate_trade_analysis(self, results: dict) -> dict:
        paths = {}
        for name, data in results.items():
            trades = data["result"]["trades"]
            if not trades:
                continue
            fig, axes = plt.subplots(2, 2, figsize=(14, 10))
            fig.suptitle(f"{name} - 交易分析", fontsize=14, fontweight="bold")
            pnls = [t.pnl_pct for t in trades]
            colors = ["#1DC981" if p > 0 else "#E8463A" for p in pnls]
            axes[0, 0].bar(range(len(pnls)), pnls, color=colors, alpha=0.7)
            axes[0, 0].axhline(y=0, color="black", linewidth=0.5)
            axes[0, 0].set_title("每笔交易 P&L (%)")
            axes[0, 0].set_xlabel("交易序号")
            axes[0, 0].set_ylabel("收益率 (%)")
            reasons = data["metrics"]["sell_reasons"]
            if reasons:
                axes[0, 1].pie(reasons.values(), labels=reasons.keys(), autopct="%1.0f%%",
                               colors=plt.cm.Set3.colors[:len(reasons)])
                axes[0, 1].set_title("退出原因分布")
            hold_days = [(t.sell_date - t.buy_date).days for t in trades]
            axes[1, 0].hist(hold_days, bins=20, color="#6F6FFF", alpha=0.7, edgecolor="white")
            axes[1, 0].set_title("持仓周期分布")
            axes[1, 0].set_xlabel("天数")
            axes[1, 0].set_ylabel("频次")
            sorted_trades = sorted(trades, key=lambda t: t.pnl_pct, reverse=True)
            top_n = min(15, len(sorted_trades))
            top_trades = sorted_trades[:top_n]
            bottom_trades = sorted_trades[-top_n:] if len(sorted_trades) > top_n else []
            display = top_trades + bottom_trades
            symbols = [t.symbol for t in display]
            pnls_display = [t.pnl_pct for t in display]
            colors2 = ["#1DC981" if p > 0 else "#E8463A" for p in pnls_display]
            axes[1, 1].barh(range(len(symbols)), pnls_display, color=colors2, alpha=0.7)
            axes[1, 1].set_yticks(range(len(symbols)))
            axes[1, 1].set_yticklabels(symbols, fontsize=8)
            axes[1, 1].set_title("Top/Bottom 交易")
            axes[1, 1].set_xlabel("收益率 (%)")
            plt.tight_layout()
            safe_name = name.replace(" ", "_").replace("/", "_")
            path = str(self.output_dir / f"{safe_name}_trades.png")
            plt.savefig(path, dpi=self.dpi)
            plt.close()
            paths[name] = path
        return paths

    def generate_monthly_returns(self, results: dict) -> dict:
        paths = {}
        for name, data in results.items():
            nav = data["metrics"]["nav_series"]
            try:
                monthly = nav.resample("ME").last().pct_change() * 100
            except ValueError:
                monthly = nav.resample("M").last().pct_change() * 100
            if monthly.empty:
                continue
            fig, ax = plt.subplots(figsize=(12, 5))
            colors = ["#1DC981" if v > 0 else "#E8463A" for v in monthly]
            ax.bar(range(len(monthly)), monthly, color=colors, alpha=0.8, edgecolor="white", linewidth=0.5)
            ax.axhline(y=0, color="black", linewidth=0.5)
            if len(monthly) > 0:
                ax.set_xticks(range(0, len(monthly), max(1, len(monthly) // 12)))
                ax.set_xticklabels([d.strftime("%Y-%m") for d in monthly.index[::max(1, len(monthly) // 12)]],
                                   rotation=45, fontsize=8)
            ax.set_title(f"{name} - 月度收益率 (%)", fontsize=13, fontweight="bold")
            ax.set_ylabel("收益率 (%)")
            ax.grid(True, alpha=0.3)
            plt.tight_layout()
            safe_name = name.replace(" ", "_").replace("/", "_")
            path = str(self.output_dir / f"{safe_name}_monthly.png")
            plt.savefig(path, dpi=self.dpi)
            plt.close()
            paths[name] = path
        return paths

    def generate_excel(self, results: dict):
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        wb = Workbook()
        ws = wb.active
        ws.title = "策略对比"
        headers = ["指标"] + list(results.keys())
        ws.append(headers)
        for col in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill(start_color="4B3FE3", end_color="4B3FE3", fill_type="solid")
            cell.alignment = Alignment(horizontal="center")
        metrics_keys = ["total_return", "cagr", "sharpe", "max_drawdown", "ann_volatility",
                        "win_rate", "avg_win", "avg_loss", "profit_factor", "total_trades", "final_value"]
        metrics_names = ["累计收益(%)", "年化收益(%)", "夏普比率", "最大回撤(%)", "年化波动(%)",
                        "胜率(%)", "平均盈利(%)", "平均亏损(%)", "盈亏比", "总交易数", "最终资金"]
        for i, key in enumerate(metrics_keys):
            ws.cell(row=i + 2, column=1, value=metrics_names[i])
            for j, (name, data) in enumerate(results.items()):
                ws.cell(row=i + 2, column=j + 2, value=data["metrics"][key])
        for name, data in results.items():
            safe_name = name.replace(" ", "_").replace("/", "_")
            ws_trades = wb.create_sheet(f"{safe_name}_交易记录")
            ws_trades.append(["股票", "买入日", "卖出日", "买入价", "卖出价", "收益率(%)", "盈亏($)", "退出原因"])
            for t in data["result"]["trades"]:
                ws_trades.append([t.symbol, str(t.buy_date.date()), str(t.sell_date.date()),
                                  round(t.buy_price, 2), round(t.sell_price, 2),
                                  round(t.pnl_pct, 2), round(t.pnl_abs, 2), t.sell_reason])
        path = str(self.output_dir / "策略对比结果.xlsx")
        wb.save(path)
        return path

    def generate_html_report(self, results: dict, chart_paths: dict,
                             spy_nav=None, sectors=None) -> str:
        strategies_html = ""
        for name, data in results.items():
            m = data["metrics"]
            r = data["result"]
            trades = r["trades"]
            top5 = sorted(trades, key=lambda t: t.pnl_pct, reverse=True)[:5] if trades else []
            bottom5 = sorted(trades, key=lambda t: t.pnl_pct)[:5] if trades else []
            trade_rows = ""
            for t in top5 + bottom5:
                color = "#1DC981" if t.pnl_pct > 0 else "#E8463A"
                trade_rows += f"""
                <tr>
                    <td>{t.symbol}</td>
                    <td>{t.buy_date.strftime('%Y-%m-%d')}</td>
                    <td>{t.sell_date.strftime('%Y-%m-%d')}</td>
                    <td>${t.buy_price:.2f}</td>
                    <td>${t.sell_price:.2f}</td>
                    <td style="color:{color};font-weight:600">{t.pnl_pct:+.2f}%</td>
                    <td>{t.sell_reason}</td>
                </tr>"""
            sell_reasons_html = ""
            for reason, count in m["sell_reasons"].items():
                pct = count / m["total_trades"] * 100 if m["total_trades"] > 0 else 0
                sell_reasons_html += f"<span class='tag'>{reason}: {count}次 ({pct:.0f}%)</span>"
            trade_chart = chart_paths.get("trades", {}).get(name, "")
            monthly_chart = chart_paths.get("monthly", {}).get(name, "")
            strategies_html += f"""
            <div class="strategy-section">
                <h2>{name}</h2>
                <div class="kpi-grid">
                    <div class="kpi-card"><div class="kpi-label">累计收益</div><div class="kpi-value {'pos' if m['total_return']>0 else 'neg'}">{m['total_return']:+.2f}%</div></div>
                    <div class="kpi-card"><div class="kpi-label">年化收益</div><div class="kpi-value {'pos' if m['cagr']>0 else 'neg'}">{m['cagr']:+.2f}%</div></div>
                    <div class="kpi-card"><div class="kpi-label">夏普比率</div><div class="kpi-value">{m['sharpe']:.2f}</div></div>
                    <div class="kpi-card"><div class="kpi-label">最大回撤</div><div class="kpi-value neg">{m['max_drawdown']:.2f}%</div></div>
                    <div class="kpi-card"><div class="kpi-label">胜率</div><div class="kpi-value">{m['win_rate']:.1f}%</div></div>
                    <div class="kpi-card"><div class="kpi-label">盈亏比</div><div class="kpi-value">{m['profit_factor']:.2f}</div></div>
                    <div class="kpi-card"><div class="kpi-label">总交易数</div><div class="kpi-value">{m['total_trades']}</div></div>
                    <div class="kpi-card"><div class="kpi-label">最终资金</div><div class="kpi-value">${m['final_value']:,.0f}</div></div>
                </div>
                <div class="reasons">{sell_reasons_html}</div>
                {f'<img src="file:///{trade_chart}" class="chart-img" />' if trade_chart else ''}
                {f'<img src="file:///{monthly_chart}" class="chart-img" />' if monthly_chart else ''}
                <h3>重点交易</h3>
                <table class="trade-table">
                    <tr><th>股票</th><th>买入日</th><th>卖出日</th><th>买入价</th><th>卖出价</th><th>收益率</th><th>退出原因</th></tr>
                    {trade_rows}
                </table>
            </div>"""
        equity_chart = chart_paths.get("equity", "")
        comparison_table = ""
        metrics_display = [
            ("累计收益(%)", "total_return"), ("年化收益(%)", "cagr"),
            ("夏普比率", "sharpe"), ("最大回撤(%)", "max_drawdown"),
            ("年化波动(%)", "ann_volatility"), ("胜率(%)", "win_rate"),
            ("盈亏比", "profit_factor"), ("总交易数", "total_trades"),
        ]
        for label, key in metrics_display:
            row = f"<tr><td class='row-label'>{label}</td>"
            for name, data in results.items():
                val = data["metrics"][key]
                if key in ("total_return", "cagr"):
                    cls = "pos" if val > 0 else "neg"
                    row += f"<td class='{cls}'>{val:+.2f}</td>"
                elif key == "max_drawdown":
                    row += f"<td class='neg'>{val:.2f}</td>"
                else:
                    row += f"<td>{val}</td>"
            row += "</tr>"
            comparison_table += row
        col_count = len(results) + 1
        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>量化选股策略对比报告</title>
<style>
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
body {{ font-family: "SF Pro Text", "PingFang SC", "Microsoft YaHei", system-ui, sans-serif;
       background: #0F0F1A; color: #E5E5E5; padding: 24px; }}
.header {{ text-align: center; padding: 40px 0; background: linear-gradient(135deg, #1a1a2e, #16213e);
           border-radius: 16px; margin-bottom: 24px; }}
.header h1 {{ font-size: 28px; color: #FFF; margin-bottom: 8px; }}
.header p {{ color: #A0A0B0; font-size: 14px; }}
.comparison-table {{ width: 100%; border-collapse: collapse; margin: 24px 0;
                     background: #1A1A2E; border-radius: 12px; overflow: hidden; }}
.comparison-table th {{ background: #4B3FE3; color: #FFF; padding: 12px 16px; font-size: 13px; }}
.comparison-table td {{ padding: 10px 16px; border-bottom: 1px solid #2A2A3E; text-align: center; font-size: 14px; }}
.comparison-table .row-label {{ text-align: left; font-weight: 600; color: #C0C0D0; }}
.pos {{ color: #1DC981; }} .neg {{ color: #E8463A; }}
.chart-img {{ width: 100%; max-width: 900px; margin: 16px 0; border-radius: 8px; }}
.strategy-section {{ background: #1A1A2E; border-radius: 12px; padding: 24px; margin: 24px 0; }}
.strategy-section h2 {{ color: #FFF; font-size: 20px; margin-bottom: 16px; border-bottom: 2px solid #4B3FE3; padding-bottom: 8px; }}
.strategy-section h3 {{ color: #C0C0D0; font-size: 16px; margin: 20px 0 10px; }}
.kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 12px; margin-bottom: 16px; }}
.kpi-card {{ background: #262640; border-radius: 8px; padding: 14px; text-align: center; }}
.kpi-label {{ font-size: 11px; color: #888; text-transform: uppercase; margin-bottom: 6px; }}
.kpi-value {{ font-size: 22px; font-weight: 700; color: #FFF; }}
.kpi-value.pos {{ color: #1DC981; }} .kpi-value.neg {{ color: #E8463A; }}
.reasons {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 12px 0; }}
.tag {{ background: #2A2A4E; color: #A0A0C0; padding: 4px 12px; border-radius: 20px; font-size: 12px; }}
.trade-table {{ width: 100%; border-collapse: collapse; margin-top: 12px; }}
.trade-table th {{ background: #2A2A4E; color: #C0C0D0; padding: 8px; font-size: 12px; text-align: left; }}
.trade-table td {{ padding: 8px; border-bottom: 1px solid #2A2A3E; font-size: 13px; }}
.footer {{ text-align: center; color: #666; font-size: 12px; padding: 24px 0; border-top: 1px solid #2A2A3E; margin-top: 24px; }}
</style>
</head>
<body>
<div class="header">
    <h1>量化选股策略对比报告</h1>
    <p>生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')} | 回测区间: {list(results.values())[0]['result']['daily_dates'][0].strftime('%Y-%m-%d')} ~ {list(results.values())[0]['result']['daily_dates'][-1].strftime('%Y-%m-%d')}</p>
</div>
{f'<img src="file:///{equity_chart}" class="chart-img" />' if equity_chart else ''}
<h2 style="color:#FFF;text-align:center;margin:24px 0">策略绩效对比</h2>
<table class="comparison-table">
<tr><th>指标</th>{''.join(f'<th>{n}</th>' for n in results.keys())}</tr>
{comparison_table}
</table>
{strategies_html}
<div class="footer">
    <p>本报告仅供研究参考，不构成投资建议 | Generated by Unified Quant Screener</p>
</div>
</body>
</html>"""
        path = str(self.output_dir / "策略对比报告.html")
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        return path

    def generate_json(self, results: dict) -> str:
        output = {}
        for name, data in results.items():
            m = data["metrics"]
            trades_data = []
            for t in data["result"]["trades"]:
                trades_data.append({
                    "symbol": t.symbol,
                    "buy_date": str(t.buy_date.date()),
                    "sell_date": str(t.sell_date.date()),
                    "buy_price": round(t.buy_price, 2),
                    "sell_price": round(t.sell_price, 2),
                    "pnl_pct": round(t.pnl_pct, 2),
                    "sell_reason": t.sell_reason,
                })
            output[name] = {
                "metrics": {k: v for k, v in m.items() if k not in ("nav_series", "drawdown_series")},
                "trades": trades_data,
            }
        path = str(self.output_dir / "策略对比结果.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, indent=2)
        return path
