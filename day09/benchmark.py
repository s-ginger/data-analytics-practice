import json
import sqlite3
import statistics
import time
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "shop_large.db"
RESULTS_DIR = BASE_DIR / "results"
RAW_PATH = RESULTS_DIR / "benchmark_raw.csv"
SUMMARY_PATH = RESULTS_DIR / "benchmark_summary.csv"
PLANS_PATH = RESULTS_DIR / "explain_plans.txt"
METRICS_PATH = BASE_DIR / "metrics_benchmark.json"

REPEATS = 5
INDEX_SQL = "CREATE INDEX IF NOT EXISTS idx_sales_status_date ON sales_large(status, date)"

QUERIES = {
    "broad_status_date": (
        "SELECT category, SUM(price * quantity) AS revenue "
        "FROM sales_large "
        "WHERE status = 'paid' AND date >= '2025-07-01' "
        "GROUP BY category ORDER BY revenue DESC"
    ),
    "selective_7_days": (
        "SELECT category, SUM(price * quantity) AS revenue "
        "FROM sales_large "
        "WHERE status = 'paid' AND date >= '2025-03-01' AND date < '2025-03-08' "
        "GROUP BY category ORDER BY revenue DESC"
    ),
}


def measure(con, sql):
    times = []
    rows = None
    for _ in range(REPEATS):
        started = time.perf_counter()
        rows = con.execute(sql).fetchall()
        times.append(time.perf_counter() - started)
    return rows, times


def explain(con, sql):
    return [tuple(row) for row in con.execute("EXPLAIN QUERY PLAN " + sql).fetchall()]


def main():
    if not DB_PATH.exists():
        print("Нет базы. Сначала запустите: python day09/load_million.py")
        return

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as con:
        con.isolation_level = None
        con.execute("DROP INDEX IF EXISTS idx_sales_status_date")
        con.execute("VACUUM")
        db_size_before = DB_PATH.stat().st_size

        before = {}
        before_plans = {}
        for name, sql in QUERIES.items():
            rows, times = measure(con, sql)
            before[name] = {"rows": rows, "times": times}
            before_plans[name] = explain(con, sql)

        index_started = time.perf_counter()
        con.execute(INDEX_SQL)
        index_seconds = time.perf_counter() - index_started

        after = {}
        after_plans = {}
        for name, sql in QUERIES.items():
            rows, times = measure(con, sql)
            after[name] = {"rows": rows, "times": times}
            after_plans[name] = explain(con, sql)

    db_size_after = DB_PATH.stat().st_size

    raw_rows = []
    summary_rows = []
    for name in QUERIES:
        if before[name]["rows"] != after[name]["rows"]:
            raise ValueError(f"Результаты запроса {name} изменились после индекса")
        for phase, data in (("before", before[name]), ("after", after[name])):
            for run, seconds in enumerate(data["times"], start=1):
                raw_rows.append(
                    {"query": name, "phase": phase, "run": run, "seconds": round(seconds, 6)}
                )
        median_before = statistics.median(before[name]["times"])
        median_after = statistics.median(after[name]["times"])
        summary_rows.append(
            {
                "query": name,
                "median_before_s": round(median_before, 6),
                "median_after_s": round(median_after, 6),
                "speedup_x": round(median_before / median_after, 2)
                if median_after
                else None,
                "rows_equal": before[name]["rows"] == after[name]["rows"],
                "plan_before": " | ".join(map(str, before_plans[name])),
                "plan_after": " | ".join(map(str, after_plans[name])),
            }
        )

    pd.DataFrame(raw_rows).to_csv(RAW_PATH, index=False)
    pd.DataFrame(summary_rows).to_csv(SUMMARY_PATH, index=False)

    plan_lines = []
    for name in QUERIES:
        plan_lines.append(f"=== {name} ===")
        plan_lines.append("--- до индекса ---")
        plan_lines.extend(str(row) for row in before_plans[name])
        plan_lines.append("--- после индекса ---")
        plan_lines.extend(str(row) for row in after_plans[name])
        plan_lines.append("")
    PLANS_PATH.write_text("\n".join(plan_lines), encoding="utf-8")

    metrics = {
        "repeats": REPEATS,
        "index_sql": INDEX_SQL,
        "index_seconds": round(index_seconds, 3),
        "db_size_mb_before_index": round(db_size_before / 1024 ** 2, 2),
        "db_size_mb_after_index": round(db_size_after / 1024 ** 2, 2),
        "db_growth_mb": round((db_size_after - db_size_before) / 1024 ** 2, 2),
        "queries": {
            row["query"]: {
                "median_before_s": row["median_before_s"],
                "median_after_s": row["median_after_s"],
                "speedup_x": row["speedup_x"],
                "rows_equal": row["rows_equal"],
            }
            for row in summary_rows
        },
        "raw_csv": str(RAW_PATH.relative_to(BASE_DIR.parent)),
        "summary_csv": str(SUMMARY_PATH.relative_to(BASE_DIR.parent)),
        "plans_file": str(PLANS_PATH.relative_to(BASE_DIR.parent)),
    }
    METRICS_PATH.write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("=" * 64)
    print("БЕНЧМАРК SQL ДО И ПОСЛЕ ИНДЕКСА")
    print("=" * 64)
    print(f"Повторов на запрос: {REPEATS}")
    print(f"Создание индекса:   {index_seconds:.3f} сек")
    print(
        f"Размер базы:        {metrics['db_size_mb_before_index']} -> "
        f"{metrics['db_size_mb_after_index']} МБ "
        f"(+{metrics['db_growth_mb']} МБ)"
    )
    print()
    for row in summary_rows:
        print(f"Запрос: {row['query']}")
        print(f"  До индекса:    {row['median_before_s']:.6f} с")
        print(f"  После индекса: {row['median_after_s']:.6f} с")
        print(f"  Ускорение:     x{row['speedup_x']}")
        print(f"  Результат совпал: {row['rows_equal']}")
        print(f"  План после: {row['plan_after']}")
    print()
    broad = metrics["queries"]["broad_status_date"]["speedup_x"]
    selective = metrics["queries"]["selective_7_days"]["speedup_x"]

    def describe(name, speedup):
        if speedup >= 1:
            return f"«{name}» ускорился в x{speedup}"
        return f"«{name}» замедлился в x{round(1 / speedup, 2)}"

    print("Вывод:")
    print(f"  {describe('широкий запрос', broad)}.")
    print(f"  {describe('селективный 7-дневный запрос', selective)}.")
    if broad < 1:
        print(
            "  Селективный фильтр выигрывает от индекса (status, date). У широкого "
            "запроса статус 'paid' покрывает около 90% строк: индексу приходится "
            "читать почти всю таблицу, поэтому он может быть медленнее полного "
            "сканирования. Это пример низкой селективности фильтра."
        )
    else:
        print("  Индекс (status, date) помогает фильтрации по дате и статусу.")
    print(
        "  Компромисс: индекс занимает место на диске и замедляет вставку, "
        "поэтому его нужно создавать под конкретные запросы."
    )
    print(f"  Сырые измерения: {metrics['raw_csv']}")
    print(f"  Планы EXPLAIN:   {metrics['plans_file']}")


if __name__ == "__main__":
    main()
