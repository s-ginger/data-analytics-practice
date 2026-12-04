import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
CLEAN_PATH = BASE_DIR.parent / "day07" / "data" / "clean" / "sales.csv"
DATA_DIR = BASE_DIR / "data"
CHARTS_DIR = BASE_DIR / "charts"

SEGMENTS = ["новый", "постоянный", "в зоне риска", "прочий"]
COLORS = {
    "новый": "#10b981",
    "постоянный": "#3b82f6",
    "в зоне риска": "#ef4444",
    "прочий": "#8b5cf6",
}
RISK_THRESHOLD = 90
COMPARISON_THRESHOLDS = [60, 90, 120]


def assign_segments(rfm, risk_threshold):
    conditions = [
        rfm["tenure"] <= 30,
        (rfm["recency"] > risk_threshold) & (rfm["frequency"] >= 2),
        rfm["frequency"] >= 3,
    ]
    choices = ["новый", "в зоне риска", "постоянный"]
    return pd.Series(
        np.select(conditions, choices, default="прочий"), index=rfm.index, name="segment"
    )


def load_paid_orders():
    sales = pd.read_csv(CLEAN_PATH, parse_dates=["date"])
    sales = sales.loc[sales["status"].eq("paid")].copy()
    sales["revenue"] = sales["price"] * sales["quantity"]

    per_order_customers = sales.groupby("order_id")["customer_id"].nunique()
    inconsistent = int((per_order_customers > 1).sum())
    if inconsistent:
        primary = (
            sales.groupby(["order_id", "customer_id"]).size().reset_index(name="n")
            .sort_values(["order_id", "n"], ascending=[True, False])
            .drop_duplicates("order_id")
            .set_index("order_id")["customer_id"]
        )
        sales["customer_id"] = sales["order_id"].map(primary)

    return sales, inconsistent


def build_charts(summary, rfm):
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    charts = {}

    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))
    summary.loc[SEGMENTS, "customers"].plot(
        kind="bar", ax=axes[0], color=[COLORS[s] for s in SEGMENTS]
    )
    axes[0].set_title("Клиенты по сегментам")
    axes[0].set_xlabel("Сегмент")
    axes[0].set_ylabel("Клиентов")
    axes[0].tick_params(axis="x", rotation=20)
    axes[0].grid(axis="y", alpha=0.25)

    summary.loc[SEGMENTS, "revenue"].plot(
        kind="bar", ax=axes[1], color=[COLORS[s] for s in SEGMENTS]
    )
    axes[1].set_title("Выручка по сегментам")
    axes[1].set_xlabel("Сегмент")
    axes[1].set_ylabel("Выручка, тенге")
    axes[1].tick_params(axis="x", rotation=20)
    axes[1].grid(axis="y", alpha=0.25)

    fig.tight_layout()
    path = CHARTS_DIR / "segments.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    charts["segments"] = "day08/charts/segments.png"

    fig, ax = plt.subplots(figsize=(11, 6.5))
    for segment in SEGMENTS:
        subset = rfm[rfm["segment"].eq(segment)]
        ax.scatter(
            subset["recency"],
            subset["monetary"],
            s=18,
            alpha=0.55,
            label=segment,
            color=COLORS[segment],
        )
    ax.set_title("Recency — Monetary по клиентам")
    ax.set_xlabel("Recency, дней с последней покупки")
    ax.set_ylabel("Monetary, сумма покупок")
    ax.set_yscale("log")
    ax.legend(title="Сегмент")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    path = CHARTS_DIR / "recency_monetary.png"
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    charts["recency_monetary"] = "day08/charts/recency_monetary.png"
    return charts


def main():
    if not CLEAN_PATH.exists():
        print("Нет очищенного файла. Сначала выполните день 7.")
        return

    sales, inconsistent = load_paid_orders()
    paid_revenue = float(sales["revenue"].sum())

    orders = sales.groupby(["customer_id", "order_id"], as_index=False).agg(
        date=("date", "max"), amount=("revenue", "sum")
    )
    as_of = orders["date"].max() + pd.Timedelta(days=1)

    rfm = orders.groupby("customer_id").agg(
        first=("date", "min"),
        last=("date", "max"),
        frequency=("order_id", "nunique"),
        monetary=("amount", "sum"),
    )
    rfm["recency"] = (as_of - rfm["last"]).dt.days
    rfm["tenure"] = (as_of - rfm["first"]).dt.days
    rfm["segment"] = assign_segments(rfm, RISK_THRESHOLD)

    summary = rfm.groupby("segment").agg(
        customers=("monetary", "size"),
        revenue=("monetary", "sum"),
        orders=("frequency", "sum"),
    )
    summary = summary.reindex(SEGMENTS).fillna(0)
    summary["avg_check"] = summary["revenue"] / summary["orders"].replace(0, np.nan)
    summary["revenue_share_pct"] = summary["revenue"] / summary["revenue"].sum() * 100

    comparison = []
    for threshold in COMPARISON_THRESHOLDS:
        segments = assign_segments(rfm, threshold)
        counts = segments.value_counts()
        revenue = rfm.loc[segments.eq("в зоне риска"), "monetary"].sum()
        comparison.append(
            {
                "threshold_days": threshold,
                "at_risk_customers": int(counts.get("в зоне риска", 0)),
                "at_risk_revenue": round(float(revenue), 2),
                "new_customers": int(counts.get("новый", 0)),
                "regular_customers": int(counts.get("постоянный", 0)),
                "other_customers": int(counts.get("прочий", 0)),
            }
        )

    share_sum = float(summary["revenue_share_pct"].sum())
    monetary_total = float(rfm["monetary"].sum())
    if not np.isclose(monetary_total, paid_revenue, rtol=1e-9):
        raise ValueError("Сумма Monetary не совпадает с выручкой оплаченных заказов")
    if abs(share_sum - 100) > 0.01:
        raise ValueError("Доли выручки не дают 100%")
    if len(rfm) != rfm.index.nunique():
        raise ValueError("Клиент встречается более одного раза")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    segments_out = rfm.reset_index().copy()
    segments_out["first"] = segments_out["first"].dt.strftime("%Y-%m-%d")
    segments_out["last"] = segments_out["last"].dt.strftime("%Y-%m-%d")
    segments_out = segments_out.rename(
        columns={
            "customer_id": "customer_id",
            "first": "first_date",
            "last": "last_date",
            "monetary": "monetary",
        }
    )[
        [
            "customer_id",
            "segment",
            "recency",
            "tenure",
            "frequency",
            "monetary",
            "first_date",
            "last_date",
        ]
    ].sort_values("monetary", ascending=False)
    segments_out.to_csv(DATA_DIR / "segments.csv", index=False)

    rules = pd.DataFrame(
        [
            {
                "priority": 1,
                "segment": "новый",
                "rule": f"tenure <= 30 дней (первая покупка не более 30 дней назад)",
            },
            {
                "priority": 2,
                "segment": "в зоне риска",
                "rule": f"recency > {RISK_THRESHOLD} и frequency >= 2",
            },
            {
                "priority": 3,
                "segment": "постоянный",
                "rule": "frequency >= 3 заказа",
            },
            {"priority": 4, "segment": "прочий", "rule": "все остальные клиенты"},
        ]
    )
    rules.to_csv(DATA_DIR / "segment_rules.csv", index=False)

    comparison_df = pd.DataFrame(comparison)
    comparison_df.to_csv(DATA_DIR / "threshold_comparison.csv", index=False)

    charts = build_charts(summary, rfm)

    metrics = {
        "as_of": as_of.strftime("%Y-%m-%d"),
        "risk_threshold_days": RISK_THRESHOLD,
        "comparison_thresholds": comparison,
        "customers": int(len(rfm)),
        "inconsistent_orders": inconsistent,
        "paid_revenue": round(paid_revenue, 2),
        "monetary_total": round(monetary_total, 2),
        "revenue_share_sum_pct": round(share_sum, 4),
        "segments": {
            segment: {
                "customers": int(summary.at[segment, "customers"]),
                "revenue": round(float(summary.at[segment, "revenue"]), 2),
                "orders": int(summary.at[segment, "orders"]),
                "avg_check": round(float(summary.at[segment, "avg_check"]), 2)
                if not pd.isna(summary.at[segment, "avg_check"])
                else 0.0,
                "revenue_share_pct": round(
                    float(summary.at[segment, "revenue_share_pct"]), 2
                ),
            }
            for segment in SEGMENTS
        },
        "charts": charts,
        "rules": rules.to_dict(orient="records"),
    }
    (BASE_DIR / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("=" * 64)
    print("СЕГМЕНТАЦИЯ КЛИЕНТОВ (RFM)")
    print("=" * 64)
    print(f"Дата наблюдения:        {metrics['as_of']}")
    print(f"Клиентов:               {metrics['customers']:,}".replace(",", " "))
    print(f"Порог зоны риска:       {RISK_THRESHOLD} дней")
    print(f"Несогласованных заказов: {inconsistent}")
    print()
    print(f"{'Сегмент':<16}{'Клиенты':>10}{'Выручка':>18}{'Доля':>9}{'Ср. чек':>13}")
    for segment in SEGMENTS:
        row = metrics["segments"][segment]
        print(
            f"{segment:<16}{row['customers']:>10}"
            f"{row['revenue']:>18,.0f}{row['revenue_share_pct']:>8.2f}%"
            f"{row['avg_check']:>13,.0f}"
        )
    print()
    print("Сравнение порогов зоны риска:")
    for item in comparison:
        print(
            f"  {item['threshold_days']:>3} дней: "
            f"{item['at_risk_customers']:,} клиентов, "
            f"{item['at_risk_revenue']:,.0f} тенге"
        )
    print()
    print("Практические решения:")
    risk = metrics["segments"]["в зоне риска"]
    regular = metrics["segments"]["постоянный"]
    new = metrics["segments"]["новый"]
    print(
        f"1. «В зоне риска» — {risk['customers']:,} клиентов и "
        f"{risk['revenue_share_pct']:.1f}% выручки: запустить возвратную кампанию."
    )
    print(
        f"2. «Постоянные» — {regular['customers']:,} клиентов дают "
        f"{regular['revenue_share_pct']:.1f}% выручки: предложить программу лояльности."
    )
    print(
        f"3. «Новые» — {new['customers']:,} клиентов: усилить первое впечатление "
        "и повторную покупку в первые 30 дней."
    )
    print()
    print("Сохранено:")
    for path in charts.values():
        print(f"  {path}")
    print(f"  day08/data/segments.csv")
    print(f"  day08/data/segment_rules.csv")
    print(f"  day08/data/threshold_comparison.csv")


if __name__ == "__main__":
    main()
