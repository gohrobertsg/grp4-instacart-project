"""Visualisation code for the Instacart analysis.

Every chart in the notebook, report and slide deck is produced by a function in
this module so styling stays consistent and charts are reproducible:

    from src import viz
    fig = viz.monthly_trend(df)            # returns a matplotlib Figure
    viz.save(fig, "01_monthly_trend")      # -> reports/figures/01_monthly_trend.png

Style rules (exec-friendly): one message per chart, a single y-axis, thin marks,
recessive grid, direct labels instead of legends where possible, colour assigned
by meaning (blue = primary measure; fixed categorical order for segments).
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd

FIG_DIR = Path(__file__).resolve().parents[1] / "reports" / "figures"

# Validated categorical order (CVD-safe adjacent pairs) + neutrals
PALETTE = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
BLUE, ORANGE, GREEN = PALETTE[0], PALETTE[1], PALETTE[2]
BLUE_RAMP = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
INK, INK_2, MUTED, GRID = "#0b0b0b", "#52514e", "#8a8984", "#e4e3df"


def set_style() -> None:
    plt.rcParams.update({
        "figure.dpi": 110, "savefig.dpi": 160, "figure.facecolor": "white",
        "font.size": 10.5, "axes.titlesize": 13, "axes.titleweight": "bold",
        "axes.titlelocation": "left", "axes.titlepad": 22,
        "axes.edgecolor": GRID, "axes.labelcolor": INK_2, "axes.grid": True,
        "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
        "axes.spines.top": False, "axes.spines.right": False,
        "xtick.color": INK_2, "ytick.color": INK_2, "text.color": INK,
        "legend.frameon": False,
    })


set_style()


def _subtitle(ax, text: str) -> None:
    ax.text(0, 1.01, text, transform=ax.transAxes, color=INK_2, fontsize=9.5, va="bottom")


def _thousands(ax, axis="y"):
    fmt = mtick.FuncFormatter(lambda x, _: f"{x/1e6:.1f}M" if abs(x) >= 1e6 else f"{x/1e3:.0f}K" if abs(x) >= 1e3 else f"{x:.0f}")
    (ax.yaxis if axis == "y" else ax.xaxis).set_major_formatter(fmt)


def save(fig, name: str) -> Path:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    path = FIG_DIR / f"{name}.png"
    fig.savefig(path, bbox_inches="tight")
    return path


# ---------------------------------------------------------------- trends
def monthly_trend(df: pd.DataFrame):
    """Orders by customer tenure month (bars) - one measure, one axis."""
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.bar(df["tenure_month"], df["orders"], color=BLUE, width=0.7)
    ax.set_title("Monthly order volume by customer tenure month")
    _subtitle(ax, "Orders placed in each 30-day period since a customer's first order")
    ax.set_xlabel("Tenure month"); ax.set_xticks(df["tenure_month"]); _thousands(ax)
    ax.grid(axis="x", visible=False)
    for x, y in zip(df["tenure_month"].iloc[[0, -2]], df["orders"].iloc[[0, -2]]):
        ax.annotate(f"{y/1e3:,.0f}K", (x, y), ha="center", va="bottom", xytext=(0, 3),
                    textcoords="offset points", color=INK_2, fontsize=9)
    return fig


def orders_per_customer(df: pd.DataFrame):
    """Orders per active customer by tenure month (line) - engagement intensity."""
    fig, ax = plt.subplots(figsize=(9, 4.2))
    d = df[df["tenure_month"] <= 12]
    ax.plot(d["tenure_month"], d["orders_per_active_customer"], color=BLUE, lw=2, marker="o", ms=6)
    ax.set_title("Customers who stay, shop more often")
    _subtitle(ax, "Orders per active customer in each tenure month (months 1-12)")
    ax.set_xlabel("Tenure month"); ax.set_xticks(d["tenure_month"])
    ax.set_ylim(0, d["orders_per_active_customer"].max() * 1.2)
    for i in [1, len(d) - 1]:
        r = d.iloc[i]
        ax.annotate(f"{r.orders_per_active_customer:.2f}", (r.tenure_month, r.orders_per_active_customer),
                    xytext=(0, 8), textcoords="offset points", ha="center", color=INK, fontsize=9.5)
    return fig


# ---------------------------------------------------------------- timing
def order_heatmap(df: pd.DataFrame):
    """Day-of-week x hour heatmap (sequential single-hue ramp)."""
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("blue", ["#f4f8fd"] + BLUE_RAMP)
    order = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
    pv = df.pivot(index="day_name", columns="order_hour_of_day", values="orders").reindex(order)
    fig, ax = plt.subplots(figsize=(11, 3.8))
    im = ax.imshow(pv.values, aspect="auto", cmap=cmap)
    ax.set_yticks(range(7), [d[:3] for d in order]); ax.set_xticks(range(0, 24, 2))
    ax.set_xlabel("Hour of day"); ax.grid(False)
    for s in ax.spines.values(): s.set_visible(False)
    ax.set_title("When customers shop: orders by day and hour")
    _subtitle(ax, "Peak = weekend (Sun/Mon*) 10:00-16:00.  *dow 0 assumed Sunday")
    cb = fig.colorbar(im, ax=ax, fraction=0.025, pad=0.01); cb.outline.set_visible(False)
    cb.ax.yaxis.set_major_formatter(mtick.FuncFormatter(lambda x, _: f"{x/1e3:.0f}K"))
    return fig


# ---------------------------------------------------------------- products
def top_products(df: pd.DataFrame, n: int = 15):
    d = df.nsmallest(n, "units_rank").iloc[::-1]
    fig, ax = plt.subplots(figsize=(9, 0.38 * n + 1.2))
    colors = [GREEN if dept == "produce" else BLUE for dept in d["department"]]
    ax.barh(d["product_name"], d["units_sold"], color=colors, height=0.68)
    ax.set_title(f"Top {n} products by units sold")
    _subtitle(ax, "Green = produce department; label = reorder rate")
    _thousands(ax, "x"); ax.grid(axis="y", visible=False)
    for y, (u, rr) in enumerate(zip(d["units_sold"], d["reorder_rate"])):
        ax.text(u, y, f"  {rr:.0%}", va="center", color=INK_2, fontsize=9)
    ax.set_xlim(0, d["units_sold"].max() * 1.12)
    return fig


def department_share(df: pd.DataFrame):
    d = df.sort_values("units_sold")
    fig, ax = plt.subplots(figsize=(9, 6.2))
    ax.barh(d["department"], d["pct_of_units"], color=BLUE, height=0.68)
    ax.set_title("Share of units sold by department")
    _subtitle(ax, "Label = department reorder rate")
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0)); ax.grid(axis="y", visible=False)
    for y, (p, rr) in enumerate(zip(d["pct_of_units"], d["reorder_rate"])):
        ax.text(p, y, f"  {p:.1f}%  ·  {rr:.0%} reorder", va="center", color=INK_2, fontsize=8.5)
    ax.set_xlim(0, d["pct_of_units"].max() * 1.45)
    return fig


def reorder_vs_reach(df: pd.DataFrame):
    """Department reorder rate ranked - loyalty view (single measure)."""
    d = df.sort_values("reorder_rate")
    fig, ax = plt.subplots(figsize=(9, 6.2))
    ax.barh(d["department"], d["reorder_rate"], color=BLUE, height=0.68)
    avg = (df["reorder_rate"] * df["units_sold"]).sum() / df["units_sold"].sum()
    ax.axvline(avg, color=INK_2, lw=1, ls="--")
    ax.text(avg, len(d) - 0.4, f" overall {avg:.0%}", color=INK_2, fontsize=9)
    ax.set_title("Reorder rate by department"); ax.grid(axis="y", visible=False)
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    return fig


# ---------------------------------------------------------------- customers
def segment_mix(df: pd.DataFrame):
    """Share of customers vs share of items per segment (grouped bars, one % axis)."""
    d = df.copy(); d["label"] = d["customer_segment"].str[3:]
    x = np.arange(len(d)); w = 0.38
    fig, ax = plt.subplots(figsize=(10, 4.4))
    b1 = ax.bar(x - w/2 - 0.01, d["pct_customers"], w, color=PALETTE[0], label="% of customers")
    b2 = ax.bar(x + w/2 + 0.01, d["pct_of_items"], w, color=PALETTE[1], label="% of items bought")
    for bars in (b1, b2):
        for b in bars:
            ax.text(b.get_x() + b.get_width()/2, b.get_height(), f"{b.get_height():.0f}%",
                    ha="center", va="bottom", fontsize=9, color=INK_2)
    ax.set_xticks(x, d["label"]); ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.set_title("A small loyal core drives most of the volume")
    _subtitle(ax, "Share of customers vs share of all items bought, by behavioural segment")
    ax.legend(loc="upper right", ncols=2); ax.grid(axis="x", visible=False)
    ax.set_ylim(0, max(d["pct_customers"].max(), d["pct_of_items"].max()) * 1.18)
    return fig


def pareto_curve(cum: pd.DataFrame):
    """Cumulative share of items vs cumulative share of customers."""
    fig, ax = plt.subplots(figsize=(6.5, 4.6))
    ax.plot(cum["cust_share"], cum["item_share"], color=BLUE, lw=2)
    ax.plot([0, 1], [0, 1], color=MUTED, lw=1, ls="--")
    for p in (0.2,):
        y = np.interp(p, cum["cust_share"], cum["item_share"])
        ax.scatter([p], [y], s=40, color=BLUE, zorder=3, edgecolor="white", linewidth=2)
        ax.annotate(f"Top {p:.0%} of customers\n= {y:.0%} of items", (p, y), xytext=(14, -26),
                    textcoords="offset points", fontsize=9.5)
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(1)); ax.yaxis.set_major_formatter(mtick.PercentFormatter(1))
    ax.set_xlabel("Customers (ranked by items bought)"); ax.set_ylabel("Cumulative share of items")
    ax.set_title("Customer concentration (Pareto)")
    return fig


def gap_distribution(df: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(9, 4))
    colors = [ORANGE if d in (7, 30) else BLUE for d in df["days"]]
    ax.bar(df["days"], df["orders"], color=colors, width=0.75)
    ax.set_title("Days between orders: weekly and monthly rhythms")
    _subtitle(ax, "Spikes at 7 days (weekly shop) and 30 (capped: '30 or more days')")
    ax.set_xlabel("Days since prior order"); _thousands(ax); ax.grid(axis="x", visible=False)
    return fig


def cumulative_spend(df: pd.DataFrame):
    """Median cumulative estimated spend by tenure month, per segment (one line per segment)."""
    fig, ax = plt.subplots(figsize=(9, 4.6))
    for i, (seg, g) in enumerate(df.groupby("customer_segment")):
        g = g.sort_values("tenure_month")
        ax.plot(g["tenure_month"], g["median_cum_spend"], color=PALETTE[i], lw=2, marker="o", ms=4,
                label=seg[3:])
    ax.set_title("Customer spend over time (estimated)")
    _subtitle(ax, "Median cumulative est. spend (USD) at each tenure month - illustrative prices")
    ax.set_xlabel("Tenure month"); ax.yaxis.set_major_formatter(mtick.StrMethodFormatter("${x:,.0f}"))
    ax.set_xticks(sorted(df["tenure_month"].unique()))
    ax.legend(loc="upper left", fontsize=9)
    return fig


def basket_pairs(df: pd.DataFrame, n: int = 12, title: str = "Products bought together far more than chance"):
    d = df.head(n).iloc[::-1]
    cut = lambda t: t if len(t) <= 30 else t[:28] + "…"
    labels = [f"{cut(a)}  +  {cut(b)}" for a, b in zip(d["product_a"], d["product_b"])]
    fig, ax = plt.subplots(figsize=(10, 0.42 * n + 1.4))
    ax.barh(labels, d["lift"], color=BLUE, height=0.65)
    ax.axvline(1, color=INK_2, lw=1, ls="--")
    ax.set_title(title)
    _subtitle(ax, "Lift among top-200 products (1.0 = independent).  Label = orders containing both (25% sample)")
    ax.grid(axis="y", visible=False)
    for y, (l, c) in enumerate(zip(d["lift"], d["pair_orders"])):
        ax.text(l, y, f"  {c:,}", va="center", color=INK_2, fontsize=8.5)
    ax.set_xlim(0, d["lift"].max() * 1.15)
    return fig


def cart_position_vs_reorder(df: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(df["add_to_cart_order"], df["reorder_rate"], color=BLUE, lw=2, marker="o", ms=5)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(1, decimals=0))
    ax.set_title("Items added first are the habitual ones")
    _subtitle(ax, "Reorder rate by position the item was added to the cart")
    ax.set_xlabel("Add-to-cart position"); ax.set_ylim(0, 1)
    return fig
