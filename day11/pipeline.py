import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ROOT = BASE_DIR.parent
CONFIG_PATH = BASE_DIR / "config.json"
SUMMARY_PATH = BASE_DIR / "summary.json"
BENCHMARK_SUMMARY_PATH = BASE_DIR / "summary_benchmark.json"


def load_config():
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run_step(script, args=None):
    script_path = ROOT / script
    command = [sys.executable, str(script_path)] + (args or [])
    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"
    environment["MPLBACKEND"] = "Agg"
    started = time.perf_counter()
    result = subprocess.run(
        command,
        cwd=str(ROOT),
        text=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        env=environment,
    )
    duration = time.perf_counter() - started
    print(f"[{duration:6.2f} с] {script}")
    if result.returncode != 0:
        print(result.stdout[-1500:], file=sys.stderr)
        print(result.stderr[-3000:], file=sys.stderr)
        raise SystemExit(f"Этап {script} завершился с ошибкой")
    tail = [line for line in result.stdout.splitlines() if line.strip()][-3:]
    for line in tail:
        print(f"         {line}")
    return duration, result.stdout


def canonical(payload):
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def build_signature(payload):
    return hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()


def run_daily(config):
    seed = config["seed"]
    print("=" * 70)
    print("РЕЖИМ DAILY: 100 000 продаж, очистка, сегменты, прогноз")
    print("=" * 70)

    steps = [
        (
            "day06/generate_sales.py",
            [
                "--seed", str(seed),
                "--rows", str(config["n_rows_daily"]),
                "--orders", str(config["n_orders_daily"]),
            ],
        ),
        ("day06/analyze_sales.py", None),
        ("day07/corrupt_sales.py", None),
        ("day07/clean_sales.py", None),
        ("day07/test_clean_sales.py", None),
        ("day08/segment.py", None),
        ("day10/forecast.py", None),
    ]
    timings = {}
    for script, args in steps:
        timings[script], _ = run_step(script, args)

    d06 = read_json(ROOT / "day06" / "metrics.json")
    d07 = read_json(ROOT / "day07" / "reports" / "cleaning_report.json")
    d08 = read_json(ROOT / "day08" / "metrics.json")
    d10 = read_json(ROOT / "day10" / "metrics.json")

    losses = d07["duplicate_rows"] + d07["quarantine_rows"]
    loss_pct = losses / d07["input_rows"] * 100
    revenue_loss = d06["paid_revenue"] - d08["paid_revenue"]
    revenue_loss_pct = revenue_loss / d06["paid_revenue"] * 100

    segment_customers = sum(item["customers"] for item in d08["segments"].values())
    validation = {
        "rows_100k": d06["rows"] == config["n_rows_daily"],
        "sale_id_unique": d06["unique_sale_ids"] == d06["rows"],
        "cleaning_balance": bool(d07["balance_ok"]),
        "clean_sale_id_unique": bool(d07["clean_unique_sale_ids"]),
        "segments_cover_all_customers": segment_customers == d08["customers"],
        "segment_shares_100": abs(d08["revenue_share_sum_pct"] - 100) < 0.01,
        "forecast_test_30_days": d10["test_days"] == config["forecast_test_days"],
        "forecast_mae_finite": all(
            math.isfinite(value) for value in d10["mae"].values()
        ),
        "required_files": all(
            path.exists()
            for path in [
                ROOT / "day06" / "data" / "sales_100k.csv",
                ROOT / "day07" / "data" / "clean" / "sales.csv",
                ROOT / "day07" / "data" / "clean" / "quarantine.csv",
                ROOT / "day07" / "reports" / "cleaning_report.json",
                ROOT / "day08" / "data" / "segments.csv",
                ROOT / "day10" / "data" / "forecast_test.csv",
            ]
        ),
    }
    validation["all_ok"] = all(
        value for key, value in validation.items() if key != "all_ok"
    )

    hashes = {
        "sales_100k.csv": sha256(ROOT / "day06" / "data" / "sales_100k.csv"),
        "sales_corrupted.csv": sha256(ROOT / "day07" / "data" / "sales_corrupted.csv"),
        "clean_sales.csv": sha256(ROOT / "day07" / "data" / "clean" / "sales.csv"),
        "segments.csv": sha256(ROOT / "day08" / "data" / "segments.csv"),
        "forecast_test.csv": sha256(ROOT / "day10" / "data" / "forecast_test.csv"),
    }

    previous = read_json(SUMMARY_PATH) if SUMMARY_PATH.exists() else None

    summary = {
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": "daily",
        "seed": seed,
        "timings_seconds": {key: round(value, 2) for key, value in timings.items()},
        "rows_generated": d06["rows"],
        "unique_orders": d06["unique_orders"],
        "unique_customers": d06["unique_customers"],
        "return_share_pct": d06["return_share_pct"],
        "generated_paid_revenue": d06["paid_revenue"],
        "avg_order_value": d06["avg_order_value"],
        "cleaning": {
            "input_rows": d07["input_rows"],
            "clean_rows": d07["clean_rows"],
            "duplicate_rows": d07["duplicate_rows"],
            "quarantine_rows": d07["quarantine_rows"],
            "losses": losses,
            "loss_pct": round(loss_pct, 2),
            "balance_ok": bool(d07["balance_ok"]),
            "by_reason": d07["by_reason"],
        },
        "clean_paid_revenue": d08["paid_revenue"],
        "revenue_loss_after_cleaning": round(revenue_loss, 2),
        "revenue_loss_pct": round(revenue_loss_pct, 2),
        "segments": d08["segments"],
        "risk_threshold_days": d08["risk_threshold_days"],
        "forecast": {
            "mae": d10["mae"],
            "chosen_model": d10["chosen_model"],
            "next_date": d10["next_date"],
            "chosen_next_forecast": d10["chosen_next_forecast"],
        },
        "charts": {
            "day06": d06["charts"],
            "day08": d08["charts"],
            "day10": d10["charts"],
        },
        "file_hashes": hashes,
        "validation": validation,
    }
    signature_payload = {
        key: value
        for key, value in summary.items()
        if key not in {"run_at", "timings_seconds"}
    }
    summary["signature"] = build_signature(signature_payload)
    summary["reproducible_with_previous"] = (
        previous is not None
        and previous.get("mode") == "daily"
        and previous.get("signature") == summary["signature"]
    )

    SUMMARY_PATH.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print()
    print("-" * 70)
    print(f"Строк:                {summary['rows_generated']:,}".replace(",", " "))
    print(f"Уникальных заказов:   {summary['unique_orders']:,}".replace(",", " "))
    print(f"Уникальных клиентов:  {summary['unique_customers']:,}".replace(",", " "))
    print(f"Выручка (сгенерировано): {summary['generated_paid_revenue']:,.0f} тенге")
    print(f"Выручка (после очистки): {summary['clean_paid_revenue']:,.0f} тенге")
    print(
        f"Потери очистки: {losses:,} строк ({loss_pct:.2f}%), "
        f"потеря выручки {revenue_loss_pct:.2f}%".replace(",", " ")
    )
    print(
        "Сегменты: "
        + ", ".join(
            f"{name}={item['customers']}"
            for name, item in summary["segments"].items()
        )
    )
    print(
        f"Прогноз: модель {summary['forecast']['chosen_model']}, "
        f"MAE {summary['forecast']['mae'][summary['forecast']['chosen_model']]:,.0f} тенге"
    )
    print(f"Проверки: {validation['all_ok']} ({validation})")
    print(f"Подпись запуска: {summary['signature'][:16]}...")
    print(
        "Совпадает с предыдущим запуском: "
        f"{summary['reproducible_with_previous']}"
    )
    print(f"Итог: {SUMMARY_PATH.relative_to(ROOT)}")

    if not validation["all_ok"]:
        raise SystemExit("Проверки daily не пройдены")
    return summary


def run_benchmark(config):
    print("=" * 70)
    print("РЕЖИМ BENCHMARK: 1 000 000 строк и эксперимент с индексом")
    print("=" * 70)

    timings = {}
    for script in [
        "day09/generate_million.py",
        "day09/load_million.py",
        "day09/benchmark.py",
    ]:
        timings[script], _ = run_step(script)

    generated = read_json(ROOT / "day09" / "metrics_generate.json")
    loaded = read_json(ROOT / "day09" / "metrics_load.json")
    benchmark = read_json(ROOT / "day09" / "metrics_benchmark.json")

    validation = {
        "million_rows": generated["rows"] == config["n_rows_benchmark"],
        "sale_id_unique": generated["unique_sale_ids"] == generated["rows"],
        "db_rows_match": loaded["db_rows"] == loaded["csv_rows"],
        "revenue_match": bool(loaded["revenue_match"]),
        "no_duplicates": loaded["duplicate_sale_ids"] == 0,
        "query_results_equal": all(
            item["rows_equal"] for item in benchmark["queries"].values()
        ),
    }
    validation["all_ok"] = all(
        value for key, value in validation.items() if key != "all_ok"
    )

    previous = (
        read_json(BENCHMARK_SUMMARY_PATH)
        if BENCHMARK_SUMMARY_PATH.exists()
        else None
    )

    summary = {
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": "benchmark",
        "seed": config["seed"],
        "timings_seconds": {key: round(value, 2) for key, value in timings.items()},
        "rows": generated["rows"],
        "csv_paid_revenue": loaded["csv_paid_revenue"],
        "sql_paid_revenue": loaded["sql_paid_revenue"],
        "db_size_mb": loaded["db_size_mb"],
        "index_seconds": benchmark["index_seconds"],
        "db_growth_mb": benchmark["db_growth_mb"],
        "queries": benchmark["queries"],
        "validation": validation,
    }
    signature_payload = {
        "mode": summary["mode"],
        "rows": summary["rows"],
        "csv_paid_revenue": summary["csv_paid_revenue"],
        "sql_paid_revenue": summary["sql_paid_revenue"],
        "queries_equal": {
            name: item["rows_equal"] for name, item in summary["queries"].items()
        },
        "validation": summary["validation"],
    }
    summary["signature"] = build_signature(signature_payload)
    summary["reproducible_with_previous"] = (
        previous is not None
        and previous.get("signature") == summary["signature"]
    )

    BENCHMARK_SUMMARY_PATH.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print()
    print("-" * 70)
    print(f"Строк:          {summary['rows']:,}".replace(",", " "))
    print(f"Выручка CSV:    {summary['csv_paid_revenue']:,.2f}")
    print(f"Выручка SQL:    {summary['sql_paid_revenue']:,.2f}")
    for name, item in summary["queries"].items():
        print(
            f"{name}: {item['median_before_s']:.6f} -> "
            f"{item['median_after_s']:.6f} с (x{item['speedup_x']})"
        )
    print(f"Проверки: {validation['all_ok']} ({validation})")
    print(f"Итог: {BENCHMARK_SUMMARY_PATH.relative_to(ROOT)}")

    if not validation["all_ok"]:
        raise SystemExit("Проверки benchmark не пройдены")
    return summary


def main():
    parser = argparse.ArgumentParser(description="Конвейер аналитической системы")
    parser.add_argument(
        "--mode",
        choices=["daily", "benchmark", "all"],
        default="daily",
        help="daily — 100k и отчёт, benchmark — эксперимент 1M, all — оба режима",
    )
    args = parser.parse_args()

    config = load_config()
    if args.mode in {"daily", "all"}:
        run_daily(config)
    if args.mode in {"benchmark", "all"}:
        run_benchmark(config)


if __name__ == "__main__":
    main()
