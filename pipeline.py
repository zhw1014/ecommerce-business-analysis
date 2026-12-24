"""
电商经营分析独立管线
====================
基于阿里云天池公开数据集 E-commerce Transactions 的 6 张 CSV，
完成数据可信度检查、经营总览、收入结构、商品诊断、客户价值分层与对账校验。

运行：python pipeline.py
产出：output/metrics.json、output/charts/*.png、output/customer_segments.csv
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "output"
CHARTS = OUT / "charts"
OUT.mkdir(exist_ok=True)
CHARTS.mkdir(exist_ok=True)

# 成交状态：已付款且未退回；退款单独统计
DEAL_STATES = ["已完成", "已收货", "已发货", "已付款"]
REFUND_STATE = "已退款"
REF_DATE = pd.Timestamp("2026-03-06")
WINDOW_DAYS = 180

BLUE = "#2563EB"
TEAL = "#0D9488"
ORANGE = "#EA580C"
RED = "#DC2626"
GRAY = "#64748B"
LIGHT = "#E2E8F0"


def setup_chinese_font() -> None:
    """优先使用系统自带中文字体，缺失时回退英文标签。"""
    available = {f.name for f in fm.fontManager.ttflist}
    for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "PingFang SC"):
        if name in available:
            plt.rcParams["font.sans-serif"] = [name]
            plt.rcParams["axes.unicode_minus"] = False
            return
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False


def save_fig(fig, name: str) -> None:
    fig.tight_layout()
    fig.savefig(CHARTS / name, dpi=140, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def load_tables() -> dict[str, pd.DataFrame]:
    return {
        "orders": pd.read_csv(DATA / "fact_orders.csv"),
        "users": pd.read_csv(DATA / "dim_users.csv"),
        "products": pd.read_csv(DATA / "dim_products.csv"),
        "features": pd.read_csv(DATA / "dim_product_features.csv"),
        "behaviors": pd.read_csv(DATA / "user_behaviors.csv"),
        "user_stats": pd.read_csv(DATA / "user_features.csv"),
    }


def audit_quality(t: dict[str, pd.DataFrame]) -> dict:
    """找出会改变结论口径的数据问题。"""
    o, u, p, b = t["orders"], t["users"], t["products"], t["behaviors"]

    payable = o[o.order_status.isin(DEAL_STATES)]
    gap = payable.total_amount.sum() - payable.actual_payment.sum()
    gap_pct = gap / payable.total_amount.sum() * 100

    pair_counts = b.groupby(["user_id", "product_id"]).behavior_type.nunique()
    multi_label = int((pair_counts > 1).sum())
    single_label = int((pair_counts == 1).sum())

    order_dates = pd.to_datetime(o.order_date)
    behave_dates = pd.to_datetime(b.behavior_time)
    overlap_days = (
        min(order_dates.max(), behave_dates.max()) - max(order_dates.min(), behave_dates.min())
    ).days + 1

    const_cols = [c for c in u.columns if u[c].nunique(dropna=False) <= 1]
    missing = {k: round(float(v.isna().mean().mean() * 100), 2) for k, v in t.items()}

    return {
        "table_rows": {k: len(v) for k, v in t.items()},
        "order_window": [str(order_dates.min().date()), str(order_dates.max().date())],
        "behavior_window": [str(behave_dates.min().date()), str(behave_dates.max().date())],
        "payable_vs_actual_gap": round(float(gap), 2),
        "payable_vs_actual_gap_pct": round(float(gap_pct), 2),
        "behavior_pairs": int(len(pair_counts)),
        "behavior_multi_label_pairs": multi_label,
        "behavior_single_label_pairs": single_label,
        "behavior_multi_label_pct": round(multi_label / len(pair_counts) * 100, 3),
        "aligned_window_days": overlap_days,
        "user_constant_cols": const_cols,
        "missing_pct": missing,
        "orphan_order_users": int((~o.user_id.isin(u.user_id)).sum()),
        "orphan_order_products": int((~o.product_id.isin(p.product_id)).sum()),
    }


def core_metrics(t: dict[str, pd.DataFrame]) -> tuple[dict, pd.DataFrame]:
    o, u = t["orders"], t["users"]
    deal = o[o.order_status.isin(DEAL_STATES)].copy()
    refund = o[o.order_status == REFUND_STATE]
    gmv = deal.actual_payment.sum()
    units = deal.quantity.sum()
    n_orders = len(deal)
    refund_rate = len(refund) / (n_orders + len(refund))

    m = {
        "gmv": round(float(gmv), 2),
        "deal_orders": n_orders,
        "units": int(units),
        "refund_orders": len(refund),
        "refund_rate": round(float(refund_rate * 100), 2),
        "aov": round(float(gmv / n_orders), 2),
        "unit_price": round(float(gmv / units), 2),
        "units_per_order": round(float(units / n_orders), 2),
        "buyers": int(deal.user_id.nunique()),
        "registered_users": len(u),
        "buyer_activation": round(float(deal.user_id.nunique() / len(u) * 100), 2),
        "all_orders": len(o),
    }
    return m, deal


def category_analysis(deal: pd.DataFrame, products: pd.DataFrame) -> dict:
    d = deal.merge(products[["product_id", "category"]], on="product_id", how="left")
    g = d.groupby("category").agg(
        gmv=("actual_payment", "sum"),
        orders=("order_id", "count"),
        units=("quantity", "sum"),
    ).sort_values("gmv", ascending=False)
    g["gmv_share"] = g.gmv / g.gmv.sum() * 100
    g["order_share"] = g.orders / g.orders.sum() * 100
    g["cum_gmv_share"] = g.gmv_share.cumsum()
    g["aov"] = g.gmv / g.orders
    return {
        "count": int(len(g)),
        "top3_share": round(float(g.gmv_share.head(3).sum()), 2),
        "top3_names": list(g.index[:3]),
        "categories_above_80": int((g.cum_gmv_share < 80).sum() + 1),
        "table": [
            {
                "category": k,
                "gmv": round(float(r.gmv), 2),
                "orders": int(r.orders),
                "gmv_share": round(float(r.gmv_share), 2),
                "order_share": round(float(r.order_share), 2),
                "cum_gmv_share": round(float(r.cum_gmv_share), 2),
                "aov": round(float(r.aov), 2),
            }
            for k, r in g.iterrows()
        ],
    }


def product_analysis(o: pd.DataFrame, deal: pd.DataFrame, products: pd.DataFrame) -> dict:
    p = products.copy()
    sold = deal.groupby("product_id").agg(
        units=("quantity", "sum"),
        gmv=("actual_payment", "sum"),
        deal_orders=("order_id", "nunique"),
    )
    refund = o[o.order_status == REFUND_STATE].groupby("product_id").size().rename("refunds")
    p = p.join(sold, on="product_id").join(refund, on="product_id").fillna(
        {"units": 0, "gmv": 0, "deal_orders": 0, "refunds": 0}
    )
    # 商品退款率与大盘同口径：退款单 / (成交单 + 退款单)
    p["refund_rate"] = p.refunds / (p.deal_orders + p.refunds)

    top_units = p.sort_values("units", ascending=False).head(10)
    top_gmv = p.sort_values("gmv", ascending=False).head(10)
    overlap = len(set(top_units.index) & set(top_gmv.index))

    # 价格带：按商品标价分箱
    bins = [0, 600, 1500, 3000, 6000, 1e9]
    labels = ["0-600", "600-1500", "1500-3000", "3000-6000", "6000+"]
    prices = o.merge(products[["product_id", "price"]], on="product_id", how="left")
    prices["band"] = pd.cut(prices.price, bins=bins, labels=labels)
    deal_prices = prices[prices.order_status.isin(DEAL_STATES)]
    refund_prices = prices[prices.order_status == REFUND_STATE]
    band_rows = []
    for lb in labels:
        d = deal_prices[deal_prices.band == lb]
        r = refund_prices[refund_prices.band == lb]
        band_rows.append({
            "band": lb,
            "orders": int(len(d)),
            "order_share": round(len(d) / len(deal_prices) * 100, 2),
            "gmv": round(float(d.actual_payment.sum()), 2),
            "gmv_share": round(float(d.actual_payment.sum() / deal_prices.actual_payment.sum() * 100), 2),
            "refund_orders": int(len(r)),
            "refund_rate": round(len(r) / (len(d) + len(r)) * 100, 2) if len(d) + len(r) else 0.0,
        })

    # 退款排查清单：销量高于均值且退款率高于全站 1.2 倍
    all_refund_rate = len(refund) / (len(deal) + len(refund))
    avg_orders = p[p.deal_orders > 0].deal_orders.mean()
    watch = p[(p.deal_orders >= avg_orders) & (p.refund_rate >= all_refund_rate * 1.2)].copy()
    watch = watch.sort_values("refunds", ascending=False)

    return {
        "top_units": [
            {"product_id": k, "product_name": r.product_name, "category": r.category,
             "price": round(float(r.price), 2), "units": int(r.units), "gmv": round(float(r.gmv), 2)}
            for k, r in top_units.iterrows()
        ],
        "top_gmv": [
            {"product_id": k, "product_name": r.product_name, "category": r.category,
             "price": round(float(r.price), 2), "units": int(r.units), "gmv": round(float(r.gmv), 2)}
            for k, r in top_gmv.iterrows()
        ],
        "top10_overlap": overlap,
        "price_bands": band_rows,
        "watch_count": int(len(watch)),
        "watch_refund_share": round(float(watch.refunds.sum() / len(refund) * 100), 2),
        "watch_max_refunds": int(watch.refunds.max()) if len(watch) else 0,
        "watch_top": [
            {"product_id": k, "product_name": r.product_name, "deal_orders": int(r.deal_orders),
             "refunds": int(r.refunds), "refund_rate": round(float(r.refund_rate * 100), 2)}
            for k, r in watch.head(10).iterrows()
        ],
        "refund_points": [
            {"category": r.category, "units": int(r.units), "deal_orders": int(r.deal_orders),
             "refunds": int(r.refunds), "refund_rate": round(float(r.refund_rate * 100), 2),
             "watch": bool(r.deal_orders >= avg_orders and r.refund_rate >= all_refund_rate * 1.2)}
            for _, r in p[p.refunds > 0].iterrows()
        ],
        "refund_by_category": [
            {"category": k, "refunds": int(v)}
            for k, v in p.groupby("category").refunds.sum().sort_values(ascending=False).items()
        ],
        "products_with_refund": int((p.refunds > 0).sum()),
        "all_product_frame": p,
    }


def repurchase_analysis(deal: pd.DataFrame) -> dict:
    pairs = deal.groupby(["user_id", "product_id"]).size()
    sku_repeat = int((pairs > 1).sum())
    user_sku = deal.groupby("user_id").agg(
        orders=("order_id", "nunique"),
        skus=("product_id", "nunique"),
    )
    user_cat = deal.merge(
        pd.read_csv(DATA / "dim_products.csv")[["product_id", "category"]],
        on="product_id", how="left",
    ).groupby("user_id").agg(cats=("category", "nunique"))
    cat_repeat_rate = float((user_cat.cats < user_sku.skus).mean() * 100)
    return {
        "repeat_sku_pairs": sku_repeat,
        "avg_orders_per_buyer": round(float(user_sku.orders.mean()), 2),
        "avg_sku_per_buyer": round(float(user_sku.skus.mean()), 2),
        "buyers_with_multi_category": round(cat_repeat_rate, 2),
    }


def demographic_analysis(deal: pd.DataFrame, users: pd.DataFrame) -> dict:
    d = deal.merge(users, on="user_id", how="left")

    def spread(col: str, order: list[str] | None = None) -> dict:
        g = d.groupby(col).actual_payment.agg(["mean", "count"])
        if order:
            g = g.reindex([x for x in order if x in g.index])
        lo, hi = float(g["mean"].min()), float(g["mean"].max())
        return {
            "levels": {str(k): {"aov": round(float(v["mean"]), 2), "orders": int(v["count"])}
                       for k, v in g.iterrows()},
            "spread_pct": round((hi / lo - 1) * 100, 2),
        }

    # 55+ 仅 36 单，合并到 45+ 以避免小样本均值失真
    d["age_band"] = pd.cut(d.age, [0, 24, 34, 44, 200],
                           labels=["<=24", "25-34", "35-44", "45+"])
    return {
        "member_level": spread("member_level", ["普通会员", "银牌会员", "金牌会员", "钻石会员"]),
        "gender": spread("gender"),
        "age_band": spread("age_band", ["<=24", "25-34", "35-44", "45+"]),
    }


def rfm_analysis(o: pd.DataFrame, users: pd.DataFrame, deal: pd.DataFrame) -> dict:
    """180 天存量用户 RFM 八分类。"""
    eligible = users[pd.to_datetime(users.registration_date) <= REF_DATE - pd.Timedelta(days=WINDOW_DAYS)]
    # 180 天观察窗 [2025-09-06, 2026-03-05]，参照日为结束日次日 2026-03-06
    start = REF_DATE - pd.Timedelta(days=WINDOW_DAYS + 1)
    d_all = deal[(pd.to_datetime(deal.order_date) >= start) & (pd.to_datetime(deal.order_date) < REF_DATE)]
    d = d_all[d_all.user_id.isin(eligible.user_id)]
    new_orders = len(d_all) - len(d)
    new_gmv = float(d_all.actual_payment.sum() - d.actual_payment.sum())

    recency = d.assign(day=pd.to_datetime(d.order_date)).groupby("user_id").day.max().apply(
        lambda x: (REF_DATE - x).days
    )
    frequency = d.groupby("user_id").order_id.nunique()
    monetary = d.groupby("user_id").actual_payment.sum()

    rfm = pd.DataFrame({"R": recency, "F": frequency, "M": monetary}).fillna(0)
    rfm = rfm.reindex(eligible.user_id).fillna({"R": WINDOW_DAYS, "F": 0, "M": 0})

    # R 越小越好，用反向分位；F/M 越大越好。分位阈值固化到分箱边界
    r_hi = rfm["R"].quantile(0.50)
    f_hi = rfm["F"].quantile(0.60)
    m_hi = rfm["M"].quantile(0.60)
    rfm["R级"] = np.where(rfm["R"] <= r_hi, 2, 1)
    rfm["F级"] = np.where(rfm["F"] >= f_hi, 2, 1)
    rfm["M级"] = np.where(rfm["M"] >= m_hi, 2, 1)

    def tag(r):
        code = f"R{int(r['R级'])}F{int(r['F级'])}M{int(r['M级'])}"
        mapping = {
            "R2F2M2": "高价值核心",
            "R1F2M2": "高额待召回",
            "R2F1M2": "高额低频",
            "R2F2M1": "高频低额",
            "R2F1M1": "新客潜力",
            "R1F2M1": "频次尚可待激活",
            "R1F1M2": "大额沉睡",
            "R1F1M1": "低价值流失",
        }
        return code, mapping[code]

    rfm[["RFM编码", "客群标签"]] = rfm.apply(lambda r: pd.Series(tag(r)), axis=1)
    total_gmv = rfm["M"].sum()
    grp = rfm.groupby("客群标签").agg(
        users=("M", "size"),
        gmv=("M", "sum"),
        avg_m=("M", "mean"),
        avg_r=("R", "mean"),
        avg_f=("F", "mean"),
    ).sort_values("gmv", ascending=False)
    grp["user_share"] = grp.users / grp.users.sum() * 100
    grp["gmv_share"] = grp.gmv / total_gmv * 100

    important = grp[grp.index.isin(["高价值核心", "高额待召回", "高额低频", "高频低额"])]
    return {
        "eligible_users": int(len(eligible)),
        "window": [str(start.date()), str(REF_DATE.date())],
        "window_orders": int(len(d)),
        "window_gmv": round(float(total_gmv), 2),
        "new_user_orders": int(new_orders),
        "new_user_gmv": round(new_gmv, 2),
        "thresholds": {"R": round(float(r_hi), 2), "F": round(float(f_hi), 2), "M": round(float(m_hi), 2)},
        "important_user_share": round(float(important.users.sum() / len(rfm) * 100), 2),
        "important_gmv_share": round(float(important.gmv.sum() / total_gmv * 100), 2),
        "groups": [
            {"label": k, "users": int(r.users), "gmv": round(float(r.gmv), 2),
             "user_share": round(float(r.user_share), 2), "gmv_share": round(float(r.gmv_share), 2),
             "avg_m": round(float(r.avg_m), 2), "avg_r": round(float(r.avg_r), 1),
             "avg_f": round(float(r.avg_f), 2)}
            for k, r in grp.iterrows()
        ],
        "frame": rfm,
    }


def kmeans_analysis(rfm: pd.DataFrame) -> dict:
    """在 RFM 连续值上做标准化聚类，轮廓系数选 k。"""
    X = np.column_stack([np.log1p(rfm["R"].values), rfm["F"].values, np.log1p(rfm["M"].values)])
    X = StandardScaler().fit_transform(X)
    rng = np.random.default_rng(42)
    sample = rng.choice(len(X), size=min(2000, len(X)), replace=False)

    selection = []
    for k in range(2, 9):
        km = KMeans(n_clusters=k, random_state=42, n_init=20).fit(X)
        selection.append({
            "k": k,
            "inertia": round(float(km.inertia_), 1),
            "silhouette": round(float(silhouette_score(X[sample], km.labels_[sample])), 4),
        })
    best_k = max(selection, key=lambda x: x["silhouette"])["k"]
    km = KMeans(n_clusters=best_k, random_state=42, n_init=20).fit(X)
    rfm = rfm.copy()
    rfm["cluster"] = km.labels_

    prof = rfm.groupby("cluster").agg(
        users=("M", "size"),
        gmv=("M", "sum"),
        avg_r=("R", "mean"),
        avg_f=("F", "mean"),
        avg_m=("M", "mean"),
    ).sort_values("avg_m", ascending=False).reset_index()
    prof["user_share"] = prof.users / prof.users.sum() * 100
    prof["gmv_share"] = prof.gmv / prof.gmv.sum() * 100
    # 按贡献重新编号，1 为最高价值
    rank = {int(old): i + 1 for i, old in enumerate(prof.cluster)}
    rfm["cluster_rank"] = rfm.cluster.map(rank)
    prof["cluster_rank"] = prof.cluster.map(rank)

    rfm[["R", "F", "M", "RFM编码", "客群标签", "cluster_rank"]].to_csv(
        OUT / "customer_segments.csv", encoding="utf-8-sig"
    )
    return {
        "best_k": int(best_k),
        "selection": selection,
        "profiles": [
            {"rank": int(r.cluster_rank), "users": int(r.users),
             "user_share": round(float(r.user_share), 2), "gmv": round(float(r.gmv), 2),
             "gmv_share": round(float(r.gmv_share), 2), "avg_r": round(float(r.avg_r), 1),
             "avg_f": round(float(r.avg_f), 2), "avg_m": round(float(r.avg_m), 2)}
            for _, r in prof.iterrows()
        ],
    }


ACTION_ORDER = ["浏览", "点击", "收藏", "加购"]


def behavior_analysis(behaviors: pd.DataFrame) -> dict:
    """行为漏斗：同一 user×product 组合内的并列覆盖 vs 严格时间序贯。"""
    b = behaviors.assign(t=pd.to_datetime(behaviors.behavior_time))
    piv = b.groupby(["user_id", "product_id", "behavior_type"]).t.min().unstack("behavior_type")
    piv = piv.reindex(columns=ACTION_ORDER)
    browse = piv["浏览"].notna()
    n_browse = int(browse.sum())

    # 并列：组合内出现过该行为即可，不看先后
    parallel = {a: int(piv[a].notna().sum()) for a in ACTION_ORDER}
    # 序贯：要求前置行为全部出现，且时间严格递增
    seq = {"浏览": browse}
    seq["点击"] = seq["浏览"] & piv["点击"].notna() & (piv["浏览"] < piv["点击"])
    seq["收藏"] = seq["点击"] & piv["收藏"].notna() & (piv["点击"] < piv["收藏"])
    seq["加购"] = seq["收藏"] & piv["加购"].notna() & (piv["收藏"] < piv["加购"])

    notes = {"浏览": "全部组合，作分母", "点击": "浏览后又点击",
             "收藏": "浏览→点击→收藏", "加购": "四步全部走完"}
    steps = [
        {"order": i + 1, "action": a,
         "parallel_pairs": parallel[a],
         "parallel_share": round(parallel[a] / n_browse * 100, 2),
         "seq_pairs": int(seq[a].sum()),
         "seq_share": round(int(seq[a].sum()) / n_browse * 100, 2),
         "note": notes[a]}
        for i, a in enumerate(ACTION_ORDER)
    ]
    return {
        "pairs": int(piv.shape[0]),
        "browse_pairs": n_browse,
        "multi_action_pairs": int((piv.notna().sum(axis=1) > 1).sum()),
        "seq_complete": int(seq["加购"].sum()),
        "steps": steps,
    }


def reconcile(t: dict, deal: pd.DataFrame, core: dict, cat: dict, prod: dict, rfm: dict, km: dict) -> list[dict]:
    o, u, b = t["orders"], t["users"], t["behaviors"]
    checks = []

    def add(name, ok, detail):
        checks.append({"name": name, "passed": bool(ok), "detail": detail})

    c_gmv = sum(x["gmv"] for x in cat["table"])
    add("品类 GMV 合计 = 大盘 GMV", abs(c_gmv - core["gmv"]) < 0.05, f"{c_gmv:,.2f} vs {core['gmv']:,.2f}")
    c_orders = sum(x["orders"] for x in cat["table"])
    add("品类订单合计 = 成交订单", c_orders == core["deal_orders"], f"{c_orders} vs {core['deal_orders']}")
    p = prod["all_product_frame"]
    add("商品退款数合计 = 退款单", int(p.refunds.sum()) == core["refund_orders"],
        f"{int(p.refunds.sum())} vs {core['refund_orders']}")
    band_orders = sum(x["orders"] for x in prod["price_bands"])
    add("价格带订单合计 = 成交订单", band_orders == core["deal_orders"], f"{band_orders} vs {core['deal_orders']}")
    band_ref = sum(x["refund_orders"] for x in prod["price_bands"])
    add("价格带退款合计 = 退款单", band_ref == core["refund_orders"], f"{band_ref} vs {core['refund_orders']}")
    add("RFM 存量 + 新客 GMV = 大盘 GMV",
        abs(rfm["window_gmv"] + rfm["new_user_gmv"] - core["gmv"]) < 0.05,
        f"{rfm['window_gmv']:,.2f} + {rfm['new_user_gmv']:,.2f} = {core['gmv']:,.2f}")
    add("RFM 存量 + 新客订单 = 成交订单",
        rfm["window_orders"] + rfm["new_user_orders"] == core["deal_orders"],
        f"{rfm['window_orders']} + {rfm['new_user_orders']} = {core['deal_orders']}")
    add("聚类用户数 = RFM 存量用户", sum(x["users"] for x in km["profiles"]) == rfm["eligible_users"],
        f"{sum(x['users'] for x in km['profiles'])} vs {rfm['eligible_users']}")
    return checks


def make_charts(cat: dict, prod: dict, rfm: dict, km: dict) -> None:
    setup_chinese_font()
    p = prod["all_product_frame"]

    # 1. 品类 GMV 与订单占比
    tab = cat["table"][:10]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    x = np.arange(len(tab))
    ax.bar(x - 0.2, [r["gmv_share"] for r in tab], 0.4, color=BLUE, label="GMV 占比 %")
    ax.bar(x + 0.2, [r["order_share"] for r in tab], 0.4, color=TEAL, label="订单占比 %")
    ax.set_xticks(x)
    ax.set_xticklabels([r["category"] for r in tab], rotation=30, ha="right", fontsize=9)
    ax.set_ylabel("占比 (%)")
    ax.set_title("品类收入贡献与订单投入对比（TOP10）", fontsize=12, weight="bold")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    save_fig(fig, "01_category_mix.png")

    # 2. 价格带结构
    bands = prod["price_bands"]
    fig, ax = plt.subplots(figsize=(9, 4.4))
    x = np.arange(len(bands))
    ax.bar(x - 0.2, [r["order_share"] for r in bands], 0.4, color=TEAL, label="订单占比 %")
    ax.bar(x + 0.2, [r["gmv_share"] for r in bands], 0.4, color=BLUE, label="GMV 占比 %")
    ax2 = ax.twinx()
    ax2.plot(x, [r["refund_rate"] for r in bands], color=ORANGE, marker="o", lw=2, label="退款率 %")
    ax2.set_ylabel("退款率 (%)", color=ORANGE)
    ax.set_xticks(x)
    ax.set_xticklabels([r["band"] for r in bands])
    ax.set_title("价格带：订单、GMV 与退款率", fontsize=12, weight="bold")
    ax.spines[["top"]].set_visible(False)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, frameon=False, loc="upper left")
    save_fig(fig, "02_price_bands.png")

    # 3. 商品退款关注矩阵
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    avg_o = p[p.deal_orders > 0].deal_orders.mean()
    rate_all = p.refunds.sum() / (p.deal_orders.sum() + p.refunds.sum())
    col = np.where((p.deal_orders >= avg_o) & (p.refund_rate >= rate_all * 1.2), RED, GRAY)
    ax.scatter(p.deal_orders, p.refund_rate * 100, s=18, c=col, alpha=0.65)
    ax.axvline(avg_o, color=BLUE, ls="--", lw=1)
    ax.axhline(rate_all * 120, color=BLUE, ls="--", lw=1)
    ax.set_xlabel("累计成交订单（单）")
    ax.set_ylabel("退款率 (%)")
    ax.set_title("商品销量 × 退款率分布（红点为优先排查区）", fontsize=12, weight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    save_fig(fig, "03_refund_matrix.png")

    # 4. RFM 八类占比
    g = rfm["groups"]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    y = np.arange(len(g))
    ax.barh(y - 0.2, [r["user_share"] for r in g], 0.4, color=TEAL, label="人数占比 %")
    ax.barh(y + 0.2, [r["gmv_share"] for r in g], 0.4, color=BLUE, label="GMV 占比 %")
    ax.set_yticks(y)
    ax.set_yticklabels([r["label"] for r in g], fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel("占比 (%)")
    ax.set_title("RFM 客群：人数占比 vs 收入占比", fontsize=12, weight="bold")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    save_fig(fig, "04_rfm_share.png")

    # 5. k 选择
    sel = km["selection"]
    fig, ax = plt.subplots(figsize=(8, 4))
    ks = [r["k"] for r in sel]
    ax.plot(ks, [r["silhouette"] for r in sel], marker="o", color=ORANGE, lw=2)
    ax.axvline(km["best_k"], color=BLUE, ls="--", label=f"选定 k = {km['best_k']}")
    ax.set_xlabel("簇数 k")
    ax.set_ylabel("轮廓系数")
    ax.set_xticks(ks)
    ax.set_title("聚类簇数选择", fontsize=12, weight="bold")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    save_fig(fig, "05_kmeans_select.png")

    # 6. 聚类画像
    prof = km["profiles"]
    fig, axes = plt.subplots(1, 3, figsize=(10, 3.6))
    for ax, key, title in zip(axes, ["avg_r", "avg_f", "avg_m"], ["平均 R（天）", "平均 F（单）", "平均 M（元）"]):
        vals = [r[key] for r in prof]
        bars = ax.bar([f"客群{r['rank']}" for r in prof], vals,
                      color=[BLUE, TEAL, ORANGE, GRAY, "#7C3AED"][:len(prof)])
        ax.set_title(title, fontsize=10)
        ax.spines[["top", "right"]].set_visible(False)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v, f"{v:,.0f}", ha="center", va="bottom", fontsize=8)
    fig.suptitle("K-means 客群 RFM 均值画像", fontsize=12, weight="bold")
    save_fig(fig, "06_cluster_profile.png")


def main() -> None:
    t = load_tables()
    quality = audit_quality(t)
    core, deal = core_metrics(t)
    cat = category_analysis(deal, t["products"])
    prod = product_analysis(t["orders"], deal, t["products"])
    rep = repurchase_analysis(deal)
    demo = demographic_analysis(deal, t["users"])
    rfm = rfm_analysis(t["orders"], t["users"], deal)
    km = kmeans_analysis(rfm["frame"])
    behavior = behavior_analysis(t["behaviors"])
    checks = reconcile(t, deal, core, cat, prod, rfm, km)
    make_charts(cat, prod, rfm, km)

    payload = {
        "quality": quality,
        "core": core,
        "category": cat,
        "product": {k: v for k, v in prod.items() if k != "all_product_frame"},
        "repurchase": rep,
        "demographic": demo,
        "rfm": {k: v for k, v in rfm.items() if k != "frame"},
        "kmeans": km,
        "behavior": behavior,
        "checks": checks,
    }
    (OUT / "metrics.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"GMV {core['gmv']:,.2f} | 成交 {core['deal_orders']} 单 | 退款率 {core['refund_rate']}%")
    print(f"品类 {cat['count']} 个，TOP3 {cat['top3_share']}% | 双榜重合 {prod['top10_overlap']} 个")
    print(f"RFM 重点客群 {rfm['important_user_share']}% 人贡献 {rfm['important_gmv_share']}% GMV")
    print(f"行为组合 {behavior['pairs']:,} 个，严格四步走完 {behavior['seq_complete']} 个")
    print(f"K-means 最优 k={km['best_k']}，图表 6 张，校验 {sum(c['passed'] for c in checks)}/{len(checks)} 通过")
    failed = [c["name"] for c in checks if not c["passed"]]
    if failed:
        raise AssertionError("对账未通过：" + ", ".join(failed))


if __name__ == "__main__":
    main()
