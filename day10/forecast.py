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

TEST_DAYS = 30
MODELS = {
    "baseline_shift7": "завтра как 7 дней назад",
    "moving_avg_7": "среднее предыдущих 7 дней",
    "moving_avg_14": "среднее предыдущих 14 дней",
}
WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
MONTHS = ["Янв", "Фев", "Мар", "Апр", "Май", "Июн", "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек"]


def build_daily():
    sales = pd.read_csv(CLEAN_PATH, parse_dates=["date"])
    sales = sales.loc[sales["status"].eq("paid")].copy()
    sales["revenue"] = sales["price"] * sales["quantity"]
    return sales.groupby(sales["date"].dt.normalize())["revenue"].sum().asfreq(
        "D", fill_value=0
    )


def build_forecasts(daily):
    baseline = daily.shift(7).reindex(daily.index)
    ma7 = daily.shift(1).rolling(7).mean().reindex(daily.index)
    ma14 = daily.shift(1).rolling(14).mean().reindex(daily.index)
    return {
        "baseline_shift7": baseline,
        "moving_avg_7": ma7,
        "moving_avg_14": ma14,
    }


def save_bar(series, title, xlabel, ylabel, name):
    fig, ax = plt.subplots(figsize=(10, 5))
    series.plot(kind="bar", ax=ax, color="#3b82f6")
    ax.set_title(title)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.tick_params(axis="x", rotation=30)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    path = CHARTS_DIR / name
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return f"day10/charts/{name}"


def main():
    if not CLEAN_PATH.exists():
        print("Нет очищенного файла. Сначала выполните день 7.")
        return

    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    daily = build_daily()
    forecasts = build_forecasts(daily)
    train, test = daily.iloc[:-TEST_DAYS], daily.iloc[-TEST_DAYS:]

    if len(test) != TEST_DAYS:
        raise ValueError("Тестовая выборка должна содержать 30 дней")

    table = pd.DataFrame({"actual": test})
    for name in MODELS:
        table[name] = forecasts[name].reindex(test.index)
        if table[name].isna().any():
            raise ValueError(f"В прогнозах модели {name} есть NaN")
        table[f"error_{name}"] = table[name] - table["actual"]

    maes = {
        name: float(np.mean(np.abs(table[f"error_{name}"])))
        for name in MODELS
    }
    chosen = min(maes, key=maes.get)

    next_date = daily.index[-1] + pd.Timedelta(days=1)
    next_forecasts = {
        "baseline_shift7": float(daily.iloc[-7]),
        "moving_avg_7": float(daily.iloc[-7:].mean()),
        "moving_avg_14": float(daily.iloc[-14:].mean()),
    }
    chosen_next = next_forecasts[chosen]

    export = table.reset_index().rename(columns={"index": "date"})
    export["date"] = pd.to_datetime(export["date"]).dt.strftime("%Y-%m-%d")
    for name in MODELS:
        export[name] = export[name].round(2)
        export[f"error_{name}"] = export[f"error_{name}"].round(2)
    export["actual"] = export["actual"].round(2)
    export.to_csv(DATA_DIR / "forecast_test.csv", index=False)

    fig, ax = plt.subplots(figsize=(12, 6))
    ax.plot(test.index, test.values, marker="o", color="#111827", label="Факт")
    colors = {
        "baseline_shift7": "#ef4444",
        "moving_avg_7": "#3b82f6",
        "moving_avg_14": "#10b981",
    }
    for name in MODELS:
        ax.plot(
            test.index,
            table[name].values,
            marker=".",
            alpha=0.8,
            color=colors[name],
            label=f"{MODELS[name]} (MAE {maes[name]:,.0f})",
        )
    ax.set_title("Факт и прогнозы за последние 30 дней")
    ax.set_xlabel("Дата")
    ax.set_ylabel("Выручка, тенге")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    forecast_path = CHARTS_DIR / "forecast.png"
    fig.savefig(forecast_path, dpi=150, bbox_inches="tight")
    plt.close(fig)

    weekday_mean = daily.groupby(daily.index.day_of_week).mean().reindex(range(7))
    weekday_mean.index = WEEKDAYS
    weekday_path = save_bar(
        weekday_mean,
        "Средняя дневная выручка по дням недели",
        "День недели",
        "Средняя выручка, тенге",
        "weekday.png",
    )

    month_mean = daily.groupby(daily.index.month).mean()
    month_mean.index = [MONTHS[int(month) - 1] for month in month_mean.index]
    month_path = save_bar(
        month_mean,
        "Средняя дневная выручка по месяцам",
        "Месяц",
        "Средняя выручка, тенге",
        "monthly.png",
    )

    best_weekday = weekday_mean.idxmax()
    worst_weekday = weekday_mean.idxmin()
    best_month = month_mean.idxmax()
    worst_month = month_mean.idxmin()

    metrics = {
        "test_days": int(len(test)),
        "train_days": int(len(train)),
        "models": MODELS,
        "mae": {name: round(value, 2) for name, value in maes.items()},
        "chosen_model": chosen,
        "chosen_model_description": MODELS[chosen],
        "next_date": next_date.strftime("%Y-%m-%d"),
        "next_forecasts": {name: round(value, 2) for name, value in next_forecasts.items()},
        "chosen_next_forecast": round(chosen_next, 2),
        "weekday_mean": {
            name: round(float(value), 2) for name, value in weekday_mean.items()
        },
        "month_mean": {
            name: round(float(value), 2) for name, value in month_mean.items()
        },
        "charts": {
            "forecast": "day10/charts/forecast.png",
            "weekday": weekday_path,
            "monthly": month_path,
        },
        "caveat": "Прогноз построен на синтетических данных и не является "
        "обещанием будущей выручки.",
    }
    (BASE_DIR / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("=" * 64)
    print("ПРОГНОЗ ПРОДАЖ")
    print("=" * 64)
    print(f"Обучающая часть: {len(train)} дней, тест: {len(test)} дней")
    print("MAE моделей на последних 30 днях:")
    for name in MODELS:
        print(f"  {name:<18} {maes[name]:>14,.0f} тенге  ({MODELS[name]})")
    print(f"Выбрана модель: {chosen} — {MODELS[chosen]}")
    print()
    print(f"Прогноз на {metrics['next_date']} (один день вперёд):")
    for name, value in next_forecasts.items():
        print(f"  {name:<18} {value:>14,.0f} тенге")
    print(f"  Выбранная оценка: {chosen_next:,.0f} тенге")
    print()
    print(
        f"Дни недели: максимум {best_weekday} ({weekday_mean.max():,.0f} тенге), "
        f"минимум {worst_weekday} ({weekday_mean.min():,.0f} тенге)."
    )
    print(
        f"Месяцы: максимум {best_month} ({month_mean.max():,.0f} тенге), "
        f"минимум {worst_month} ({month_mean.min():,.0f} тенге)."
    )
    print(
        "Закономерности выражены слабо — это ожидаемо для синтетических данных. "
        "Случайная разбивка здесь неверна: она перемешала бы прошлое и будущее."
    )
    print()
    print("Сохранено:")
    for path in metrics["charts"].values():
        print(f"  {path}")
    print("  day10/data/forecast_test.csv")


if __name__ == "__main__":
    main()
