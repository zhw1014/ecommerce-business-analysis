"""三页经营看板（Power BI 风格）生成器。

读取 pipeline.py 产出的 output/metrics.json，按主流商业 BI 的视觉规范渲染
三页 16:9 看板，输出到 assets/powerbi/：
  p1_overview.png   大盘概览
  p2_refund.png     退款结构
  p3_rfm.png        RFM 客户分层

运行：python dashboard_pbi.py
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
from matplotlib import cm
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
PBI = ROOT / "assets" / "powerbi"
PBI.mkdir(parents=True, exist_ok=True)

# Power BI 默认主题色与画布灰阶
BG = "#F3F2F1"
CARD = "#FFFFFF"
EDGE = "#E6E4E2"
INK = "#252423"
SUB = "#605E5C"
MUTED = "#8A8886"
GRID = "#EDEBE9"
BLUE = "#118DFF"
DEEP = "#12239E"
PURPLE = "#6B007B"
ORANGE = "#E66C37"
PALE = "#A9D3FF"
RED = "#D64550"

IMPORTANT = {"高价值核心", "高额待召回", "高额低频", "高频低额"}


def setup_font() -> None:
    available = {f.name for f in fm.fontManager.ttflist}
    for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "PingFang SC"):
        if name in available:
            plt.rcParams["font.sans-serif"] = [name]
            plt.rcParams["axes.unicode_minus"] = False
            return
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False


def band_label(band: str) -> str:
    if band.endswith("+"):
        return band[:-1] + " 以上"
    return band.replace("-", "–")


def short_name(name: str) -> str:
    return name.split("商品")[0][:8]


def base_page(title: str, subtitle: str, page_no: str):
    fig = plt.figure(figsize=(16, 9), facecolor=BG)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 9)
    ax.axis("off")
    ax.text(0.55, 8.58, title, fontsize=20, fontweight="bold", color=INK, va="center")
    ax.text(0.55, 8.20, subtitle, fontsize=9, color=SUB, va="center")
    ax.text(15.45, 8.58, f"{page_no} / 3", fontsize=10, color=MUTED, va="center", ha="right")
    ax.text(15.45, 0.16, "数据来源：阿里云天池 E-commerce Transactions",
            fontsize=7.5, color=MUTED, va="center", ha="right")
    return fig, ax


def card(ax, x: float, y: float, w: float, h: float, title: str | None = None,
         sub: str | None = None) -> None:
    ax.add_patch(FancyBboxPatch((x + 0.02, y - 0.05), w, h,
                                boxstyle="round,pad=0,rounding_size=0.10",
                                facecolor="#000000", alpha=0.05, edgecolor="none", zorder=1))
    ax.add_patch(FancyBboxPatch((x, y), w, h,
                                boxstyle="round,pad=0,rounding_size=0.10",
                                facecolor=CARD, edgecolor=EDGE, linewidth=0.9, zorder=2))
    if title:
        ax.text(x + 0.30, y + h - 0.30, title, fontsize=11.5, fontweight="bold",
                color=INK, va="center", zorder=5)
    if sub:
        ax.text(x + 0.30, y + h - 0.60, sub, fontsize=8.4, color=MUTED, va="center", zorder=5)


def kpi(ax, x: float, y: float, w: float, h: float, label: str, value: str,
        note: str, accent: str) -> None:
    card(ax, x, y, w, h)
    ax.add_patch(Circle((x + 0.44, y + h - 0.44), 0.06, facecolor=accent,
                        edgecolor="none", zorder=5))
    ax.text(x + 0.60, y + h - 0.44, label, fontsize=10.5, color=SUB, va="center", zorder=5)
    ax.text(x + 0.30, y + h - 1.08, value, fontsize=24, fontweight="bold",
            color=INK, va="center", zorder=5)
    ax.text(x + 0.30, y + 0.32, note, fontsize=8.2, color=MUTED, va="center", zorder=5)


def sub_axes(fig, x: float, y: float, w: float, h: float):
    return fig.add_axes([x / 16, y / 9, w / 16, h / 9])


def style_ax(ax, grid_axis: str = "y") -> None:
    ax.set_facecolor("none")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#D2D0CE")
    ax.spines["bottom"].set_color("#D2D0CE")
    ax.tick_params(colors=SUB, labelsize=8.2, length=0, pad=3)
    if grid_axis:
        ax.grid(axis=grid_axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def twin_style(ax, color: str) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_color("#D2D0CE")
    ax.tick_params(colors=color, labelsize=8.0, length=0, pad=3)


def page1(m: dict) -> None:
    c = m["core"]
    cat = m["category"]["table"]
    prod = m["product"]
    fig, ax = base_page(
        "电商经营分析看板 · 大盘概览",
        f"观察窗 {m['quality']['order_window'][0]} ~ {m['quality']['order_window'][1]} ｜ "
        f"成交口径：已完成 / 已收货 / 已发货 / 已付款 ｜ "
        f"成交 {c['deal_orders']:,} 单 · GMV ¥{c['gmv']:,.2f}",
        "1",
    )

    kpis = [
        ("成交 GMV", f"¥{c['gmv']:,.0f}", f"实付口径 · {c['gmv'] / 1e4:,.2f} 万元", BLUE),
        ("成交单量", f"{c['deal_orders']:,} 单", f"销量 {c['units']:,} 件 · 件单比 {c['units_per_order']}", DEEP),
        ("客单价", f"¥{c['aov']:,.2f}", f"件单价 ¥{c['unit_price']:,.2f}", PURPLE),
        ("退款率", f"{c['refund_rate']}%", f"退款 {c['refund_orders']} 单 ÷（成交 + 退款）", ORANGE),
    ]
    for i, (label, value, note, accent) in enumerate(kpis):
        kpi(ax, 0.55 + i * 3.75, 5.95, 3.55, 1.95, label, value, note, accent)

    # 左：品类销售额帕累托
    card(ax, 0.55, 0.45, 8.55, 5.15,
         f"品类销售额帕累托：前 3 类占 {m['category']['top3_share']}%",
         "柱 = 各品类成交额（万元） ｜ 折线 = 累计占比（%） ｜ 15 个品类")
    a = sub_axes(fig, 1.55, 1.15, 7.20, 3.68)
    style_ax(a)
    x = np.arange(len(cat))
    gmv_w = [r["gmv"] / 1e4 for r in cat]
    cum = [r["cum_gmv_share"] for r in cat]
    colors = [DEEP if i < 3 else PALE for i in range(len(cat))]
    a.bar(x, gmv_w, width=0.62, color=colors, zorder=3)
    a.set_xticks(x)
    a.set_xticklabels([r["category"] for r in cat], rotation=42, ha="right",
                      fontsize=8.2, color=INK)
    a.set_ylabel("成交额（万元）", fontsize=8.6, color=SUB)
    a.set_ylim(0, 920)
    a2 = a.twinx()
    a2.plot(x, cum, color=ORANGE, lw=2.0, marker="o", ms=4.2, zorder=4)
    a2.set_ylim(0, 105)
    a2.set_yticks([0, 20, 40, 60, 80, 100])
    a2.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    twin_style(a2, ORANGE)
    a2.annotate(f"前 3 类 {m['category']['top3_share']}%", xy=(2, cum[2]),
                xytext=(3.3, cum[2] - 17), fontsize=8.5, color=ORANGE, fontweight="bold",
                arrowprops=dict(arrowstyle="-", color=ORANGE, lw=0.9))

    # 右：销量 / 销售额 TOP10
    def top_panel(y: float, h: float, title: str, sub: str, rows: list[dict],
                  key: str, scale: float, fmt: str, color: str) -> None:
        card(ax, 9.30, y, 6.05, h, title, sub)
        b = sub_axes(fig, 11.95, y + 0.24, 3.22, h - 0.96)
        style_ax(b, grid_axis="x")
        vals = [r[key] / scale for r in rows][::-1]
        labels = [short_name(r["product_name"]) for r in rows][::-1]
        yy = np.arange(len(vals))
        b.barh(yy, vals, height=0.62, color=color, zorder=3)
        b.set_yticks(yy)
        b.set_yticklabels(labels, fontsize=6.7, color=INK)
        b.set_xlim(0, max(vals) * 1.30)
        b.tick_params(axis="x", labelsize=6.6, pad=1)
        for y_, v in zip(yy, vals):
            b.text(v + max(vals) * 0.025, y_, fmt.format(v), va="center",
                   fontsize=7.2, color=INK)

    top_panel(3.05, 2.55, "销售数量前 10 名商品", "仅显示前 10 名（按成交件数降序，单位：件）",
              prod["top_units"], "units", 1, "{:,.0f}", BLUE)
    top_panel(0.45, 2.45, "销售金额前 10 名商品", "仅显示前 10 名（按成交金额降序，单位：万元）",
              prod["top_gmv"], "gmv", 1e4, "{:,.1f}", DEEP)

    fig.savefig(PBI / "p1_overview.png", dpi=160, facecolor=BG)
    plt.close(fig)


def page2(m: dict) -> None:
    c = m["core"]
    prod = m["product"]
    bands = prod["price_bands"]
    fig, ax = base_page(
        "退款结构 · 价格带与商品退款分布",
        f"口径：成交 {c['deal_orders']:,} 单 / 退款 {c['refund_orders']} 单 / 退款率 {c['refund_rate']}%；"
        "退款率 = 退款单 ÷（成交单 + 退款单）",
        "2",
    )
    bl = [band_label(x["band"]) for x in bands]
    x = np.arange(len(bands))

    # 左上：成交单量 + 单量占比
    card(ax, 0.55, 4.70, 7.35, 3.18, "成交单量与价格带单量占比",
         "柱 = 成交单量（单，左轴） ｜ 折线 = 单量占比（%，右轴）")
    a = sub_axes(fig, 1.30, 5.02, 5.70, 2.14)
    style_ax(a)
    orders = [b_["orders"] for b_ in bands]
    share = [b_["order_share"] for b_ in bands]
    a.bar(x, orders, width=0.56, color=BLUE, zorder=3)
    a.set_xticks(x)
    a.set_xticklabels(bl, fontsize=8.2, color=INK)
    a.set_ylim(0, 5900)
    a.set_ylabel("成交单量（单）", fontsize=8.4, color=SUB)
    a2 = a.twinx()
    a2.plot(x, share, color=ORANGE, marker="o", ms=4.2, lw=2, zorder=4)
    for xi, v in zip(x, share):
        a2.text(xi, v + 2.6, f"{v}%", ha="center", va="bottom", fontsize=8,
                color=ORANGE, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.88))
    a2.set_ylim(0, 48)
    twin_style(a2, ORANGE)

    # 右上：退款单量 + 退款率
    card(ax, 8.10, 4.70, 7.25, 3.18, "退款率与退款单量",
         f"柱 = 退款单量（单，左轴） ｜ 折线 = 退款率（%，右轴） ｜ 虚线 = 全站 {c['refund_rate']}%")
    b = sub_axes(fig, 8.90, 5.02, 5.55, 2.14)
    style_ax(b)
    refunds = [x_["refund_orders"] for x_ in bands]
    rate = [x_["refund_rate"] for x_ in bands]
    bars = b.bar(x, refunds, width=0.56, color=ORANGE, zorder=3)
    for rc, v in zip(bars, refunds):
        b.text(rc.get_x() + rc.get_width() / 2, v + 4, f"{v}",
               ha="center", va="bottom", fontsize=8, color=INK)
    b.set_xticks(x)
    b.set_xticklabels(bl, fontsize=8.2, color=INK)
    b.set_ylim(0, 268)
    b.set_ylabel("退款单量（单）", fontsize=8.4, color=SUB)
    b2 = b.twinx()
    b2.axhline(c["refund_rate"], color=MUTED, ls="--", lw=1.0, zorder=2)
    b2.plot(x, rate, color=DEEP, marker="o", ms=4.2, lw=2, zorder=4)
    for xi, v in zip(x, rate):
        b2.text(xi, v + 0.30, f"{v}%", ha="center", va="bottom", fontsize=8,
                color=DEEP, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.88))
    b2.set_ylim(0, 8.2)
    twin_style(b2, DEEP)

    # 左下：退款散点
    card(ax, 0.55, 0.48, 7.35, 4.05, "退款散点图",
         f"X = 累计销量（件） ｜ Y = 退款率 ｜ 橙色 = 销量达标且退款率超全站 1.2 倍（{prod['watch_count']} 个）")
    s = sub_axes(fig, 1.30, 0.98, 5.70, 2.92)
    style_ax(s, grid_axis="both")
    pts = prod["refund_points"]
    xx = [p["units"] for p in pts]
    yy = [p["refund_rate"] for p in pts]
    mask = [p["watch"] for p in pts]
    s.scatter([a_ for a_, m_ in zip(xx, mask) if not m_],
              [b_ for b_, m_ in zip(yy, mask) if not m_],
              s=13, color=BLUE, alpha=0.45, edgecolors="none", zorder=3)
    s.scatter([a_ for a_, m_ in zip(xx, mask) if m_],
              [b_ for b_, m_ in zip(yy, mask) if m_],
              s=16, color=ORANGE, alpha=0.85, edgecolors="none", zorder=4)
    s.axhline(c["refund_rate"], color=MUTED, ls="--", lw=1.0, zorder=2)
    s.set_xlim(0, 62)
    s.set_ylim(0, 72)
    s.set_xlabel("累计销量（件）", fontsize=8.4, color=SUB)
    s.set_ylabel("退款率（%）", fontsize=8.4, color=SUB)
    s.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    s.text(60.6, c["refund_rate"] + 1.6, f"全站 {c['refund_rate']}%",
           ha="right", fontsize=7.5, color=MUTED)

    # 右下：各品类退款单量
    card(ax, 8.10, 0.48, 7.25, 4.05, "各品类退款单量",
         "15 个品类，按退款单量降序 ｜ 深色为前 3 类")
    d = sub_axes(fig, 9.90, 0.95, 5.05, 2.95)
    style_ax(d, grid_axis="x")
    rows = prod["refund_by_category"][::-1]
    yy = np.arange(len(rows))
    vals = [r["refunds"] for r in rows]
    cols = [DEEP if i >= len(rows) - 3 else PALE for i in range(len(rows))]
    d.barh(yy, vals, height=0.62, color=cols, zorder=3)
    d.set_yticks(yy)
    d.set_yticklabels([r["category"] for r in rows], fontsize=8.2, color=INK)
    d.set_xlim(0, 62)
    for y_, v in zip(yy, vals):
        d.text(v + 0.9, y_, str(v), va="center", fontsize=8, color=INK)

    fig.savefig(PBI / "p2_refund.png", dpi=160, facecolor=BG)
    plt.close(fig)


def page3(m: dict) -> None:
    rfm = m["rfm"]
    beh = m["behavior"]
    groups = rfm["groups"]
    fig, ax = base_page(
        "RFM 客户分层 · 谁在贡献 GMV",
        f"180 天观察窗 ｜ 存量用户 {rfm['eligible_users']:,} 人 ｜ "
        f"重点客群 {rfm['important_user_share']}% 的人贡献 {rfm['important_gmv_share']}% GMV ｜ "
        f"行为四步严格走完 {beh['seq_complete']} 组",
        "3",
    )

    # 左上：人数占比 vs GMV 占比
    card(ax, 0.55, 4.70, 7.35, 3.18, "RFM 八类：人数占比 vs GMV 占比",
         f"浅色 = 人数占比 ｜ 深色 = GMV 占比 ｜ 前 4 类为重点客群，"
         f"{sum(g['users'] for g in groups if g['label'] in IMPORTANT):,} 人"
         f"（{rfm['important_user_share']}%）贡献 {rfm['important_gmv_share']}% GMV")
    a = sub_axes(fig, 1.75, 5.00, 5.55, 2.18)
    style_ax(a, grid_axis="x")
    gs = groups[::-1]
    yy = np.arange(len(gs))
    a.barh(yy + 0.18, [g["user_share"] for g in gs], height=0.34, color=PALE, zorder=3)
    a.barh(yy - 0.18, [g["gmv_share"] for g in gs], height=0.34, color=BLUE, zorder=3)
    for y_, g in zip(yy, gs):
        a.text(g["gmv_share"] + 0.7, y_ - 0.18, f"{g['gmv_share']}%",
               va="center", fontsize=7.2, color=DEEP, fontweight="bold")
    a.set_yticks(yy)
    a.set_yticklabels([g["label"] for g in gs], fontsize=8.0, color=INK)
    a.set_xlim(0, 56)
    a.set_xlabel("占比（%）", fontsize=8.2, color=SUB, labelpad=2)

    # 右上：RFM 分层矩阵
    card(ax, 8.10, 4.70, 7.25, 3.18, "RFM 分层矩阵",
         "按 GMV 降序 ｜ 色深 = GMV 占比")
    t = sub_axes(fig, 8.36, 4.86, 6.76, 2.30)
    t.set_xlim(0, 1)
    t.set_ylim(0, 1)
    t.axis("off")
    headers = ["客群", "人数", "人数占比", "GMV（万元）", "GMV 占比", "人均 GMV（元）"]
    widths = [0.215, 0.10, 0.135, 0.16, 0.145, 0.245]
    n = len(groups) + 1
    rh = 1 / n
    max_share = max(g["gmv_share"] for g in groups)
    cx = 0.0
    for h_, w_ in zip(headers, widths):
        t.add_patch(Rectangle((cx, 1 - rh), w_, rh, facecolor="#F3F2F1", edgecolor="none"))
        t.text(cx + w_ / 2, 1 - rh / 2, h_, ha="center", va="center",
               fontsize=7.7, color=SUB, fontweight="bold")
        cx += w_
    t.plot([0, 1], [1 - rh, 1 - rh], color="#D2D0CE", lw=0.8)
    for i, g in enumerate(groups):
        y = 1 - (i + 2) * rh
        vals = [g["label"], f"{g['users']:,}", f"{g['user_share']}%",
                f"{g['gmv'] / 1e4:,.0f}", f"{g['gmv_share']}%", f"{g['avg_m']:,.0f}"]
        cx = 0.0
        for j, (v, w_) in enumerate(zip(vals, widths)):
            ratio = g["gmv_share"] / max_share
            if j == 4:
                fc = cm.Blues(0.12 + 0.72 * ratio)
                tc = "white" if ratio > 0.32 else INK
            else:
                fc = "#FFFFFF" if i % 2 == 0 else "#FAFAFA"
                tc = INK
            t.add_patch(Rectangle((cx, y), w_, rh, facecolor=fc, edgecolor="none"))
            t.text(cx + (0.025 if j == 0 else w_ / 2), y + rh / 2, v,
                   ha="left" if j == 0 else "center", va="center",
                   fontsize=7.8, color=tc,
                   fontweight="bold" if j == 4 else "normal")
            cx += w_
        t.plot([0, 1], [y, y], color=GRID, lw=0.6)

    # 左下：行为漏斗转化表
    card(ax, 0.55, 0.48, 7.35, 4.05, "行为漏斗转化表",
         f"并列 = 组合内出现过该行为 ｜ 序贯 = 浏览→点击→收藏→加购 严格按时间 ｜ 分母 = 浏览组合 {beh['browse_pairs']:,} 个")
    tb = sub_axes(fig, 0.82, 0.86, 6.82, 2.86)
    tb.set_xlim(0, 1)
    tb.set_ylim(0, 1)
    tb.axis("off")
    headers = ["顺序", "行为", "并列组合数", "并列占比", "序贯组合数", "序贯占比", "说明"]
    widths = [0.075, 0.085, 0.145, 0.125, 0.145, 0.125, 0.30]
    steps = beh["steps"]
    rh = 1 / (len(steps) + 1)
    cx = 0.0
    for h_, w_ in zip(headers, widths):
        tb.add_patch(Rectangle((cx, 1 - rh), w_, rh, facecolor="#EFF6FF", edgecolor="none"))
        tb.text(cx + w_ / 2, 1 - rh / 2, h_, ha="center", va="center",
                fontsize=8.0, color=SUB, fontweight="bold")
        cx += w_
    tb.plot([0, 1], [1 - rh, 1 - rh], color="#D2D0CE", lw=0.8)
    for i, st in enumerate(steps):
        y = 1 - (i + 2) * rh
        vals = [str(st["order"]), st["action"], f"{st['parallel_pairs']:,}",
                f"{st['parallel_share']:.2f}%", f"{st['seq_pairs']:,}",
                f"{st['seq_share']:.2f}%", st["note"]]
        cx = 0.0
        for j, (v, w_) in enumerate(zip(vals, widths)):
            tb.add_patch(Rectangle((cx, y), w_, rh,
                                   facecolor="#FFFFFF" if i % 2 == 0 else "#FAFAFA",
                                   edgecolor="none"))
            color = INK
            weight = "normal"
            if j in (4, 5) and st["seq_pairs"] == 0:
                color = RED
                weight = "bold"
            tb.text(cx + (0.03 if j == 0 else w_ / 2), y + rh / 2, v,
                    ha="left" if j in (0, 1, 6) else "center", va="center",
                    fontsize=8.2, color=color, fontweight=weight)
            cx += w_
        tb.plot([0, 1], [y, y], color=GRID, lw=0.6)
    ax.text(0.82, 0.65,
            f"结论：并列看四步覆盖过半，严格按时间则四步全走完为 {beh['seq_complete']} 组，"
            "行为数据不支持商品级转化漏斗。",
            fontsize=8.3, color=SUB, zorder=5)

    # 右下：RFM 客群人均 GMV
    hi = next(g for g in groups if g["label"] == "高价值核心")
    lo = next(g for g in groups if g["label"] == "低价值流失")
    card(ax, 8.10, 0.48, 7.25, 4.05, "RFM 客群人均 GMV 对比",
         f"高价值核心 ¥{hi['avg_m']:,.0f} vs 低价值流失 ¥{lo['avg_m']:,.0f}，"
         f"差 {hi['avg_m'] / lo['avg_m']:.1f} 倍 ｜ 深色为重点客群")
    b = sub_axes(fig, 9.85, 0.95, 5.10, 2.92)
    style_ax(b, grid_axis="x")
    gs = sorted(groups, key=lambda g: g["avg_m"])
    vals = [g["avg_m"] for g in gs]
    yy = np.arange(len(gs))
    cols = [BLUE if g["label"] in IMPORTANT else PALE for g in gs]
    b.barh(yy, vals, height=0.62, color=cols, zorder=3)
    b.set_yticks(yy)
    b.set_yticklabels([g["label"] for g in gs], fontsize=8.2, color=INK)
    b.set_xlim(0, max(vals) * 1.24)
    for y_, v in zip(yy, vals):
        b.text(v + max(vals) * 0.02, y_, f"{v:,.0f}", va="center", fontsize=8, color=INK)

    fig.savefig(PBI / "p3_rfm.png", dpi=160, facecolor=BG)
    plt.close(fig)


def main() -> None:
    setup_font()
    m = json.loads((OUT / "metrics.json").read_text(encoding="utf-8"))
    page1(m)
    page2(m)
    page3(m)
    print("Power BI 风格看板生成完成：assets/powerbi/p1_overview.png、p2_refund.png、p3_rfm.png")


if __name__ == "__main__":
    main()
