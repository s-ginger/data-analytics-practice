import json
from pathlib import Path

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
SRC_PATH = BASE_DIR.parent / "day06" / "data" / "sales_100k.csv"
DATA_DIR = BASE_DIR / "data"
CORRUPTED_PATH = DATA_DIR / "sales_corrupted.csv"
PLANTED_PATH = DATA_DIR / "planted_errors.csv"
LOG_PATH = DATA_DIR / "corruption_log.json"

SEED = 42
DUPLICATE_ROWS = 500


def main():
    if not SRC_PATH.exists():
        print("Нет исходного файла. Сначала запустите: python day06/generate_sales.py")
        return

    rng = np.random.default_rng(SEED)
    df = pd.read_csv(SRC_PATH)
    original_rows = len(df)

    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
    for column in ["product", "category", "status", "price", "quantity"]:
        df[column] = df[column].astype(object)

    order = rng.permutation(original_rows)
    cursor = 0
    planted = []

    def take(count):
        nonlocal cursor
        chosen = order[cursor:cursor + count]
        cursor += count
        return chosen

    def record(indices, corruption_type):
        for index in indices:
            planted.append(
                {
                    "input_row": int(index),
                    "sale_id": int(df.at[index, "sale_id"]),
                    "corruption_type": corruption_type,
                }
            )

    chosen = take(400)
    df.loc[chosen, "product"] = ""
    record(chosen, "empty_product")

    chosen = take(300)
    df.loc[chosen, "price"] = ""
    record(chosen, "empty_price")

    chosen = take(200)
    df.loc[chosen, "quantity"] = ""
    record(chosen, "empty_quantity")

    chosen = take(400)
    bad_dates = np.where(rng.random(len(chosen)) < 0.5, "2025-13-40", "not-a-date")
    df.loc[chosen, "date"] = bad_dates
    record(chosen, "invalid_date")

    chosen = take(300)
    df.loc[chosen, "price"] = -df.loc[chosen, "price"].astype(int).abs()
    record(chosen, "negative_price")

    chosen = take(300)
    df.loc[chosen, "status"] = rng.choice(
        np.array(["refunded", "pending", "unknown", ""]), len(chosen)
    )
    record(chosen, "invalid_status")

    chosen = take(400)
    cents = rng.integers(0, 100, len(chosen))
    comma_prices = [
        f"{int(value):,}".replace(",", " ") + f",{cent:02d}"
        for value, cent in zip(df.loc[chosen, "price"].astype(int), cents)
    ]
    df.loc[chosen, "price"] = comma_prices
    record(chosen, "comma_decimal_price")

    chosen = take(500)
    df.loc[chosen, "status"] = " Paid "
    df.loc[chosen, "category"] = (
        df.loc[chosen, "category"].astype(str).str.lower().radd(" ").add(" ")
    )
    df.loc[chosen, "product"] = (
        df.loc[chosen, "product"].astype(str).radd("  ").add("  ")
    )
    record(chosen, "whitespace_case")

    used = set(order[:cursor].tolist())
    available = np.array([i for i in range(original_rows) if i not in used])
    duplicate_indices = rng.choice(available, size=DUPLICATE_ROWS, replace=True)
    duplicate_rows = df.iloc[duplicate_indices].copy()
    appended_start = len(df)
    df = pd.concat([df, duplicate_rows], ignore_index=True)
    for offset, index in enumerate(duplicate_indices):
        planted.append(
            {
                "input_row": int(appended_start + offset),
                "sale_id": int(df.at[appended_start + offset, "sale_id"]),
                "corruption_type": "duplicate_sale_id",
            }
        )

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(CORRUPTED_PATH, index=False)

    planted_df = pd.DataFrame(planted)
    planted_df.to_csv(PLANTED_PATH, index=False)

    word_counts = planted_df["corruption_type"].value_counts().to_dict()
    log = {
        "seed": SEED,
        "source": str(SRC_PATH.relative_to(BASE_DIR.parent)),
        "source_rows": original_rows,
        "corrupted_rows": len(df),
        "injected_rows": int(len(planted_df)),
        "injected_share_pct": round(len(planted_df) / original_rows * 100, 2),
        "duplicate_rows": DUPLICATE_ROWS,
        "by_type": {key: int(value) for key, value in word_counts.items()},
        "notes": [
            "Исходный файл day06/data/sales_100k.csv не изменяется.",
            "Синтаксические варианты (comma_decimal_price, whitespace_case) "
            "должны восстанавливаться очисткой.",
            "empty_*, invalid_*, negative_price, invalid_status уходят в карантин.",
            "duplicate_sale_id удаляются по стабильному sale_id.",
        ],
    }
    LOG_PATH.write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")

    print("Повреждённый набор создан:", CORRUPTED_PATH.relative_to(BASE_DIR.parent))
    print(f"Исходных строк:      {original_rows:,}".replace(",", " "))
    print(f"Строк после повреждения: {len(df):,}".replace(",", " "))
    print(f"Внесено изменений:   {len(planted_df):,}".replace(",", " "))
    print(f"Доля повреждений:    {log['injected_share_pct']}%")
    print("Типы повреждений:")
    for key, value in word_counts.items():
        print(f"  {key:<22} {value}")
    print(f"Журнал: {LOG_PATH.relative_to(BASE_DIR.parent)}")


if __name__ == "__main__":
    main()
