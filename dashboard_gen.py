"""三页经营看板生成器。

读取 pipeline.py 产出的 output/metrics.json，生成 assets/board/ 下的
p1_overview.png、p2_product_refund.png、p3_customer.png。

运行：python dashboard_gen.py
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
BOARD = ROOT / "assets" / "board"
BOARD.mkdir(parents=True, exist_ok=True)

BLUE = "#2563EB"
NAVY = "#1E3A8A"
TEAL = "#0D9488"
ORANGE = "#EA580C"
INK = "#0F172A"
SUB = "#475569"
LINE = "#E2E8F0"
BG = "#F1F5F9"
WHITE = "#FFFFFF"


def setup_font() -> None:
    available = {f.name for f in fm.fontManager.ttflist}
    for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "PingFang SC"):
        if name in available:
            plt.rcParams["font.sans-serif"] = [name]
            plt.rcParams["axes.unicode_minus"] = False
            return
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False


def base_page(title: str, subtitle: str, page_no: str):
    fig = plt.figure(figsize=(16, 9), facecolor=BG)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 9)
    ax.axis("off")
    ax.add_patch(FancyBboxPatch((0.25, 8.25), 15.5, 0.6,
                                boxstyle="round,pad=0.02,rounding_size=0.12",
                                facecolor=NAVY, edgecolor="none"))
    ax.text(0.55, 8.55, title, color=WHITE, fontsize=16, fontweight="bold", va="center")
    ax.text(12.4, 8.55, subtitle, color="#BFDBFE", fontsize=10, va="center", ha="right")
    ax.text(15.45, 8.55, page_no, color="#93C5FD", fontsize=11, fontweight="bold",
            va="center", ha="right")
    return fig, ax


def card(ax, x, y, w, h, title=None):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0.02,rounding_size=0.12",
                                facecolor=WHITE, edgecolor=LINE, linewidth=1.0))
    if title:
        ax.text(x + 0.25, y + h - 0.32, title, color=INK, fontsize=12,
                fontweight="bold", va="center")
        ax.plot([x + 0.25, x + w - 0.25], [y + h - 0.58, y + h - 0.58],
                color=LINE, linewidth=0.9)


def kpi(ax, x, y, w, h, label, value, note, accent=BLUE):
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0.02,rounding_size=0.12",
                                facecolor=WHITE, edgecolor=LINE, linewidth=1.0))
    ax.add_patch(FancyBboxPatch((x, y), 0.08, h, boxstyle="square,pad=0",
                                facecolor=accent, edgecolor="none"))
    ax.text(x + 0.28, y + h - 0.32, label, color=SUB, fontsize=10, va="center")
    ax.text(x + 0.28, y + h * 0.50, value, color=INK, fontsize=20,
            fontweight="bold", va="center")
    ax.text(x + 0.28, y + 0.26, note, color=SUB, fontsize=9, va="center")


def sub_axes(fig, x, y, w, h):
    return fig.add_axes([x / 16, y / 9, w / 16, h / 9])


def style_ax(ax):
    ax.set_facecolor(WHITE)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(LINE)
    ax.spines["bottom"].set_color(LINE)
    ax.tick_params(colors=SUB, labelsize=9, length=0)
    ax.grid(axis="x", color=LINE, linewidth=0.7, alpha=0.8)
    ax.set_axisbelow(True)


def band_label(band: str) -> str:
    return band.replace("-", "–") + (" 以上" if band.endswith("+") else "")


def short_name(name: str) -> str:
    return name.split("商品")[0][:6]


def page1(m):
    c = m["core"]
    cat = m["category"]["table"]
    bands = m["product"]["price_bands"]
    fig, ax = base_page("电商经营看板 · 经营总览",
                        f"观察窗 {m['quality']['order_window'][0]} ~ {m['quality']['order_window'][1]}",
                        "1 / 3")

    kpis = [
        ("成交 GMV（实付）", f"¥{c['gmv'] / 1e4:,.1f} 万", "按 actual_payment 计", BLUE),
        ("成交订单", f"{c['deal_orders']:,} 单", f"{c['units']:,} 件 · 件单比 {c['units_per_order']}", TEAL),
        ("客单价", f"¥{c['aov']:,.0f}", f"件单价 ¥{c['unit_price']:,.0f}", BLUE),
        ("退款率", f"{c['refund_rate']}%", f"{c['refund_orders']} 单退款", ORANGE),
        ("买家激活率", f"{c['buyer_activation']}%", f"{c['buyers']:,} / {c['registered_users']:,} 注册", TEAL),
    ]
    kw, gap = 2.98, 0.15
    for i, (lbl, val, note, accent) in enumerate(kpis):
        kpi(ax, 0.25 + i * (kw + gap), 6.65, kw, 1.35, lbl, val, note, accent)

    card(ax, 0.25, 0.35, 7.6, 6.05, "品类 GMV 与订单占比（TOP8）")
    a = sub_axes(fig, 1.65, 1.15, 5.95, 4.20)
    top = cat[:8][::-1]
    y = np.arange(len(top))
    style_ax(a)
    a.barh(y - 0.18, [r["gmv_share"] for r in top], height=0.34, color=BLUE, label="GMV 占比")
    a.barh(y + 0.18, [r["order_share"] for r in top], height=0.34, color="#93C5FD", label="订单占比")
    a.set_yticks(y)
    a.set_yticklabels([r["category"] for r in top], fontsize=9, color=INK)
    a.set_xlabel("占比（%）", fontsize=9, color=SUB)
    a.legend(frameon=False, fontsize=9, loc="lower right")
    ax.text(0.50, 0.48, f"前三品类 {', '.join(m['category']['top3_names'][:3])} 合计贡献 "
            f"{m['category']['top3_share']}% GMV，订单量最大的是中低价品类。",
            fontsize=9, color=SUB)

    card(ax, 8.05, 0.35, 7.7, 6.05, "价格带：订单占比 vs GMV 占比 vs 退款率")
    b = sub_axes(fig, 8.55, 1.15, 6.85, 4.20)
    style_ax(b)
    x = np.arange(len(bands))
    b.bar(x - 0.22, [r["order_share"] for r in bands], width=0.42, color="#93C5FD", label="订单占比")
    b.bar(x + 0.22, [r["gmv_share"] for r in bands], width=0.42, color=BLUE, label="GMV 占比")
    b.set_xticks(x)
    b.set_xticklabels([band_label(r["band"]) for r in bands], fontsize=9, color=INK)
    b.set_ylabel("占比（%）", fontsize=9, color=SUB)
    b.set_ylim(0, 48)
    b2 = b.twinx()
    b2.plot(x, [r["refund_rate"] for r in bands], color=ORANGE, marker="o", linewidth=2, label="退款率")
    b2.set_ylabel("退款率（%）", fontsize=9, color=ORANGE)
    b2.tick_params(colors=ORANGE, labelsize=9, length=0)
    b2.spines["top"].set_visible(False)
    b2.set_ylim(0, 8)
    h1, l1 = b.get_legend_handles_labels()
    h2, l2 = b2.get_legend_handles_labels()
    b.legend(h1 + h2, l1 + l2, frameon=False, fontsize=8.5, loc="upper left", ncol=3)
    ax.text(8.30, 0.48,
            "0–1500 元承接 79.4% 订单只产出 36.2% GMV；6000 元以上退款率 5.1% 为全站最高。",
            fontsize=9, color=SUB)

    fig.savefig(BOARD / "p1_overview.png", dpi=150, facecolor=BG)
    plt.close(fig)


def page2(m):
    prod = m["product"]
    bands = prod["price_bands"]
    c = m["core"]
    fig, ax = base_page("电商经营看板 · 商品与退款",
                        f"全站退款率 {c['refund_rate']}% · {c['refund_orders']} 单",
                        "2 / 3")

    card(ax, 0.25, 4.55, 7.6, 3.45, "销量 TOP5 与销售额 TOP5（TOP10 仅重合 1 个）")
    a1 = sub_axes(fig, 1.55, 4.90, 2.85, 2.65)
    u = prod["top_units"][:5][::-1]
    style_ax(a1)
    a1.barh(np.arange(5), [r["units"] for r in u], height=0.55, color=TEAL)
    a1.set_yticks(np.arange(5))
    a1.set_yticklabels([short_name(r["product_name"]) for r in u], fontsize=8, color=INK)
    a1.set_xlabel("销量（件）", fontsize=8.5, color=TEAL)
    a1.set_xlim(0, 58)
    a1.set_title("销量榜", fontsize=9, color=SUB, loc="left", pad=4)

    a2 = sub_axes(fig, 4.85, 4.90, 2.75, 2.65)
    g = prod["top_gmv"][:5][::-1]
    style_ax(a2)
    a2.barh(np.arange(5), [r["gmv"] / 1e4 for r in g], height=0.55, color=BLUE)
    a2.set_yticks(np.arange(5))
    a2.set_yticklabels([short_name(r["product_name"]) for r in g], fontsize=8, color=INK)
    a2.set_xlabel("销售额（万元）", fontsize=8.5, color=BLUE)
    a2.set_xlim(0, 28)
    a2.set_title("销售额榜", fontsize=9, color=SUB, loc="left", pad=4)

    card(ax, 8.05, 4.55, 7.7, 3.45, "退款排查清单（按成交单量与退款率筛选）")
    b = sub_axes(fig, 8.35, 4.85, 7.1, 2.05)
    b.axis("off")
    headers = ["商品", "成交单", "退款单", "退款率"]
    rows = [[r["product_name"][:16], r["deal_orders"], r["refunds"], f"{r['refund_rate']}%"]
            for r in prod["watch_top"][:5]]
    t = b.table(cellText=rows, colLabels=headers, cellLoc="left", colLoc="left",
                bbox=[0, 0, 1, 0.95])
    t.auto_set_font_size(False)
    t.set_fontsize(8.5)
    for (rr, cc), cell in t.get_celld().items():
        cell.set_edgecolor(LINE)
        cell.set_linewidth(0.7)
        cell.set_facecolor("#EFF6FF" if rr == 0 else WHITE)
        cell.set_text_props(color=NAVY if rr == 0 else INK,
                            fontweight="bold" if rr == 0 else "normal")
    ax.text(8.30, 4.72,
            f"共 {prod['watch_count']} 个商品落入排查区，涉及 {prod['watch_refund_share']}% 退款单；"
            f"单品最多 {prod['watch_max_refunds']} 单，先排查再决策，不直接下架。",
            fontsize=8.5, color=SUB)

    card(ax, 0.25, 0.35, 15.5, 3.95, "价格带退款率与 GMV 贡献")
    d = sub_axes(fig, 0.85, 1.10, 14.3, 2.20)
    style_ax(d)
    x = np.arange(len(bands))
    bars = d.bar(x, [r["gmv"] / 1e4 for r in bands], width=0.5, color="#BFDBFE", label="GMV（万元）")
    d.set_xticks(x)
    d.set_xticklabels([band_label(r["band"]) for r in bands], fontsize=9, color=INK)
    d.set_ylabel("GMV（万元）", fontsize=9, color=BLUE)
    d.set_ylim(0, 1400)
    for bar, r in zip(bars, bands):
        d.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 25,
               f"{r['refund_rate']}%", ha="center", va="bottom", fontsize=9,
               color=ORANGE if r["refund_rate"] >= 5 else SUB, fontweight="bold")
    d.legend(frameon=False, fontsize=9, loc="upper left")
    ax.text(0.50, 0.48, "柱上数字为该价格带退款率。6000 元以上档退款率 5.1% 最高，只占 4.8% 订单却拿走 25.0% GMV。",
            fontsize=9, color=SUB)

    fig.savefig(BOARD / "p2_product_refund.png", dpi=150, facecolor=BG)
    plt.close(fig)


def page3(m):
    rfm, km = m["rfm"], m["kmeans"]
    fig, ax = base_page("电商经营看板 · 客群分层",
                        f"RFM 存量用户 {rfm['eligible_users']:,} 人 · K-means k={km['best_k']}",
                        "3 / 3")

    card(ax, 0.25, 0.35, 9.4, 7.65, "RFM 八类：人数占比 vs GMV 占比")
    a = sub_axes(fig, 1.75, 1.15, 7.6, 5.85)
    style_ax(a)
    groups = rfm["groups"][::-1]
    y = np.arange(len(groups))
    a.barh(y + 0.18, [g["user_share"] for g in groups], height=0.34,
           color="#93C5FD", label="人数占比")
    a.barh(y - 0.18, [g["gmv_share"] for g in groups], height=0.34,
           color=BLUE, label="GMV 占比")
    a.set_yticks(y)
    a.set_yticklabels([g["label"] for g in groups], fontsize=9, color=INK)
    a.set_xlabel("占比（%）", fontsize=9, color=SUB)
    a.legend(frameon=False, fontsize=9, loc="lower right")
    ax.text(0.50, 0.48,
            f"四类重点客群占 {rfm['important_user_share']}% 人数，贡献 {rfm['important_gmv_share']}% GMV。",
            fontsize=9, color=SUB)

    card(ax, 9.85, 4.55, 5.9, 3.45, "K-means 客群价值占比")
    b = sub_axes(fig, 10.80, 4.85, 4.65, 2.35)
    style_ax(b)
    prof = km["profiles"]
    y2 = np.arange(len(prof))
    b.barh(y2 + 0.18, [p["user_share"] for p in prof], height=0.34, color="#99F6E4", label="人数占比")
    b.barh(y2 - 0.18, [p["gmv_share"] for p in prof], height=0.34, color=TEAL, label="GMV 占比")
    b.set_yticks(y2)
    b.set_yticklabels([f"客群{p['rank']}" for p in prof], fontsize=9, color=INK)
    b.set_xlabel("占比（%）", fontsize=9, color=SUB)
    b.legend(frameon=False, fontsize=8, loc="upper right")

    card(ax, 9.85, 0.35, 5.9, 3.95, "客群均值与运营动作")
    c = sub_axes(fig, 10.15, 0.65, 5.3, 2.55)
    c.axis("off")
    rows = [[f"客群{p['rank']}", f"{p['users']:,}", f"{p['avg_r']}",
             f"{p['avg_f']}", f"¥{p['avg_m']:,.0f}"] for p in prof]
    t = c.table(cellText=rows, colLabels=["客群", "人数", "R天", "F单", "M元"],
                cellLoc="left", colLoc="left", bbox=[0, 0.50, 1, 0.46])
    t.auto_set_font_size(False)
    t.set_fontsize(8)
    for (rr, _), cell in t.get_celld().items():
        cell.set_edgecolor(LINE)
        cell.set_linewidth(0.7)
        cell.set_facecolor("#EFF6FF" if rr == 0 else WHITE)
        cell.set_text_props(color=NAVY if rr == 0 else INK,
                            fontweight="bold" if rr == 0 else "normal")
    c.text(0, 0.18,
           f"核心客群 {prof[0]['user_share']}% 人贡献 {prof[0]['gmv_share']}% GMV。\n"
           "权益按 RFM / 聚类分层配置；会员等级、性别、年龄\n"
           "客单价极差均不足 9%，不适合作为分层依据。",
           transform=c.transAxes, fontsize=8.5, color=SUB, linespacing=1.5)

    fig.savefig(BOARD / "p3_customer.png", dpi=150, facecolor=BG)
    plt.close(fig)


def main() -> None:
    setup_font()
    m = json.loads((OUT / "metrics.json").read_text(encoding="utf-8"))
    page1(m)
    page2(m)
    page3(m)
    print("看板生成完成：assets/board/p1_overview.png、p2_product_refund.png、p3_customer.png")


if __name__ == "__main__":
    main()
