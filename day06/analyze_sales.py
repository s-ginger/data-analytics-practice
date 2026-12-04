import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "data" / "sales_100k.csv"
CHARTS_DIR = BASE_DIR / "charts"
METRICS_PATH = BASE_DIR / "metrics.json"

BLUE = "#3b82f6"
GREEN = "#10b981"
RED = "#ef4444"
PURPLE = "#8b5cf6"
PALETTE = [BLUE, GREEN, RED, PURPLE, "#f59e0b", "#06b6d4", "#ec4899", "#84cc16"]


def load_sales():
    sales = pd.read_csv(CSV_PATH, parse_dates=["date"])
    assert len(sales) == 100_000, f"Ожидалось 100 000 строк, получено {len(sales)}"
    assert sales["sale_id"].is_unique, "sale_id должен быть уникальным"
    return sales


def save_figure(fig, name):
    path = CHARTS_DIR / name
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return f"day06/charts/{name}"


def build_charts(paid, by_month, top_products, category_revenue, order_amounts):
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    charts = {}

    fig, ax = plt.subplots(figsize=(12, 5.5))
    by_month.plot(kind="bar", ax=ax, color=BLUE)
    ax.set_title("Помесячная выручка (оплаченные продажи)")
    ax.set_xlabel("Месяц")
    ax.set_ylabel("Выручка, тенге")
    ax.tick_params(axis="x", rotation=45)
    for label in ax.get_xticklabels():
        label.set_ha("right")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    charts["monthly"] = save_figure(fig, "monthly.png")

    fig, ax = plt.subplots(figsize=(12, 5.5))
    top_products.plot(kind="bar", ax=ax, color=GREEN)
    ax.set_title("Топ-10 товаров по выручке")
    ax.set_xlabel("Товар")
    ax.set_ylabel("Выручка, тенге")
    ax.tick_params(axis="x", rotation=45)
    for label in ax.get_xticklabels():
        label.set_ha("right")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    charts["top_products"] = save_figure(fig, "top_products.png")

    fig, ax = plt.subplots(figsize=(8, 8))
    category_revenue.plot(kind="pie", ax=ax, autopct="%1.1f%%", startangle=90,
                          colors=PALETTE)
    ax.set_title("Доли категорий в выручке")
    ax.set_ylabel("")
    fig.tight_layout()
    charts["categories"] = save_figure(fig, "categories.png")

    fig, ax = plt.subplots(figsize=(10, 5.5))
    order_amounts.plot(kind="hist", bins=60, ax=ax, color=PURPLE, edgecolor="white")
    ax.set_title("Распределение суммы заказа")
    ax.set_xlabel("Сумма заказа, тенге")
    ax.set_ylabel("Количество заказов")
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    charts["order_distribution"] = save_figure(fig, "order_distribution.png")

    return charts


def main():
    if not CSV_PATH.exists():
        print("Файл не найден. Сначала запустите: python day06/generate_sales.py")
        return

    sales = load_sales()

    status_counts = sales["status"].value_counts()
    return_share = status_counts.get("returned", 0) / len(sales) * 100
    cancelled_share = status_counts.get("cancelled", 0) / len(sales) * 100

    paid = sales.loc[sales["status"].eq("paid")].copy()
    paid["revenue"] = paid["price"] * paid["quantity"]

    by_month = (
        paid.groupby(pd.Grouper(key="date", freq="MS"))
        .agg(revenue=("revenue", "sum"), rows=("sale_id", "size"))
    )

    orders = paid.groupby("order_id", as_index=False)["revenue"].sum()
    order_amounts = orders["revenue"]

    top_products = (
        paid.groupby("product")["revenue"].sum().sort_values(ascending=False).head(10)
    )
    category_revenue = (
        paid.groupby("category")["revenue"].sum().sort_values(ascending=False)
    )

    monthly_revenue = by_month["revenue"]
    first_three = float(monthly_revenue.iloc[:3].sum())
    last_three = float(monthly_revenue.iloc[-3:].sum())
    change_pct = (last_three - first_three) / first_three * 100

    charts = build_charts(
        paid, monthly_revenue, top_products, category_revenue, order_amounts
    )

    metrics = {
        "seed": 42,
        "rows": int(len(sales)),
        "unique_sale_ids": int(sales["sale_id"].nunique()),
        "unique_orders": int(sales["order_id"].nunique()),
        "unique_customers": int(sales["customer_id"].nunique()),
        "status_counts": {k: int(v) for k, v in status_counts.items()},
        "return_share_pct": round(return_share, 2),
        "cancelled_share_pct": round(cancelled_share, 2),
        "paid_rows": int(len(paid)),
        "paid_revenue": round(float(paid["revenue"].sum()), 2),
        "avg_order_value": round(float(orders["revenue"].mean()), 2),
        "median_order_value": round(float(orders["revenue"].median()), 2),
        "by_month": {
            index.strftime("%Y-%m"): round(float(value), 2)
            for index, value in monthly_revenue.items()
        },
        "first_three_months_revenue": round(first_three, 2),
        "last_three_months_revenue": round(last_three, 2),
        "change_first_last_pct": round(float(change_pct), 2),
        "top_products": {
            str(index): round(float(value), 2) for index, value in top_products.items()
        },
        "category_revenue": {
            str(index): round(float(value), 2)
            for index, value in category_revenue.items()
        },
        "charts": charts,
    }
    METRICS_PATH.write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("=" * 64)
    print("АНАЛИЗ 100 000 ПРОДАЖ")
    print("=" * 64)
    print(f"Строк:                 {metrics['rows']:,}".replace(",", " "))
    print(f"Уникальных заказов:    {metrics['unique_orders']:,}".replace(",", " "))
    print(f"Уникальных клиентов:   {metrics['unique_customers']:,}".replace(",", " "))
    print(f"Доля возвратов:        {return_share:.2f}%")
    print(f"Доля отмен:            {cancelled_share:.2f}%")
    print(f"Выручка (paid):        {metrics['paid_revenue']:,.0f} тенге")
    print(f"Средний чек:           {metrics['avg_order_value']:,.0f} тенге")
    print(f"Медианный чек:         {metrics['median_order_value']:,.0f} тенге")
    print()
    print("Топ-3 товара по выручке:")
    for name, value in list(metrics["top_products"].items())[:3]:
        print(f"  {name:<14} {value:,.0f} тенге")
    print()
    print("Выручка за первые и последние три месяца:")
    print(f"  Первые:  {first_three:,.0f} тенге")
    print(f"  Последние: {last_three:,.0f} тенге")
    print(f"  Изменение: {change_pct:+.2f}%")
    print()
    print("Выводы:")
    print(
        f"1. Оплаченная выручка составила {metrics['paid_revenue']:,.0f} тенге "
        f"при среднем чеке {metrics['avg_order_value']:,.0f} тенге."
    )
    print(
        f"2. На долю лидера «{next(iter(metrics['top_products']))}» приходится "
        f"{list(metrics['top_products'].values())[0]:,.0f} тенге выручки."
    )
    print(
        f"3. Выручка последних трёх месяцев отличается от первых на "
        f"{change_pct:+.2f}%; данные синтетические, поэтому разброс объясняется "
        "моделью генерации, а не реальным спросом."
    )
    print()
    print("Сохранённые графики:")
    for path in charts.values():
        print(f"  {path}")
    print(f"Метрики: {METRICS_PATH.relative_to(BASE_DIR.parent)}")


if __name__ == "__main__":
    main()
