import json
import sqlite3
import time
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "data" / "sales_1m.csv"
DB_PATH = BASE_DIR / "data" / "shop_large.db"
METRICS_PATH = BASE_DIR / "metrics_load.json"

TABLE = "sales_large"
CHUNK_SIZE = 50_000


def main():
    if not CSV_PATH.exists():
        print("Нет большого CSV. Сначала запустите: python day09/generate_million.py")
        return

    started = time.perf_counter()
    csv_rows = 0
    csv_revenue = 0.0

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    DB_PATH.unlink(missing_ok=True)
    with sqlite3.connect(DB_PATH) as con:
        con.execute(f"DROP TABLE IF EXISTS {TABLE}")
        for chunk in pd.read_csv(CSV_PATH, chunksize=CHUNK_SIZE):
            csv_rows += len(chunk)
            paid = chunk.loc[chunk["status"].eq("paid")]
            csv_revenue += float((paid["price"] * paid["quantity"]).sum())
            chunk.to_sql(TABLE, con, if_exists="append", index=False)

        db_rows = con.execute(f"SELECT COUNT(*) FROM {TABLE}").fetchone()[0]
        sql_revenue = con.execute(
            f"SELECT COALESCE(SUM(price * quantity), 0) FROM {TABLE} WHERE status = 'paid'"
        ).fetchone()[0]
        duplicate_count = con.execute(
            f"SELECT COUNT(*) - COUNT(DISTINCT sale_id) FROM {TABLE}"
        ).fetchone()[0]
        date_range = con.execute(f"SELECT MIN(date), MAX(date) FROM {TABLE}").fetchone()

    elapsed = time.perf_counter() - started
    revenue_match = abs(float(sql_revenue) - csv_revenue) < 1e-6

    correlation = {
        "csv_rows": int(csv_rows),
        "db_rows": int(db_rows),
        "csv_paid_revenue": round(csv_revenue, 2),
        "sql_paid_revenue": round(float(sql_revenue), 2),
        "revenue_match": bool(revenue_match),
        "duplicate_sale_ids": int(duplicate_count),
        "date_min": date_range[0],
        "date_max": date_range[1],
        "db_size_mb": round(DB_PATH.stat().st_size / 1024 ** 2, 2),
        "load_seconds": round(elapsed, 2),
    }
    METRICS_PATH.write_text(
        json.dumps(correlation, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    if csv_rows != db_rows:
        raise ValueError("Число строк CSV и SQLite не совпадает")
    if not revenue_match:
        raise ValueError("Выручка CSV и SQLite не совпадает")
    if duplicate_count:
        raise ValueError("В базе есть дубликаты sale_id")

    print("Загрузка в SQLite завершена:", DB_PATH.relative_to(BASE_DIR.parent))
    print(f"Строк в CSV:      {csv_rows:,}".replace(",", " "))
    print(f"Строк в SQLite:   {db_rows:,}".replace(",", " "))
    print(f"Выручка CSV:      {csv_revenue:,.2f} тенге")
    print(f"Выручка SQL:      {float(sql_revenue):,.2f} тенге")
    print(f"Совпадение:       {revenue_match}")
    print(f"Дубликаты sale_id: {duplicate_count}")
    print(f"Диапазон дат:     {date_range[0]} — {date_range[1]}")
    print(f"Размер базы:      {correlation['db_size_mb']} МБ")
    print(f"Время загрузки:   {correlation['load_seconds']} сек")


if __name__ == "__main__":
    main()
