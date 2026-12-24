"""商业分析报告生成器。

读取 pipeline.py 产出的 output/metrics.json、output/charts/*.png，
以及 dashboard_gen.py 产出的 assets/board/*.png，
生成 output/商业分析报告.html 与 output/action_plan.csv。

运行：python report_gen.py
"""

from __future__ import annotations

import base64
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
CHARTS = OUT / "charts"
BOARD = ROOT / "assets" / "board"


def img_b64(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def figure(path: Path, caption: str) -> str:
    return (
        '<figure class="card"><img src="' + img_b64(path) + '" alt="' + caption + '">'
        '<figcaption>' + caption + '</figcaption></figure>'
    )


def chart(name: str, caption: str) -> str:
    return figure(CHARTS / name, caption)


def table(headers: list[str], rows: list[list[str]]) -> str:
    th = "".join("<th>" + h + "</th>" for h in headers)
    tr = "".join("<tr>" + "".join("<td>" + str(c) + "</td>" for c in r) + "</tr>" for r in rows)
    return '<div class="card table-wrap"><table><thead><tr>' + th + "</tr></thead><tbody>" + tr + "</tbody></table></div>"


def build_action_plan(m: dict) -> list[list[str]]:
    core, prod, rfm, km = m["core"], m["product"], m["rfm"], m["kmeans"]
    bands = {b["band"]: b for b in prod["price_bands"]}
    g = {x["label"]: x for x in rfm["groups"]}

    return [
        ["P0", "重构 600–1500 元价格带的满减梯度",
         f"该带承接 {bands['600-1500']['order_share']}% 订单却只产出 {bands['600-1500']['gmv_share']}% GMV，件单比 {core['units_per_order']} 说明用户本就倾向多件凑单",
         "把满减门槛设在 600–1500 元之间，用二件/三件组合折扣引导向上跨档至 1500–3000 元",
         "该带客单价提升 8%–12%，1500–3000 元档订单占比上升",
         "价格带订单结构、客单价、跨档转化率"],
        ["P0", "6000 元以上高价带单独设售后与品控流程",
         f"6000+ 档退款率 {bands['6000+']['refund_rate']}% 为全站最高，仅 {bands['6000+']['order_share']}% 订单却贡献 {bands['6000+']['gmv_share']}% GMV",
         "发货前加质检、物流签收确认与专属客服跟进，逐单归因退款原因",
         "高价带退款率下降 1 个百分点，约挽回 6 万元 GMV",
         "高价带退款率、退款原因分布、售后响应时长"],
        ["P1", "商品考核改为销量 + 销售额双指标",
         f"销量与销售额 TOP10 仅重合 {prod['top10_overlap']} 个商品，单看销量会把资源全压到低价引流品",
         "引流品按件数与转化考核，利润品按成交额与毛利考核，分开配预算与坑位",
         "高单价利润品曝光占比提升，1500 元以上档 GMV 增加",
         "双榜商品数、各榜 GMV 贡献、毛利额"],
        ["P1", "高退款商品先排查再决策，不直接下架",
         f"{prod['watch_count']} 个商品落入高销量高退款区，涉及 {prod['watch_refund_share']}% 退款单，但单品退款最多 {prod['watch_max_refunds']} 单，属小样本",
         "按品类汇总退款原因，区分描述不符、物流损坏与尺码/参数问题，连续观察两周期再决定是否整改",
         "把退款率压到全站 3.83% 以下，同时避免误杀正常商品",
         "排查清单命中率、整改后退款率、误下架率"],
        ["P1", "对核心与待召回客群分层投放",
         f"RFM 四类重点客群占 {rfm['important_user_share']}% 人数贡献 {rfm['important_gmv_share']}% GMV；其中高价值核心 {g['高价值核心']['user_share']}% 人贡献 {g['高价值核心']['gmv_share']}% GMV，高额待召回平均 {g['高额待召回']['avg_r']} 天未下单",
         "核心客群做权益保活和新品优先触达；待召回客群围绕其历史购买品类做定向召回，不推同款",
         "待召回客群复购率提升，核心客群流失率下降",
         "分层触达转化率、召回率、分层 GMV 贡献"],
        ["P2", "按品类而非同 SKU 设计复购与推荐",
         f"同 SKU 复购仅 {m['repurchase']['repeat_sku_pairs']} 对，人均 {m['repurchase']['avg_orders_per_buyer']} 单对应 {m['repurchase']['avg_sku_per_buyer']} 个不同商品，{m['repurchase']['buyers_with_multi_category']}% 买家跨品类购买",
         "推荐与召回以品类为主线，补充同品类替代 SKU 与关联品类",
         "二次购买间隔缩短，品类内复购提升",
         "品类复购率、推荐点击率、跨品类连带率"],
        ["P2", "重新评估会员等级权益",
         f"会员等级客单价极差仅 {m['demographic']['member_level']['spread_pct']}%，性别 {m['demographic']['gender']['spread_pct']}%，年龄 {m['demographic']['age_band']['spread_pct']}%，均未形成有效价差",
         "停止用会员等级/性别/年龄做差异化定价，改为按 RFM 或聚类客群配置权益",
         "权益投放 ROI 提升，避免在无区分度维度上浪费预算",
         "各权益组客单价、权益核销率、增量 GMV"],
    ]


def build_html(m: dict, actions: list[list[str]]) -> str:
    c, q, cat, prod = m["core"], m["quality"], m["category"], m["product"]
    rfm, km = m["rfm"], m["kmeans"]
    bands = {b["band"]: b for b in prod["price_bands"]}
    g = {x["label"]: x for x in rfm["groups"]}

    parts: list[str] = []
    parts.append("""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>电商经营分析 · 商业分析报告</title>
<style>
:root{--ink:#0f172a;--sub:#475569;--line:#e2e8f0;--blue:#2563eb;--teal:#0d9488;--orange:#ea580c;--bg:#f8fafc}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font-family:"Microsoft YaHei","PingFang SC",-apple-system,sans-serif;line-height:1.65}
.wrap{max-width:1080px;margin:0 auto;padding:36px 24px 80px}
header{background:linear-gradient(135deg,#eff6ff,#e0f2fe 55%,#f0fdfa);color:var(--ink);
border:1px solid #bfdbfe;border-radius:18px;padding:34px 36px;margin-bottom:26px}
header .tag{display:inline-block;background:var(--blue);color:#fff;padding:4px 12px;border-radius:99px;font-size:12px;letter-spacing:.05em}
header h1{margin:12px 0 8px;font-size:28px;letter-spacing:-.02em;color:#1e3a8a}
header p{margin:0;color:#334155;font-size:14px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:14px;margin-bottom:28px}
.kpi{background:#fff;border:1px solid var(--line);border-radius:14px;padding:18px 20px}
.kpi .lbl{font-size:12px;color:var(--sub)}
.kpi .val{font-size:25px;font-weight:700;margin-top:4px;letter-spacing:-.02em}
.kpi .note{font-size:12px;color:var(--sub);margin-top:2px}
h2{font-size:20px;margin:34px 0 14px;padding-left:12px;border-left:4px solid var(--blue)}
h3{font-size:15px;margin:22px 0 8px;color:var(--ink)}
p{margin:8px 0 14px;color:var(--sub);font-size:14px}
b{color:var(--ink)}
.card{background:#fff;border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:14px 0}
figure.card{margin:14px 0}figure img{width:100%;display:block;border-radius:8px}
figcaption{font-size:12px;color:var(--sub);text-align:center;margin-top:8px}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
@media(max-width:760px){.grid2{grid-template-columns:1fr}}
.table-wrap{overflow-x:auto;padding:0}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{padding:10px 12px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}
th{background:#f1f5f9;color:var(--ink);font-weight:600}
tr:last-child td{border-bottom:none}
.pill{display:inline-block;padding:2px 9px;border-radius:99px;font-size:12px;font-weight:600}
.p0{background:#fee2e2;color:#b91c1c}.p1{background:#ffedd5;color:#c2410c}.p2{background:#e0f2fe;color:#0369a1}
.ok{color:#0d9488;font-weight:700}
.lead{background:#eff6ff;border-left:4px solid var(--blue);border-radius:0 12px 12px 0;padding:16px 20px;margin:14px 0}
.lead p{margin:0;color:#1e3a8a;font-size:15px}
ol{margin:8px 0;padding-left:22px;color:var(--sub);font-size:14px}
ol li{margin:8px 0}
footer{margin-top:40px;color:var(--sub);font-size:12px;border-top:1px solid var(--line);padding-top:16px}
</style></head><body><div class="wrap">""")

    parts.append(
        '<header><span class="tag">商业分析</span>'
        '<h1>电商用户与商品经营分析</h1>'
        '<p>6 张业务表、59,000 条记录 · 观察窗 2025-09-06 ~ 2026-03-05</p></header>'
    )
    parts.append('<div class="kpis">')
    for lbl, val, note in [
        ("成交 GMV（实付）", f"¥{c['gmv']:,.0f}", "按 actual_payment 计"),
        ("成交订单 / 销量", f"{c['deal_orders']:,} 单", f"{c['units']:,} 件 · 件单比 {c['units_per_order']}"),
        ("客单价", f"¥{c['aov']:,.2f}", f"件单价 ¥{c['unit_price']:,.2f}"),
        ("退款率", f"{c['refund_rate']}%", f"{c['refund_orders']} 单退款"),
        ("买家激活率", f"{c['buyer_activation']}%", f"{c['buyers']:,} / {c['registered_users']:,} 注册用户"),
    ]:
        parts.append(f'<div class="kpi"><div class="lbl">{lbl}</div><div class="val">{val}</div><div class="note">{note}</div></div>')
    parts.append("</div>")

    parts.append("<h2>一、结论与行动方案</h2>")
    parts.append('<div class="lead"><p>注册用户里 92.1% 下过单，拉新不是眼下的问题。'
                 f"0–1500 元吃掉 {bands['0-600']['order_share'] + bands['600-1500']['order_share']:.1f}% 的订单，"
                 f"只带来 {bands['0-600']['gmv_share'] + bands['600-1500']['gmv_share']:.1f}% 的 GMV；"
                 f"6000 元以上用 {bands['6000+']['order_share']}% 的订单换来 {bands['6000+']['gmv_share']}% 的 GMV，"
                 f"退款率却是全站最高的 {bands['6000+']['refund_rate']}%。</p></div>")

    conclusions = [
        f"0–1500 元承接 {bands['0-600']['order_share'] + bands['600-1500']['order_share']:.1f}% 订单只产出 "
        f"{bands['0-600']['gmv_share'] + bands['600-1500']['gmv_share']:.1f}% GMV。"
        f"{cat['top3_names'][0]}、{cat['top3_names'][1]}、{cat['top3_names'][2]} 拿走 {cat['top3_share']}% GMV，"
        "订单量最大的却是中低价品类。",
        f"6000 元以上退款率 {bands['6000+']['refund_rate']}%，高于全站 {c['refund_rate']}%。"
        f"{prod['watch_count']} 个商品落在高销量高退款区，占全部退款单的 {prod['watch_refund_share']}%，"
        f"但单品最多只有 {prod['watch_max_refunds']} 单退款，只能拿来排查，不能直接下架。",
        f"销量 TOP10 和销售额 TOP10 只重合 {prod['top10_overlap']} 个商品。只按销量考核，"
        "流量和坑位会全给低价引流品，高单价利润品拿不到曝光。",
        f"RFM 重点客群 {rfm['important_user_share']}% 的人贡献 {rfm['important_gmv_share']}% GMV；"
        f"K-means 最高价值客群 {km['profiles'][0]['user_share']}% 的人贡献 {km['profiles'][0]['gmv_share']}%。"
        f"同 SKU 复购只有 {m['repurchase']['repeat_sku_pairs']} 对，会员等级、性别、年龄的客单价差距都不到 9%，"
        "拿这几个维度做分层没有依据。",
    ]
    parts.append("<div class='card'><h3>四条关键结论</h3><ol>"
                 + "".join("<li>" + x + "</li>" for x in conclusions) + "</ol></div>")
    parts.append("<h3>行动方案（按优先级）</h3>")
    parts.append(table(["优先级", "动作", "数据依据", "落地方式", "预期影响", "衡量指标"],
                       [[f'<span class="pill {r[0].lower()}">{r[0]}</span>'] + r[1:] for r in actions]))

    parts.append("<h2>二、先确认数据能不能用</h2>")
    parts.append("<div class='grid2'>")
    parts.append(
        "<div class='card'><h3>三个会影响结论的口径问题</h3><ul>"
        f"<li><b>实付 ≠ 应付</b>：成交单上两者相差 ¥{q['payable_vs_actual_gap']:,.0f}（{q['payable_vs_actual_gap_pct']}%），错用 <code>total_amount</code> 会高估 GMV。</li>"
        f"<li><b>行为表不是路径日志</b>：{q['behavior_pairs']:,} 个「用户×商品」组合中 99.91% 只有一个行为标签，带多个标签的只占 {q['behavior_multi_label_pct']}%，还原不了浏览→加购→下单漏斗。</li>"
        f"<li><b>时间窗不齐</b>：订单覆盖 {q['order_window'][0]} ~ {q['order_window'][1]}，行为表只从 {q['behavior_window'][0]} 开始，重合 {q['aligned_window_days']} 天，直接关联会系统性低估行为量。</li>"
        "</ul></div>"
    )
    parts.append(
        "<div class='card'><h3>这次用的口径</h3><ul>"
        "<li>成交状态：已完成 / 已收货 / 已发货 / 已付款；GMV 取实付 <code>actual_payment</code>。</li>"
        "<li>退款率 = 退款单 ÷（成交单 + 退款单），把退款单计入分母，避免低估。</li>"
        f"<li>外键完整：订单中无孤立用户或商品 ID；{len(m['checks'])} 项加总对账全部通过后才输出结论。</li>"
        "</ul></div>"
    )
    parts.append("</div>")

    parts.append("<h2>三、收入从哪来</h2>")
    parts.append("<p>" + f"15 个品类中，{cat['top3_names'][0]}、{cat['top3_names'][1]}、{cat['top3_names'][2]} 合计贡献 <b>{cat['top3_share']}%</b> GMV；"
                 + f"前 {cat['categories_above_80']} 个品类累计才越过 80%。但订单量最大的不是这三个高客单品类，而是食品生鲜等中低价品类。"
                   "收入靠高客单品类，订单量靠中低价品类，用销量分配资源会偏。</p>")
    parts.append(chart("01_category_mix.png", "图 1 · 品类 GMV 占比与订单占比对比"))
    parts.append("<p>" + f"按价格带拆开看更直观：0–1500 元合计吃下 <b>{bands['0-600']['order_share'] + bands['600-1500']['order_share']:.1f}%</b> 的订单，"
                 + f"只换来 <b>{bands['0-600']['gmv_share'] + bands['600-1500']['gmv_share']:.1f}%</b> 的 GMV；"
                 + f"6000 元以上以 {bands['6000+']['order_share']}% 的订单拿走 {bands['6000+']['gmv_share']}% 的 GMV，退款率也最高。"
                   "600–1500 元适合做凑单满减；6000 元以上先压退款，再谈放量。</p>")
    parts.append(chart("02_price_bands.png", "图 2 · 价格带订单、GMV 与退款率"))

    parts.append("<h2>四、钱漏在哪</h2>")
    parts.append("<div class='grid2'>")
    parts.append(
        "<div class='card'><h3>两张榜几乎不重合</h3><p>销量与销售额 TOP10 只重合 <b>"
        + f"{prod['top10_overlap']}"
        + "</b> 个商品。销量榜是低单价引流品，销售额榜是高单价利润品。只按销量考核，利润品会长期缺流量和坑位。</p>"
        + table(["销量 TOP3", "件数", "GMV"], [[x["product_name"], f"{x['units']:,}", f"¥{x['gmv']:,.0f}"] for x in prod["top_units"][:3]])
        + table(["销售额 TOP3", "件数", "GMV"], [[x["product_name"], f"{x['units']:,}", f"¥{x['gmv']:,.0f}"] for x in prod["top_gmv"][:3]])
        + "</div>"
    )
    parts.append(
        "<div class='card'><h3>高退款商品：先排查，不下架</h3><p>按「成交单数 ≥ 均值且退款率 ≥ 全站 1.2 倍」筛出 <b>"
        + f"{prod['watch_count']}"
        + f"</b> 个商品，涉及 <b>{prod['watch_refund_share']}%</b> 的退款单；"
        + f"但单商品退款最多仅 {prod['watch_max_refunds']} 单，样本太小，判不了商品质量。"
          "先按品类汇总退款原因，再看要不要整改。</p>"
        + table(["商品", "成交单", "退款单", "退款率"],
                [[x["product_name"], x["deal_orders"], x["refunds"], f"{x['refund_rate']}%"] for x in prod["watch_top"][:5]])
        + "</div></div>"
    )
    parts.append(chart("03_refund_matrix.png", "图 3 · 商品成交单量 × 退款率分布"))

    parts.append("<h2>五、谁在买</h2>")
    parts.append("<p>" + f"同一 SKU 复购订单对只有 <b>{m['repurchase']['repeat_sku_pairs']}</b> 对，人均 {m['repurchase']['avg_orders_per_buyer']} 单对应 "
                 + f"{m['repurchase']['avg_sku_per_buyer']} 个不同商品，<b>{m['repurchase']['buyers_with_multi_category']}%</b> 的买家跨过多个品类。"
                   "用户复购的是品类，不是同一个 SKU，召回该按品类做。会员等级、性别、年龄也拉不开客单价："
                 + f"极差分别是 {m['demographic']['member_level']['spread_pct']}%、{m['demographic']['gender']['spread_pct']}%、"
                 + f"{m['demographic']['age_band']['spread_pct']}%，不用在这几个维度上花预算。</p>")

    parts.append("<h3>RFM 八分类</h3>")
    parts.append("<p>以 2026-03-06 为参照日，回看 180 天，只保留注册满 180 天的存量用户（"
                 + f"{rfm['eligible_users']:,} 人），用 R 的 P50、F 与 M 的 P60 做分界。"
                 + f"四类重点客群占 <b>{rfm['important_user_share']}%</b> 人数，贡献 <b>{rfm['important_gmv_share']}%</b> GMV；"
                 + f"其中「高价值核心」{g['高价值核心']['user_share']}% 的人贡献 {g['高价值核心']['gmv_share']}%，"
                 + f"「高额待召回」平均 {g['高额待召回']['avg_r']} 天未下单、客均消费 ¥{g['高额待召回']['avg_m']:,.0f}，优先召回这一组。</p>")
    parts.append(chart("04_rfm_share.png", "图 4 · RFM 客群人数占比与 GMV 占比"))
    parts.append(table(["客群", "人数", "人数占比", "GMV", "GMV 占比", "平均 R(天)", "平均 F(单)"],
                       [[x["label"], f"{x['users']:,}", f"{x['user_share']}%", f"¥{x['gmv']:,.0f}",
                         f"{x['gmv_share']}%", x["avg_r"], x["avg_f"]] for x in rfm["groups"]]))

    parts.append("<h3>K-means 客群细分（交叉验证）</h3>")
    parts.append("<p>对 log1p(R)、F、log1p(M) 标准化后做 K-means，轮廓系数选得 k = "
                 + f"<b>{km['best_k']}</b>。最高价值客群 {km['profiles'][0]['user_share']}% 的人贡献 {km['profiles'][0]['gmv_share']}% GMV，"
                   "和 RFM 的结论一致，两套方法都指向同一批高价值用户。</p>")
    parts.append("<div class='grid2'>" + chart("05_kmeans_select.png", "图 5 · 簇数选择")
                 + chart("06_cluster_profile.png", "图 6 · 客群 RFM 均值画像") + "</div>")
    parts.append(table(["客群", "人数", "人数占比", "GMV 占比", "平均 R(天)", "平均 F(单)", "平均 M(元)"],
                       [[f"客群{x['rank']}", f"{x['users']:,}", f"{x['user_share']}%", f"{x['gmv_share']}%",
                         x["avg_r"], x["avg_f"], f"{x['avg_m']:,.0f}"] for x in km["profiles"]]))

    parts.append("<h2>六、对账校验</h2>")
    parts.append("<p>这 8 项恒等式由 <code>pipeline.py</code> 自动断言，有一项不通过就报错，不出报告。</p>")
    parts.append(table(["校验项", "结果", "明细"],
                       [[x["name"], '<span class="ok">通过</span>' if x["passed"] else "未通过", x["detail"]]
                        for x in m["checks"]]))

    parts.append("<h2>附：三页经营看板</h2>")
    parts.append("<p>由 <code>dashboard_gen.py</code> 从同一份 <code>metrics.json</code> 生成，源文件在 <code>assets/board/</code>。</p>")
    for name, caption in [
        ("p1_overview.png", "看板 1/3 · 经营总览"),
        ("p2_product_refund.png", "看板 2/3 · 商品与退款"),
        ("p3_customer.png", "看板 3/3 · 客群分层"),
    ]:
        parts.append(figure(BOARD / name, caption))

    parts.append("<footer>数据来源：阿里云天池公开数据集 E-commerce Transactions</footer>")
    parts.append("</div></body></html>")
    return "".join(parts)


def main() -> None:
    m = json.loads((OUT / "metrics.json").read_text(encoding="utf-8"))
    actions = build_action_plan(m)

    with (OUT / "action_plan.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["优先级", "行动方案", "数据依据", "落地方式", "预期影响", "衡量指标"])
        w.writerows(actions)

    (OUT / "商业分析报告.html").write_text(build_html(m, actions), encoding="utf-8")
    print(f"报告生成完成：{len(actions)} 条行动方案，{len(m['checks'])} 项校验，6 张分析图 + 3 页看板")


if __name__ == "__main__":
    main()
