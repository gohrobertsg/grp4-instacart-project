"""
Instacart Insights Dashboard (Streamlit)

Interactive version of the key findings in the executive deck. Reads only the
`marts` layer of the Google BigQuery warehouse through SQLAlchemy, like the notebook, so
every number here matches the deck, the notebook and the README.

Run from the repo root:
    GCP_PROJECT=<project> streamlit run dashboard/app.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from src.warehouse import describe, query  # noqa: E402

# ------------------------------------------------------------------ look & feel
BLUE, ORANGE, AQUA, YELLOW, MAGENTA = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"
SEG_COLORS = {"Power Weekly Shoppers": BLUE, "Loyal Regulars": ORANGE, "Occasional Stock-up": AQUA,
              "Lapsing / Monthly": YELLOW, "New / Trial": MAGENTA}
INK, INK_2, GRID = "#13233a", "#52514e", "#e4e3df"
BLUE_SCALE = ["#f4f8fd", "#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]

st.set_page_config(page_title="Instacart Insights Dashboard", page_icon="🛒", layout="wide")
st.markdown("""
<style>
  .block-container {padding-top: 2rem; max-width: 1400px;}
  div[data-testid="stMetric"] {background: #fcfcfa; border: 1px solid #dad8d0; border-radius: 12px; padding: 14px 18px;}
  div[data-testid="stMetricLabel"] p {color: #52514e; font-size: 0.9rem;}
  .finding {font-size: 1.55rem; font-weight: 700; color: #13233a; line-height: 1.25; margin: 0.2rem 0 0.4rem 0;}
  .sowhat {border-left: 5px solid #c8501f; padding: 0.4rem 0 0.4rem 0.9rem; margin: 0.6rem 0 0.8rem 0;
           background: #fcfcfa; border-radius: 0 8px 8px 0; color: #13233a;}
  .caveat {color: #6b7587; font-size: 0.85rem;}
  .card {background:#fcfcfa; border:1px solid #dad8d0; border-radius:12px; padding:16px 18px; height:100%;}
  .card .big {font-size:2.1rem; font-weight:700; color:#2a78d6; line-height:1.1;}
  .card .lab {color:#13233a; font-weight:600; margin-top:4px;}
  .card .txt {color:#52514e; font-size:0.92rem; margin-top:6px;}
</style>
""", unsafe_allow_html=True)


def style(fig: go.Figure, height: int = 420, legend: bool = True) -> go.Figure:
    fig.update_layout(template="simple_white", height=height, margin=dict(l=10, r=20, t=30, b=10),
                      font=dict(color=INK, size=13), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      showlegend=legend, legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, title=None),
                      hoverlabel=dict(bgcolor="white"))
    fig.update_xaxes(showgrid=False, linecolor=GRID, tickcolor=GRID)
    fig.update_yaxes(showgrid=True, gridcolor=GRID, linecolor=GRID, tickcolor=GRID)
    return fig


def finding(text: str) -> None:
    st.markdown(f'<div class="finding">{text}</div>', unsafe_allow_html=True)


def so_what(text: str) -> None:
    st.markdown(f'<div class="sowhat"><b>So what:</b> {text}</div>', unsafe_allow_html=True)


def caveat(text: str) -> None:
    st.markdown(f'<div class="caveat">{text}</div>', unsafe_allow_html=True)


def data_expander(df: pd.DataFrame, name: str) -> None:
    with st.expander("View data"):
        st.dataframe(df, width="stretch", hide_index=True)
        st.download_button("Download CSV", df.to_csv(index=False).encode(), f"{name}.csv", "text/csv")


# ------------------------------------------------------------------ data (cached)
@st.cache_data(show_spinner="Loading from the warehouse…")
def load(table: str) -> pd.DataFrame:
    return query(f"select * from marts.{table}")


@st.cache_data
def load_dq() -> dict | None:
    p = REPO / "reports" / "data_quality_results.json"
    return json.loads(p.read_text()) if p.exists() else None


try:
    kpi = load("mart_headline_kpis").iloc[0]
except Exception as exc:  # warehouse missing or not built yet
    st.error(f"Could not read the warehouse ({describe()}).\n\nSet GCP_PROJECT, log in with "
             f"`gcloud auth application-default login`, and run `python orchestration/run_pipeline.py` "
             f"first. Details: {exc}")
    st.stop()

seg = load("mart_customer_segments").sort_values("customer_segment")
seg["segment"] = seg["customer_segment"].str[3:]
trend = load("mart_monthly_trend").sort_values("tenure_month")
gaps = load("mart_days_between_orders").sort_values("days_since_prior_order")
prod = load("mart_product_performance")
dept = load("mart_department_performance").sort_values("units_sold", ascending=False)
timing = load("mart_order_timing")
pairs = load("mart_product_pairs")
spend = load("mart_segment_spend_curve")
spend["segment"] = spend["customer_segment"].str[3:]
segdept = load("mart_segment_department")
segdept["segment"] = segdept["customer_segment"].str[3:]
cart = load("mart_cart_position").sort_values("add_to_cart_position")

# derived numbers used in the headlines (computed, never typed in)
top_seg = seg.iloc[0]
top2_cust = seg.iloc[:2]["pct_customers"].sum()
top2_items = seg.iloc[:2]["pct_of_items"].sum()
lapsing = seg[seg["segment"] == "Lapsing / Monthly"].iloc[0]
opc = trend.set_index("tenure_month")["orders_per_active_customer"]
fresh_share = dept.set_index("department").loc[["produce", "dairy eggs"], "pct_of_units"].sum()
peak_share = timing.loc[timing["order_hour_of_day"].between(5, 16), "orders"].sum() / timing["orders"].sum()
day_tot = timing.groupby(["order_dow", "day_name"], as_index=False)["orders"].sum()
top2_days_share = day_tot["orders"].nlargest(2).sum() / day_tot["orders"].sum()
cross = (pairs[~pairs["same_aisle"].astype(bool)].sort_values("lift", ascending=False)
         if not pairs.empty else pd.DataFrame(columns=["lift"]))
max_lift = f"{cross['lift'].max():.0f}×" if not cross.empty else "n/a"

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown("### 🛒 Instacart Insights")
    st.caption(f"Group 4 · Module 2 · data from the marts layer of {describe()}")
    st.divider()
    st.markdown("**Filters**")
    seg_options = list(seg["segment"])
    sel_segs = st.multiselect("Customer segments", seg_options, default=seg_options,
                              help="Applies to the segment charts on the Customers and Retention tabs.")
    dept_options = sorted(prod["department"].unique())
    sel_depts = st.multiselect("Departments (products tab)", dept_options, default=[],
                               placeholder="All departments")
    top_n = st.slider("Top N products", 5, 30, 15)
    organic_only = st.toggle("Organic products only", value=False)
    st.divider()
    caveat("Caveats: the data has no calendar dates (months = 30-day tenure months since a customer's first "
           "order) and no prices ($ = illustrative department prices). Day code 0 is assumed to be Sunday. "
           "Gaps between orders are capped at 30 days.")

if not sel_segs:
    sel_segs = seg_options

# ------------------------------------------------------------------ header + KPIs
st.title("Instacart customer & basket insights")
st.caption("Interactive companion to the executive briefing: every figure is read live from the warehouse marts.")

c = st.columns(6)
c[0].metric("Customers", f"{kpi.customers/1e3:,.0f}K")
c[1].metric("Orders", f"{kpi.orders/1e6:,.2f}M")
c[2].metric("Items sold", f"{kpi.items_sold/1e6:,.1f}M")
c[3].metric("Items per basket", f"{kpi.avg_basket_size:.1f}")
c[4].metric("Reorder share", f"{kpi.reorder_rate:.0%}", help="Share of all items bought that the customer had bought before")
c[5].metric("Median order gap", f"{kpi.median_days_between_orders:.0f} days")

tabs = st.tabs(["Summary", "1 · Customers", "2 · Frequency", "3 · Retention risk", "4 · Products",
                "5 · Timing", "6 · Basket", "Data quality"])

# ------------------------------------------------------------------ 0 summary
with tabs[0]:
    st.markdown("#### Six findings at a glance")
    cards = [
        (f"{top_seg.pct_customers:.0f}% → {top_seg.pct_of_items:.0f}%", "Loyal core drives volume",
         f"Power Weekly Shoppers are {top_seg.pct_customers:.0f}% of customers but buy {top_seg.pct_of_items:.0f}% of items."),
        (f"{opc.loc[2]:.1f} → {opc.loc[12]:.1f}", "Frequency, not basket size",
         "Orders per active customer per month, from month 2 to month 12. Basket size stays ~10 items."),
        (f"{lapsing.pct_customers:.0f}%", "Customers drifting away",
         f"Lapsing / Monthly customers order only every ~{lapsing.avg_days_between_orders:.0f} days."),
        (f"{fresh_share:.0f}%", "Fresh food is the habit",
         "Of all units are produce or dairy & eggs; bestsellers are reordered 70–85% of the time."),
        (f"{peak_share:.0%}", "Daytime demand",
         f"Of orders are placed 05:00–16:59; the two busiest days carry {top2_days_share:.0%} of the week."),
        (max_lift, "Customers shop by recipe",
         "Top cross-aisle pairs are bought together far more often than chance."),
    ]
    for row in (cards[:3], cards[3:]):
        cols = st.columns(3)
        for col, (big, lab, txt) in zip(cols, row):
            col.markdown(f'<div class="card"><div class="big">{big}</div><div class="lab">{lab}</div>'
                         f'<div class="txt">{txt}</div></div>', unsafe_allow_html=True)
        st.write("")
    st.markdown("#### Recommended actions")
    st.dataframe(pd.DataFrame([
        ["Loyalty tier for Power & Loyal shoppers", f"{top2_cust:.0f}% of customers = {top2_items:.0f}% of items", "Retention of top segments", "CRM"],
        ["Win-back trigger at day 21", f"{lapsing.pct_customers:.0f}% of customers are lapsing", "Lapsing → Occasional moves", "CRM"],
        ["“Buy again” list from first-in-cart items", f"Items added first are reordered {cart.iloc[0].reorder_rate:.0%} of the time", "Orders per customer", "Product"],
        ["Peak-aware staffing & slot pricing", f"{peak_share:.0%} of orders before 17:00", "On-time delivery at peak", "Operations"],
        ["“Complete the recipe” & multi-buy", f"Cross-aisle pairs up to {max_lift} chance", "Items per basket", "Merchandising"],
    ], columns=["Action", "Evidence", "KPI to track", "Owner"]), width="stretch", hide_index=True)

# ------------------------------------------------------------------ 1 customers
with tabs[1]:
    finding(f"{top_seg.pct_customers:.0f}% of customers buy {top_seg.pct_of_items:.0f}% of everything")
    s = seg[seg["segment"].isin(sel_segs)]
    left, right = st.columns([3, 2])
    with left:
        long = s.melt(id_vars="segment", value_vars=["pct_customers", "pct_of_items"],
                      var_name="measure", value_name="pct")
        long["measure"] = long["measure"].map({"pct_customers": "% of customers", "pct_of_items": "% of items bought"})
        fig = px.bar(long, x="segment", y="pct", color="measure", barmode="group", text="pct",
                     color_discrete_map={"% of customers": BLUE, "% of items bought": ORANGE},
                     labels={"segment": "", "pct": "Share (%)"})
        fig.update_traces(texttemplate="%{text:.0f}%", textposition="outside", cliponaxis=False)
        st.plotly_chart(style(fig), width="stretch")
    with right:
        st.markdown("**Segment profile**")
        prof = s[["segment", "customers", "avg_orders", "avg_days_between_orders", "avg_basket_size",
                  "avg_reorder_rate"]].rename(columns={
            "segment": "Segment", "customers": "Customers", "avg_orders": "Avg orders",
            "avg_days_between_orders": "Days between orders", "avg_basket_size": "Basket size",
            "avg_reorder_rate": "Reorder rate"})
        st.dataframe(prof.style.format({"Customers": "{:,.0f}", "Avg orders": "{:.1f}", "Days between orders": "{:.1f}",
                                        "Basket size": "{:.1f}", "Reorder rate": "{:.0%}"}),
                     width="stretch", hide_index=True)
        st.caption("Rules: Power = ≥30 orders & every ≤10 days · Loyal = ≥10 orders & every ≤15 days · "
                   "Occasional = ≥10 orders, less often · Lapsing = <10 orders & ≥20-day gap · New = other <10 orders.")
    so_what(f"The top two segments are {top2_cust:.0f}% of customers but {top2_items:.0f}% of volume. "
            "Protect and grow the loyal core first.")
    st.markdown("**What each segment buys** (share of the segment’s items, top departments)")
    sd = segdept[segdept["segment"].isin(sel_segs)]
    top_depts = dept["department"].head(8).tolist()
    piv = (sd[sd["department"].isin(top_depts)]
           .pivot(index="segment", columns="department", values="share_of_segment_items")
           .reindex([x for x in seg_options if x in sel_segs])[top_depts])
    fig = px.imshow(piv, text_auto=".0%", color_continuous_scale=BLUE_SCALE, aspect="auto",
                    labels=dict(x="", y="", color="Share"))
    st.plotly_chart(style(fig, 320, legend=False), width="stretch")
    data_expander(s.drop(columns=["customer_segment"]), "customer_segments")

# ------------------------------------------------------------------ 2 frequency
with tabs[2]:
    finding("Value grows with frequency, not basket size")
    t12 = trend[trend["tenure_month"] <= 12]
    left, right = st.columns(2)
    with left:
        fig = px.line(t12, x="tenure_month", y="orders_per_active_customer", markers=True,
                      labels={"tenure_month": "Tenure month", "orders_per_active_customer": "Orders per active customer"})
        fig.update_traces(line=dict(color=BLUE, width=3), marker=dict(size=8))
        fig.update_xaxes(dtick=1)
        fig.update_yaxes(rangemode="tozero")
        st.markdown("**Orders per active customer** by tenure month")
        st.plotly_chart(style(fig, 380, legend=False), width="stretch")
    with right:
        fig = px.line(t12, x="tenure_month", y="avg_basket_size", markers=True,
                      labels={"tenure_month": "Tenure month", "avg_basket_size": "Average basket size (items)"})
        fig.update_traces(line=dict(color=ORANGE, width=3), marker=dict(size=8))
        fig.update_xaxes(dtick=1)
        fig.update_yaxes(rangemode="tozero")
        st.markdown("**Average basket size** stays flat")
        st.plotly_chart(style(fig, 380, legend=False), width="stretch")
    st.markdown("**Customer spend over time** (median running estimated spend, by segment)")
    sp = spend[spend["segment"].isin(sel_segs)]
    fig = px.line(sp, x="tenure_month", y="median_cum_est_spend_usd", color="segment", markers=True,
                  color_discrete_map=SEG_COLORS,
                  labels={"tenure_month": "Tenure month", "median_cum_est_spend_usd": "Median cumulative est. spend (USD)",
                          "segment": "Segment"})
    fig.update_xaxes(dtick=1)
    fig.update_yaxes(tickprefix="$")
    st.plotly_chart(style(fig, 380), width="stretch")
    so_what(f"Orders per active customer rise from {opc.loc[2]:.1f} (month 2) to {opc.loc[12]:.1f} (month 12) while "
            "basket size barely moves. Measure growth by order cadence and nudge fortnightly shoppers to weekly.")
    caveat("Instacart provides no calendar dates: tenure months are rebuilt from each customer's days between orders. "
           "Month 13 is a partial bucket and is hidden. $ values use illustrative department prices.")
    data_expander(trend, "monthly_trend")

# ------------------------------------------------------------------ 3 retention
with tabs[3]:
    finding(f"One customer in four is drifting away ({lapsing.pct_customers:.0f}% Lapsing / Monthly)")
    g = gaps.copy()
    g["highlight"] = g["days_since_prior_order"].map(lambda d: "7 days (weekly shop)" if d == 7
                                                     else ("30+ days (capped)" if d == 30 else "Other"))
    fig = px.bar(g, x="days_since_prior_order", y="orders", color="highlight",
                 color_discrete_map={"Other": BLUE, "7 days (weekly shop)": ORANGE, "30+ days (capped)": ORANGE},
                 labels={"days_since_prior_order": "Days since prior order", "orders": "Orders", "highlight": ""},
                 hover_data={"share_of_orders": ":.1%", "highlight": False})
    st.plotly_chart(style(fig, 400), width="stretch")
    within7 = g.loc[g["days_since_prior_order"] <= 7, "share_of_orders"].sum()
    capped = g.loc[g["days_since_prior_order"] == 30, "share_of_orders"].sum()
    k = st.columns(3)
    k[0].metric("Repeat orders within 7 days", f"{within7:.0%}")
    k[1].metric("Repeat orders after 30+ days", f"{capped:.1%}")
    k[2].metric("Lapsing / Monthly customers", f"{lapsing.customers:,.0f}",
                help="Customers with fewer than 10 orders who order every 20+ days on average")
    so_what("Most repeat orders come within a week, so a long gap is an early warning. "
            "Trigger an automated win-back around day 21, before the habit breaks.")
    st.markdown("**What-if: win back part of the lapsing segment**")
    occ = seg[seg["segment"] == "Occasional Stock-up"].iloc[0]
    pct = st.slider("Share of Lapsing / Monthly customers moved to Occasional behaviour", 0, 50, 10, step=5,
                    format="%d%%")
    moved = lapsing.customers * pct / 100
    extra_orders = moved * (occ.avg_orders - lapsing.avg_orders)
    extra_items = extra_orders * kpi.avg_basket_size
    w = st.columns(3)
    w[0].metric("Customers moved", f"{moved:,.0f}")
    w[1].metric("Extra orders", f"{extra_orders:,.0f}", f"+{extra_orders / kpi.orders:.1%} of all orders")
    w[2].metric("Extra items", f"{extra_items:,.0f}")
    caveat(f"Illustrative: uses historical average orders per customer ({lapsing.avg_orders:.1f} Lapsing vs "
           f"{occ.avg_orders:.1f} Occasional) over the observed period, and the overall average basket size.")
    data_expander(gaps, "days_between_orders")

# ------------------------------------------------------------------ 4 products
with tabs[4]:
    finding(f"Fresh food is the habit that brings them back ({fresh_share:.0f}% of units are produce or dairy & eggs)")
    p = prod.copy()
    if sel_depts:
        p = p[p["department"].isin(sel_depts)]
    if organic_only:
        p = p[p["is_organic"]]
    p = p.nsmallest(top_n, "units_rank").sort_values("units_sold")
    left, right = st.columns([3, 2])
    with left:
        st.markdown(f"**Top {top_n} products by units sold** · label = reorder rate")
        fig = px.bar(p, x="units_sold", y="product_name", orientation="h", color="department",
                     text=p["reorder_rate"].map("{:.0%}".format),
                     labels={"units_sold": "Units sold", "product_name": "", "department": "Department"},
                     hover_data={"unique_customers": ":,", "reorder_rate": ":.0%", "avg_cart_position": ":.1f"},
                     color_discrete_sequence=[AQUA, BLUE, ORANGE, YELLOW, MAGENTA, "#008300", "#6250d6", "#e34948"])
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.update_yaxes(categoryorder="total ascending")   # keep rank order even when coloured by department
        st.plotly_chart(style(fig, max(380, 28 * len(p) + 80)), width="stretch")
    with right:
        st.markdown("**Share of units by department**")
        d = dept.head(10).sort_values("units_sold")
        fig = px.bar(d, x="pct_of_units", y="department", orientation="h",
                     text=d["pct_of_units"].map("{:.1f}%".format),
                     labels={"pct_of_units": "% of units", "department": ""},
                     hover_data={"reorder_rate": ":.0%"})
        fig.update_traces(marker_color=BLUE, textposition="outside", cliponaxis=False)
        st.plotly_chart(style(fig, 420, legend=False), width="stretch")
        st.markdown("**Reorder rate by add-to-cart position**")
        fig = px.line(cart, x="add_to_cart_position", y="reorder_rate", markers=True,
                      labels={"add_to_cart_position": "Position added to cart (25 = 25+)", "reorder_rate": "Reorder rate"})
        fig.update_traces(line=dict(color=BLUE, width=3))
        fig.update_yaxes(tickformat=".0%", range=[0, 1])
        st.plotly_chart(style(fig, 260, legend=False), width="stretch")
    so_what("Make produce availability and quality non-negotiable; items added to the cart first are the habitual "
            "ones, so build the “buy again” list from them.")
    data_expander(p.sort_values("units_rank"), "top_products")

# ------------------------------------------------------------------ 5 timing
with tabs[5]:
    finding(f"Demand peaks from 10:00 to 16:00, early in the week ({peak_share:.0%} of orders before 17:00)")
    order = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
    metric = st.radio("Show", ["Orders", "Average basket size"], horizontal=True)
    col = "orders" if metric == "Orders" else "avg_basket_size"
    piv = timing.pivot(index="day_name", columns="order_hour_of_day", values=col).reindex(order)
    fig = px.imshow(piv, color_continuous_scale=BLUE_SCALE, aspect="auto",
                    labels=dict(x="Hour of day", y="", color=metric))
    fig.update_xaxes(dtick=2)
    st.plotly_chart(style(fig, 380, legend=False), width="stretch")
    k = st.columns(3)
    k[0].metric("Orders placed 05:00–16:59", f"{peak_share:.0%}")
    k[1].metric("Night orders (22:00–04:59)",
                f"{timing.loc[~timing['order_hour_of_day'].between(5, 21), 'orders'].sum() / timing['orders'].sum():.1%}")
    k[2].metric("Two busiest days' share of the week", f"{top2_days_share:.0%}")
    so_what("Staff shoppers and price delivery slots to the peak; reward customers who choose off-peak slots.")
    caveat("Day codes are not documented in the dataset; we assume order_dow 0 = Sunday.")
    data_expander(timing, "order_timing")

# ------------------------------------------------------------------ 6 basket
with tabs[6]:
    finding("Customers shop by recipe, not by aisle")
    kind = st.radio("Pair type", ["Cross-aisle (cross-sell)", "Same aisle (variety bundles)", "All"], horizontal=True)
    min_orders = st.slider("Minimum orders containing both products (25% sample)", 300, 3000, 300, step=100)
    pp = pairs if kind == "All" or pairs.empty else pairs[pairs["same_aisle"].astype(bool) == kind.startswith("Same")]
    if not pp.empty:
        pp = pp[pp["pair_orders"] >= min_orders].sort_values("lift", ascending=False).head(12)
    if pp.empty:
        st.info("No pairs match these filters. Lower the minimum.")
    else:
        pp = pp.assign(pair=pp["product_a"].str.slice(0, 32) + "  +  " + pp["product_b"].str.slice(0, 32))
        fig = px.bar(pp.sort_values("lift"), x="lift", y="pair", orientation="h", text="pair_orders",
                     labels={"lift": "Lift (× more often than chance)", "pair": ""},
                     hover_data={"confidence_a_to_b": ":.0%", "support": ":.3%", "aisle_a": True, "aisle_b": True})
        fig.update_traces(marker_color=BLUE, texttemplate="%{text:,}", textposition="outside", cliponaxis=False)
        fig.add_vline(x=1, line_dash="dash", line_color=INK_2)
        st.plotly_chart(style(fig, 520, legend=False), width="stretch")
    so_what("Add “complete the recipe” suggestions at checkout for cross-aisle pairs and multi-buy offers for "
            "same-aisle variety bundles.")
    caveat("Lift among the 200 best-selling products, on a deterministic 25% sample of orders. Bar label = orders "
           "containing both. 1.0 = no relationship (dashed line).")
    data_expander(pp, "product_pairs")

# ------------------------------------------------------------------ data quality
with tabs[7]:
    st.markdown("#### Can we trust the numbers?")
    dq = load_dq()
    if dq is None:
        st.info("No data-quality report found. Run the pipeline to generate reports/data_quality_results.json.")
    else:
        df = pd.DataFrame(dq["checks"])
        df["result"] = df.apply(lambda r: "PASS" if r.passed else ("FAIL" if r.severity == "error" else "WARN"), axis=1)
        k = st.columns(4)
        k[0].metric("Checks in DQ suite", len(df))
        k[1].metric("Passed", int((df.result == "PASS").sum()))
        k[2].metric("Warnings (known caveats)", int((df.result == "WARN").sum()))
        k[3].metric("Blocking failures", int((df.result == "FAIL").sum()))
        st.caption(f"Last run: {dq['run_at']}. A further 60 dbt tests run inside every build.")
        st.dataframe(df[["result", "category", "name", "severity", "offending", "note"]]
                     .rename(columns={"result": "Result", "category": "Category", "name": "Check",
                                      "severity": "Severity", "offending": "Offending rows", "note": "Note"}),
                     width="stretch", hide_index=True)
    st.markdown("**Ingestion audit trail**")
    try:
        st.dataframe(query("select table_name, source_file, row_count, seconds, loaded_at "
                           "from raw._load_audit order by loaded_at desc limit 6"),
                     width="stretch", hide_index=True)
    except Exception:
        st.caption("Audit table not available.")
