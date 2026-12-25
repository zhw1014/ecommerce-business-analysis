# 电商用户与商品经营分析

用阿里云天池公开数据集 **E-commerce Transactions** 做的商业分析。6 张表、59,000 行，从口径核对一路算到经营诊断、客群分层和行动方案。

## 主要结论

注册用户里 92.1% 下过单，拉新不是眼下的问题。0–1500 元承接 79.4% 的订单只产出 36.2% 的 GMV；6000 元以上用 4.8% 的订单换来 25.0% 的 GMV，退款率却是全站最高的 5.1%。

| 指标 | 数值 |
|---|---|
| 成交 GMV（实付） | ¥39,026,323.87 |
| 成交订单 / 销量 | 12,765 单 / 38,009 件 |
| 客单价 / 件单价 | ¥3,057.29 / ¥1,026.77 |
| 退款率 | 3.83%（508 单） |
| 买家激活率 | 92.1%（4,605 / 5,000） |

完整的 4 条结论、7 条带优先级的行动方案、对账校验和三页 Power BI 风格经营看板见 `output/商业分析报告.html`。

## 技术栈

- Python：`pandas`、`numpy` 做清洗与指标计算，`matplotlib` 画分析图和三页经营看板（Power BI 视觉规范：主题色、卡片布局、口径副标），`scikit-learn` 做 K-means 聚类与轮廓系数选 k
- SQL：3 份 MySQL 8.0 只读脚本（CTE、窗口函数、条件聚合）
- BI：`powerbi/电商经营分析看板.pbix` 为 Power BI Desktop 成品（3 页：大盘概览 / 退款结构 / RFM 客户分层，1280×720；每页左上角标题，右上角时间（月份）+ 品类下拉切片器联动整页；含卡片、帕累托组合图、商品 Top10 双榜、退款散点、RFM 占比对比、R×F 矩阵、行为漏斗表等 55 个视觉对象，数据已内嵌，打开即用），另有同源 PBIP 项目 `powerbi/ecom.pbip`（PBIR + TMDL 纯文本）、`powerbi/previews/` 三页截图、`powerbi/theme.json` 主题、`powerbi/measures.dax` 度量清单与 `powerbi/搭建说明.md`
- 方法：口径审计、帕累托、价格带分层、商品双榜与退款矩阵、复购形态、RFM 八分类、K-means 客群细分、行为漏斗（并列 vs 严格序贯）、8 项恒等式对账

## 复现

```bash
pip install -r requirements.txt
python pipeline.py        # 指标、8 项对账、6 张分析图、用户分层表
python dashboard_pbi.py   # 三页 Power BI 风格经营看板 PNG
python report_gen.py      # 一页式 HTML 报告与行动方案 CSV
```

脚本直接读 `data/*.csv`，不依赖数据库。中文字体优先用系统自带的 Microsoft YaHei / SimHei，缺失时回退 DejaVu Sans。

## 目录

| 路径 | 说明 |
|---|---|
| `pipeline.py` | 主分析管线：数据审计 → 指标计算 → 品类/商品/客户/行为分析 → 对账 → 图表 |
| `dashboard_pbi.py` | 从 `metrics.json` 生成 3 页 Power BI 风格经营看板 PNG |
| `dashboard_gen.py` | 早期自有风格看板生成器（产出在 `assets/board/`，报告不再使用） |
| `report_gen.py` | 从 `metrics.json` 生成 HTML 报告与行动方案 CSV |
| `sql/` | 3 份 MySQL 8.0 只读脚本：总览与品类、商品诊断、客户价值 |
| `powerbi/` | `电商经营分析看板.pbix`（Power BI Desktop 成品）、`ecom.pbip` + `ecom.Report/` + `ecom.SemanticModel/`（同源 PBIP 项目）、`previews/` 三页截图、主题 `theme.json`、DAX 度量 `measures.dax`、`搭建说明.md` |
| `data/` | 6 张原始 CSV（59,000 行，未清洗） |
| `output/商业分析报告.html` | 一页式报告，结论与行动方案置顶，图表与 Power BI 风格看板内嵌 |
| `output/action_plan.csv` | 7 条行动方案（优先级 / 数据依据 / 落地方式 / 预期影响 / 衡量指标） |
| `output/metrics.json` | 全部指标、行为漏斗与校验结果 |
| `output/customer_segments.csv` | 用户级 RFM 与聚类分层结果 |
| `output/charts/` | 6 张分析图表 |
| `assets/powerbi/` | 3 页 Power BI 风格经营看板（`p1_overview.png`、`p2_refund.png`、`p3_rfm.png`） |
| `assets/board/` | 早期自有风格 3 页看板（`dashboard_gen.py` 产出） |

## 口径

- 观察窗：2025-09-06 ~ 2026-03-05（180 天）。
- 成交订单：`order_status ∈ {已完成, 已收货, 已发货, 已付款}`；GMV 取 `actual_payment`（实付），不用 `total_amount`（应付，两者相差 14.88%）。
- 退款率：`退款单 ÷ (成交单 + 退款单)`，退款单计入分母。
- RFM 参照日：2026-03-06，回看 180 天，只保留注册满 180 天的存量用户（4,631 人），避免新客的 R 值天然偏小造成误判。
- 行为表只覆盖 2025-12-04 之后，29,959 个「用户×商品」组合里 99.91% 只有一个行为标签；按并列口径四步都有覆盖，但严格按时间序贯四步全走完为 0 组，不支持构建商品级转化漏斗。

## 校验

管线内置 8 项恒等式断言：品类 GMV / 订单加总、商品退款数加总、价格带订单与退款加总、RFM 存量 + 新客 GMV 与订单加总、聚类用户数核对。不通过就报错，报告不会生成。

## 数据来源与许可

- 数据来源：阿里云天池公开数据集 **E-commerce Transactions**（6 张表：用户/商品/订单/行为），数据版权归原发布方所有。
- 本项目分析代码与文档采用 MIT License。
