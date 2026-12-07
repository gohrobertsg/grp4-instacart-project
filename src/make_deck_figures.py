"""Re-render the key charts for the executive slide deck.

Same chart code as the notebook (src/viz.py) but sized for a 16:9 slide and with
the in-chart title removed, because each slide states its own headline.
Output: reports/figures/deck/*.png

    python src/make_deck_figures.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from src import viz  # noqa: E402
from src.warehouse import query  # noqa: E402

OUT = viz.FIG_DIR / "deck"


def _strip(fig, size=(11, 6.6)):
    for ax in fig.axes[:1]:
        ax.set_title("")
        for t in list(ax.texts):
            if t.get_transform() == ax.transAxes and t.get_position()[1] >= 1.0:
                t.remove()
    fig.set_size_inches(*size)
    for t in fig.findobj(lambda o: hasattr(o, "get_fontsize") and hasattr(o, "set_fontsize")):
        if t.get_fontsize() < 13:                       # readable from the back of the room
            t.set_fontsize(13)
    return fig


def save(fig, name, size=(11, 6.6)):
    OUT.mkdir(parents=True, exist_ok=True)
    _strip(fig, size).savefig(OUT / f"{name}.png", bbox_inches="tight", dpi=150)
    plt.close(fig)


def main() -> None:
    plt.rcParams.update({"font.size": 14, "xtick.labelsize": 13, "ytick.labelsize": 13,
                         "axes.labelsize": 14, "legend.fontsize": 13})
    seg = query("select * from marts.mart_customer_segments order by customer_segment")
    fig = viz.segment_mix(seg)
    ax = fig.axes[0]
    ax.set_xticks(ax.get_xticks(), [t.get_text().replace(" ", "\n", 1) for t in ax.get_xticklabels()])
    save(fig, "segments")

    trend = query("select * from marts.mart_monthly_trend order by tenure_month")
    save(viz.orders_per_customer(trend), "orders_per_customer")

    gaps = query("select days_since_prior_order as days, orders from marts.mart_days_between_orders").sort_values("days")
    save(viz.gap_distribution(gaps), "gaps")

    prods = query("select * from marts.mart_product_performance where units_rank <= 10 order by units_rank")
    save(viz.top_products(prods, 10), "top_products")

    timing = query("select * from marts.mart_order_timing")
    save(viz.order_heatmap(timing), "heatmap", size=(13, 5.4))

    pairs = query("select * from marts.mart_product_pairs where not same_aisle").sort_values("lift", ascending=False)
    save(viz.basket_pairs(pairs, 8), "cross_sell")
    print("deck figures ->", OUT)


if __name__ == "__main__":
    main()
