import argparse
from pathlib import Path

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CSV_PATH = DATA_DIR / "sales_100k.csv"

SEED = 42
N_ROWS = 100_000
N_ORDERS = 65_000
N_CUSTOMERS = 12_000
CHUNK_SIZE = 50_000

START_DATE = pd.Timestamp("2025-01-01")
PERIOD_DAYS = 365

CATALOG = [
    (1, "Смартфон", "Электроника", 45_000),
    (2, "Ноутбук", "Электроника", 55_000),
    (3, "Планшет", "Электроника", 38_000),
    (4, "Наушники", "Электроника", 12_000),
    (5, "Монитор", "Электроника", 25_000),
    (6, "Роман", "Книги", 2_500),
    (7, "Учебник", "Книги", 4_500),
    (8, "Комикс", "Книги", 1_800),
    (9, "Энциклопедия", "Книги", 6_000),
    (10, "Словарь", "Книги", 3_000),
    (11, "Лампа", "Дом", 3_500),
    (12, "Посуда", "Дом", 5_000),
    (13, "Пылесос", "Дом", 28_000),
    (14, "Кресло", "Дом", 15_000),
    (15, "Постель", "Дом", 7_000),
    (16, "Мяч", "Спорт", 4_000),
    (17, "Гантели", "Спорт", 9_000),
    (18, "Коврик", "Спорт", 2_500),
    (19, "Велосипед", "Спорт", 55_000),
    (20, "Термос", "Спорт", 3_000),
]

STATUSES = np.array(["paid", "returned", "cancelled"])
STATUS_PROBS = np.array([0.90, 0.06, 0.04])

CATALOG_COLUMNS = {
    "product_id": np.array([row[0] for row in CATALOG], dtype=np.int64),
    "product": np.array([row[1] for row in CATALOG], dtype=object),
    "category": np.array([row[2] for row in CATALOG], dtype=object),
    "base_price": np.array([row[3] for row in CATALOG], dtype=np.int64),
}


def build_order_dimensions(rng, n_orders, n_customers):
    order_customer = rng.integers(1, n_customers + 1, n_orders + 1)
    order_day = rng.integers(0, PERIOD_DAYS, n_orders + 1)
    order_status = rng.choice(STATUSES, n_orders + 1, p=STATUS_PROBS)
    return order_customer, order_day, order_status


def build_chunk(rng, start, stop, n_orders, order_customer, order_day, order_status):
    size = stop - start
    rows = np.arange(start, stop, dtype=np.int64)

    order_ids = np.empty(size, dtype=np.int64)
    within_orders = rows < n_orders
    order_ids[within_orders] = rows[within_orders] + 1
    if not within_orders.all():
        order_ids[~within_orders] = rng.integers(
            1, n_orders + 1, int((~within_orders).sum())
        )

    product_index = rng.integers(0, len(CATALOG), size)
    price = np.maximum(
        100,
        (CATALOG_COLUMNS["base_price"][product_index] * rng.uniform(0.85, 1.15, size))
        .round()
        .astype(np.int64),
    )

    return pd.DataFrame(
        {
            "sale_id": rows + 1,
            "order_id": order_ids,
            "customer_id": order_customer[order_ids],
            "product_id": CATALOG_COLUMNS["product_id"][product_index],
            "product": CATALOG_COLUMNS["product"][product_index],
            "category": CATALOG_COLUMNS["category"][product_index],
            "date": START_DATE + pd.to_timedelta(order_day[order_ids], unit="D"),
            "quantity": rng.integers(1, 6, size),
            "price": price,
            "status": order_status[order_ids],
        }
    )


def generate_sales(seed=SEED, n_rows=N_ROWS, n_orders=N_ORDERS, out_path=CSV_PATH,
                   chunk_size=CHUNK_SIZE, n_customers=N_CUSTOMERS):
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    order_customer, order_day, order_status = build_order_dimensions(rng, n_orders, n_customers)

    wrote_header = False
    for start in range(0, n_rows, chunk_size):
        stop = min(start + chunk_size, n_rows)
        chunk = build_chunk(rng, start, stop, n_orders, order_customer, order_day, order_status)
        chunk.to_csv(out_path, mode="w" if not wrote_header else "a",
                     header=not wrote_header, index=False)
        wrote_header = True

    return {
        "seed": seed,
        "rows": n_rows,
        "orders": n_orders,
        "customers": n_customers,
        "path": str(out_path.relative_to(BASE_DIR.parent)),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--rows", type=int, default=N_ROWS)
    parser.add_argument("--orders", type=int, default=N_ORDERS)
    args = parser.parse_args()

    info = generate_sales(seed=args.seed, n_rows=args.rows, n_orders=args.orders)
    sales = pd.read_csv(CSV_PATH, parse_dates=["date"])

    print("Набор сгенерирован:", info["path"])
    print(f"Строк: {len(sales):,}".replace(",", " "))
    print(f"Уникальных sale_id: {sales['sale_id'].nunique():,}".replace(",", " "))
    print(f"Уникальных order_id: {sales['order_id'].nunique():,}".replace(",", " "))
    print(
        "Пропуски по столбцам:",
        sales.isna().sum().to_dict(),
    )
    print(f"Даты: {sales['date'].min():%Y-%m-%d} — {sales['date'].max():%Y-%m-%d}")
    print("Статусы:", sales["status"].value_counts().to_dict())


if __name__ == "__main__":
    main()



