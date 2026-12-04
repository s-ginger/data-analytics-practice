import json
import sys
import time
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR.parent / "day06"))

from generate_sales import generate_sales  # noqa: E402

SEED = 42
N_ROWS = 1_000_000
N_ORDERS = 650_000
OUT_PATH = BASE_DIR / "data" / "sales_1m.csv"
METRICS_PATH = BASE_DIR / "metrics_generate.json"


def main():
    started = time.perf_counter()
    generate_sales(
        seed=SEED,
        n_rows=N_ROWS,
        n_orders=N_ORDERS,
        out_path=OUT_PATH,
        chunk_size=50_000,
    )
    elapsed = time.perf_counter() - started

    check = pd.read_csv(OUT_PATH, usecols=["sale_id", "date"])
    if len(check) != N_ROWS:
        raise ValueError(f"Ожидалось {N_ROWS} строк, получено {len(check)}")
    if not check["sale_id"].is_unique:
        raise ValueError("sale_id должен быть уникальным")
    if check["sale_id"].min() != 1 or check["sale_id"].max() != N_ROWS:
        raise ValueError("sale_id должен покрывать диапазон 1..1 000 000")

    dates = pd.to_datetime(check["date"])
    metrics = {
        "seed": SEED,
        "rows": int(len(check)),
        "unique_sale_ids": int(check["sale_id"].nunique()),
        "sale_id_min": int(check["sale_id"].min()),
        "sale_id_max": int(check["sale_id"].max()),
        "date_min": dates.min().strftime("%Y-%m-%d"),
        "date_max": dates.max().strftime("%Y-%m-%d"),
        "file_size_mb": round(OUT_PATH.stat().st_size / 1024 ** 2, 2),
        "generation_seconds": round(elapsed, 2),
    }
    METRICS_PATH.write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("Набор на 1 000 000 строк создан:", OUT_PATH.relative_to(BASE_DIR.parent))
    print(f"Строк:            {metrics['rows']:,}".replace(",", " "))
    print(f"Уникальных sale_id: {metrics['unique_sale_ids']:,}".replace(",", " "))
    print(f"Диапазон sale_id: {metrics['sale_id_min']} — {metrics['sale_id_max']}")
    print(f"Диапазон дат:     {metrics['date_min']} — {metrics['date_max']}")
    print(f"Размер файла:     {metrics['file_size_mb']} МБ")
    print(f"Время генерации:  {metrics['generation_seconds']} сек")


if __name__ == "__main__":
    main()
