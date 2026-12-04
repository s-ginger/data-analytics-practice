import argparse
import json
import os
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
SRC_PATH = BASE_DIR / "data" / "sales_corrupted.csv"
CLEAN_DIR = BASE_DIR / "data" / "clean"
REPORT_PATH = BASE_DIR / "reports" / "cleaning_report.json"

ALLOWED_STATUS = {"paid", "returned", "cancelled"}
ID_COLUMNS = ["sale_id", "order_id", "customer_id", "product_id", "quantity"]
TEXT_COLUMNS = ["product", "category", "status"]


def _normalize_text(series):
    text = series.astype("string").str.strip()
    text = text.str.replace(r"\s+", " ", regex=True)
    return text.str[:1].str.upper() + text.str[1:]


def normalize(raw):
    df = raw.copy()
    df.columns = [str(column).strip().lower() for column in df.columns]

    date_text = df["date"].astype("string").str.strip()
    price_text = (
        df["price"]
        .astype("string")
        .str.replace("\u00a0", "", regex=False)
        .str.replace(" ", "", regex=False)
        .str.replace(",", ".", regex=False)
        .str.strip()
    )

    for column in ID_COLUMNS:
        df[column] = pd.to_numeric(df[column].astype("string"), errors="coerce")

    df["price"] = pd.to_numeric(price_text, errors="coerce")
    df["date"] = pd.to_datetime(date_text, errors="coerce")
    df["status"] = df["status"].astype("string").str.strip().str.lower()
    df["product"] = _normalize_text(df["product"])
    df["category"] = _normalize_text(df["category"])

    aux = {
        "date_text": date_text,
        "price_text": price_text,
    }
    return df, aux


def build_reasons(df, aux):
    date_text = aux["date_text"]
    price_text = aux["price_text"]

    missing_date = date_text.isna() | date_text.eq("")
    missing_price = price_text.isna() | price_text.eq("")

    masks = {
        "missing_sale_id": df["sale_id"].isna(),
        "missing_order_id": df["order_id"].isna(),
        "missing_customer_id": df["customer_id"].isna(),
        "missing_product_id": df["product_id"].isna(),
        "missing_product": df["product"].isna() | df["product"].eq(""),
        "missing_category": df["category"].isna() | df["category"].eq(""),
        "missing_date": missing_date,
        "invalid_date": ~missing_date & df["date"].isna(),
        "missing_price": missing_price,
        "invalid_number_price": ~missing_price & df["price"].isna(),
        "negative_price": df["price"].notna() & df["price"].lt(0),
        "missing_quantity": df["quantity"].isna(),
        "invalid_quantity": df["quantity"].notna() & df["quantity"].le(0),
        "missing_status": df["status"].isna() | df["status"].eq(""),
        "invalid_status": (
            df["status"].notna()
            & ~df["status"].eq("")
            & ~df["status"].isin(ALLOWED_STATUS)
        ),
    }

    n = len(df)
    parts = [[] for _ in range(n)]
    for label, mask in masks.items():
        for position in np.flatnonzero(mask.to_numpy()):
            parts[position].append(label)

    reasons = pd.Series(
        [";".join(item) for item in parts], index=df.index, dtype="string"
    )
    return reasons, masks


def _write_csv(df, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    df.to_csv(temp, index=False)
    os.replace(temp, path)


def _write_json(payload, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


def run_cleaning(src=SRC_PATH, out_dir=CLEAN_DIR, report_path=REPORT_PATH):
    src = Path(src)
    out_dir = Path(out_dir)
    report_path = Path(report_path) if report_path is not None else out_dir / "cleaning_report.json"

    raw = pd.read_csv(src, dtype="string", keep_default_na=True)
    normalized, aux = normalize(raw)
    reasons, masks = build_reasons(normalized, aux)

    invalid_mask = reasons.ne("")
    duplicate_candidates = normalized.loc[~invalid_mask].copy()
    duplicate_mask = duplicate_candidates.duplicated(subset=["sale_id"], keep="first")

    clean = duplicate_candidates.loc[~duplicate_mask].copy()
    duplicates = duplicate_candidates.loc[duplicate_mask].copy()
    quarantine = raw.loc[invalid_mask].copy()
    quarantine["reason"] = reasons.loc[invalid_mask]

    duplicates["reason"] = "duplicate_sale_id"

    clean = clean.sort_values("sale_id").reset_index(drop=True)
    duplicates = duplicates.sort_values(["sale_id"]).reset_index(drop=True)
    quarantine = quarantine.reset_index(drop=True)

    for column in ID_COLUMNS:
        clean[column] = clean[column].astype("int64")
        duplicates[column] = duplicates[column].astype("int64")
    clean["price"] = clean["price"].astype("float64")
    duplicates["price"] = duplicates["price"].astype("float64")
    clean["date"] = clean["date"].dt.strftime("%Y-%m-%d")
    duplicates["date"] = duplicates["date"].dt.strftime("%Y-%m-%d")

    reason_counter = Counter()
    for value in reasons.dropna():
        for part in str(value).split(";"):
            if part:
                reason_counter[part] += 1

    input_rows = len(raw)
    clean_rows = len(clean)
    duplicate_rows = len(duplicates)
    quarantine_rows = len(quarantine)
    balance_ok = input_rows == clean_rows + duplicate_rows + quarantine_rows

    try:
        source_label = str(src.resolve().relative_to(BASE_DIR.parent))
    except ValueError:
        source_label = src.name

    report = {
        "source": source_label,
        "input_rows": input_rows,
        "clean_rows": clean_rows,
        "duplicate_rows": duplicate_rows,
        "quarantine_rows": quarantine_rows,
        "balance": f"{input_rows} = {clean_rows} + {duplicate_rows} + {quarantine_rows}",
        "balance_ok": bool(balance_ok),
        "by_reason": {key: int(value) for key, value in sorted(reason_counter.items())},
        "clean_unique_sale_ids": bool(clean["sale_id"].is_unique),
        "clean_min_price": float(clean["price"].min()) if clean_rows else None,
        "clean_min_quantity": int(clean["quantity"].min()) if clean_rows else None,
        "max_duplicate_sale_id_count": int(duplicates["sale_id"].value_counts().max())
        if duplicate_rows
        else 0,
        "rules_version": "day07-v1",
        "rules": [
            "Пробелы и регистр в product/category/status нормализуются.",
            "Десятичная запятая и пробелы в цене преобразуются в число.",
            "Пустые или неразборчивые даты, пустые поля, отрицательная цена, "
            "нулевое/отрицательное количество и неизвестный статус уходят в карантин.",
            "Дубликаты удаляются только по sale_id, первая запись сохраняется.",
            "Сырой файл не перезаписывается; выход детерминирован.",
        ],
    }

    if clean["sale_id"].duplicated().any():
        raise ValueError("В очищенном наборе остались дубликаты sale_id")
    if (clean["price"] < 0).any():
        raise ValueError("В очищенном наборе остались отрицательные цены")
    if (clean["quantity"] <= 0).any():
        raise ValueError("В очищенном наборе остались неположительные количества")
    if not balance_ok:
        raise ValueError("Баланс строк не сходится")

    _write_csv(clean, out_dir / "sales.csv")
    _write_csv(duplicates, out_dir / "duplicates.csv")
    _write_csv(quarantine, out_dir / "quarantine.csv")
    _write_json(report, report_path)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--src", type=Path, default=SRC_PATH)
    parser.add_argument("--out-dir", type=Path, default=CLEAN_DIR)
    parser.add_argument("--report", type=Path, default=REPORT_PATH)
    args = parser.parse_args()

    if not args.src.exists():
        print("Нет повреждённого файла. Сначала запустите: python day07/corrupt_sales.py")
        return

    report = run_cleaning(args.src, args.out_dir, args.report)

    print("Очистка завершена")
    print(f"Вход:        {report['input_rows']:,}".replace(",", " "))
    print(f"Чистых:      {report['clean_rows']:,}".replace(",", " "))
    print(f"Дубликатов:  {report['duplicate_rows']:,}".replace(",", " "))
    print(f"Карантин:    {report['quarantine_rows']:,}".replace(",", " "))
    print(f"Баланс:      {report['balance']} -> {report['balance_ok']}")
    print("Причины карантина:")
    for key, value in report["by_reason"].items():
        print(f"  {key:<24} {value:,}".replace(",", " "))
    print(f"Журнал: {Path(args.report).relative_to(BASE_DIR.parent)}")
    print(f"Чистый набор: {(Path(args.out_dir) / 'sales.csv').relative_to(BASE_DIR.parent)}")


if __name__ == "__main__":
    main()
