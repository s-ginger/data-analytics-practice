import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
ROOT = BASE_DIR.parent

SALES_PATH = ROOT / "day06" / "data" / "sales_100k.csv"
CHARTS_06 = ROOT / "day06" / "charts"
METRICS_06 = ROOT / "day06" / "metrics.json"

CLEAN_PATH = ROOT / "day07" / "data" / "clean" / "sales.csv"
QUARANTINE_PATH = ROOT / "day07" / "data" / "clean" / "quarantine.csv"
REPORT_PATH = ROOT / "day07" / "reports" / "cleaning_report.json"

SEGMENTS_PATH = ROOT / "day08" / "data" / "segments.csv"
RULES_PATH = ROOT / "day08" / "data" / "segment_rules.csv"
THRESHOLDS_PATH = ROOT / "day08" / "data" / "threshold_comparison.csv"
CHARTS_08 = ROOT / "day08" / "charts"
METRICS_08 = ROOT / "day08" / "metrics.json"

BENCHMARK_SUMMARY = ROOT / "day09" / "results" / "benchmark_summary.csv"
BENCHMARK_RAW = ROOT / "day09" / "results" / "benchmark_raw.csv"
BENCHMARK_PLANS = ROOT / "day09" / "results" / "explain_plans.txt"
METRICS_09 = ROOT / "day09" / "metrics_benchmark.json"

FORECAST_PATH = ROOT / "day10" / "data" / "forecast_test.csv"
CHARTS_10 = ROOT / "day10" / "charts"
METRICS_10 = ROOT / "day10" / "metrics.json"

SUMMARY_PATH = BASE_DIR / "summary.json"
CONFIG_PATH = BASE_DIR / "config.json"

SEGMENT_COLORS = {
    "новый": "#10b981",
    "постоянный": "#3b82f6",
    "в зоне риска": "#ef4444",
    "прочий": "#8b5cf6",
}


def fmt(value, digits=0):
    return f"{value:,.{digits}f}".replace(",", " ")


@st.cache_data(show_spinner=False)
def load_csv(path_str, dates=()):
    path = Path(path_str)
    if not path.exists():
        return None
    return pd.read_csv(path, parse_dates=list(dates))


@st.cache_data(show_spinner=False)
def load_json(path_str):
    path = Path(path_str)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def show_image(path, caption):
    if path.exists():
        st.image(str(path), caption=caption, width="stretch")


st.set_page_config(page_title="Аналитика магазина — 100k", layout="wide")

st.title("Аналитика интернет-магазина")
st.caption(
    "Расширенная система дней 6–11: 100 000 продаж, очистка данных, RFM-сегментация, "
    "SQL-эксперимент на 1 000 000 строк и прогноз. Все данные синтетические."
)

if st.sidebar.button("Обновить данные", width="stretch"):
    st.cache_data.clear()
    st.rerun()

config = load_json(str(CONFIG_PATH)) or {}
summary = load_json(str(SUMMARY_PATH))

sales = load_csv(str(SALES_PATH), dates=["date"])
if sales is None:
    st.error(
        "Нет набора 100 000 продаж. Запустите:\n\n"
        "`python day11/pipeline.py --mode daily`"
    )
    st.stop()

sales["revenue"] = sales["price"] * sales["quantity"]

st.sidebar.header("Период и категории")
min_date = sales["date"].min().date()
max_date = sales["date"].max().date()
start_date = st.sidebar.date_input(
    "Начало периода", value=min_date, min_value=min_date, max_value=max_date
)
end_date = st.sidebar.date_input(
    "Конец периода", value=max_date, min_value=min_date, max_value=max_date
)
if start_date > end_date:
    st.sidebar.warning("Начало периода позже конца — даты поменяны местами.")
    start_date, end_date = end_date, start_date

categories = sorted(sales["category"].unique())
selected_categories = st.sidebar.multiselect(
    "Категории", categories, default=categories
)

st.sidebar.divider()
st.sidebar.caption(
    f"Seed: **{config.get('seed', '—')}** · "
    f"строк: **{fmt(len(sales))}**"
)

if selected_categories:
    mask = (
        sales["date"].dt.date.ge(start_date)
        & sales["date"].dt.date.le(end_date)
        & sales["category"].isin(selected_categories)
    )
    filtered = sales.loc[mask].copy()
else:
    filtered = sales.iloc[0:0].copy()

tab_overview, tab_quality, tab_clients, tab_sql, tab_forecast = st.tabs(
    ["Обзор", "Качество данных", "Клиенты", "SQL-эксперимент", "Прогноз"]
)

with tab_overview:
    if summary:
        with st.expander("Состояние конвейера и воспроизводимость"):
            validation = summary.get("validation", {})
            st.write(
                f"Подпись запуска: `{summary.get('signature', '—')[:16]}...` · "
                f"совпадает с предыдущим запуском: "
                f"**{summary.get('reproducible_with_previous', False)}**"
            )
            st.write(f"Все проверки пройдены: **{validation.get('all_ok', False)}**")
            st.json(validation)

    st.subheader("Ключевые показатели")
    st.caption(
        "Источник: day06/data/sales_100k.csv. Выручка = цена × количество "
        "только для оплаченных (paid) позиций."
    )

    if filtered.empty:
        st.warning(
            "Для выбранного периода и категорий нет данных. "
            "Измените фильтры в левой панели — остальные вкладки продолжают работать."
        )
    else:
        paid = filtered.loc[filtered["status"].eq("paid")].copy()
        orders = paid.groupby("order_id", as_index=False)["revenue"].sum()
        returned_share = (
            filtered["status"].eq("returned").mean() * 100 if len(filtered) else 0
        )

        col1, col2, col3, col4 = st.columns(4)
        col1.metric(
            "Общая выручка",
            f"{fmt(paid['revenue'].sum())} ₸",
            help="Сумма цена × количество по оплаченным строкам.",
        )
        col2.metric(
            "Оплаченные заказы",
            fmt(paid["order_id"].nunique()),
            help="Уникальные order_id среди оплаченных строк; всего в выборке "
            f"{fmt(filtered['order_id'].nunique())} заказов. Число строк не равно "
            "числу заказов: один заказ может содержать несколько товаров.",
        )
        col3.metric(
            "Клиенты",
            fmt(paid["customer_id"].nunique()),
            help="Уникальные customer_id среди оплаченных заказов.",
        )
        col4.metric(
            "Средний чек",
            f"{fmt(orders['revenue'].mean())} ₸",
            help="Средняя сумма одного заказа, а не одной строки.",
        )

        col1, col2, col3 = st.columns(3)
        col1.metric("Строк в выборке", fmt(len(filtered)))
        col2.metric(
            "Доля возвратов",
            f"{returned_share:.2f}%",
            help="Возвраты исключены из выручки.",
        )
        col3.metric("Товаров", fmt(filtered["product"].nunique()))

        st.divider()
        monthly = (
            paid.groupby(pd.Grouper(key="date", freq="MS"), as_index=False)[
                "revenue"
            ].sum()
        )
        category_revenue = (
            paid.groupby("category", as_index=False)["revenue"]
            .sum()
            .sort_values("revenue", ascending=False)
        )
        top_products = (
            paid.groupby("product", as_index=False)["revenue"]
            .sum()
            .sort_values("revenue", ascending=False)
            .head(10)
        )

        left, right = st.columns(2)
        with left:
            fig = px.bar(
                monthly,
                x="date",
                y="revenue",
                title="Помесячная выручка",
                labels={"date": "Месяц", "revenue": "Выручка, ₸"},
                color_discrete_sequence=["#3b82f6"],
            )
            st.plotly_chart(fig, width="stretch")
        with right:
            fig = px.pie(
                category_revenue,
                names="category",
                values="revenue",
                title="Доли категорий в выручке",
                hole=0.35,
            )
            st.plotly_chart(fig, width="stretch")

        left, right = st.columns(2)
        with left:
            fig = px.bar(
                top_products,
                x="revenue",
                y="product",
                orientation="h",
                title="Топ-10 товаров по выручке",
                labels={"product": "Товар", "revenue": "Выручка, ₸"},
                color_discrete_sequence=["#10b981"],
            )
            fig.update_layout(yaxis={"categoryorder": "total ascending"})
            st.plotly_chart(fig, width="stretch")
        with right:
            fig = px.histogram(
                orders,
                x="revenue",
                nbins=60,
                title="Распределение суммы заказа",
                labels={"revenue": "Сумма заказа, ₸", "count": "Заказов"},
                color_discrete_sequence=["#8b5cf6"],
            )
            st.plotly_chart(fig, width="stretch")

        st.subheader("Таблица продаж")
        st.caption(
            f"Показаны первые 1 000 из {fmt(len(filtered))} строк. "
            "CSV выгружает всю выборку."
        )
        table = filtered.sort_values("date").head(1000).copy()
        table["date"] = table["date"].dt.strftime("%Y-%m-%d")
        table = table.rename(
            columns={
                "sale_id": "sale_id",
                "order_id": "order_id",
                "customer_id": "customer_id",
                "product_id": "product_id",
                "product": "Товар",
                "category": "Категория",
                "date": "Дата",
                "quantity": "Кол-во",
                "price": "Цена, ₸",
                "status": "Статус",
                "revenue": "Выручка, ₸",
            }
        )
        st.dataframe(table, width="stretch", hide_index=True)

        csv = filtered.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            "Скачать CSV выборки",
            csv,
            file_name="sales_100k_filtered.csv",
            mime="text/csv",
        )

        with st.expander("Иллюстрации Matplotlib (день 6)"):
            show_image(CHARTS_06 / "monthly.png", "Помесячная выручка")
            show_image(CHARTS_06 / "categories.png", "Доли категорий")

with tab_quality:
    st.subheader("Качество данных и очистка")
    report = load_json(str(REPORT_PATH))
    if report is None:
        st.info("Отчёт очистки не найден. Запустите `python day07/clean_sales.py`.")
    else:
        st.caption(
            "Источник: day07/reports/cleaning_report.json. Сырой файл не "
            "перезаписывается, каждая входная строка получает исход."
        )
        input_rows = report["input_rows"]
        clean_rows = report["clean_rows"]
        duplicate_rows = report["duplicate_rows"]
        quarantine_rows = report["quarantine_rows"]
        rejected = duplicate_rows + quarantine_rows
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Входные строки", fmt(input_rows))
        col2.metric("Чистые", fmt(clean_rows), help="Прошли все проверки.")
        col3.metric("Дубликаты", fmt(duplicate_rows), help="Удалены по sale_id.")
        col4.metric(
            "Карантин",
            fmt(quarantine_rows),
            help="Недостоверные строки с указанной причиной.",
        )
        st.metric(
            "Доля отклонённых строк",
            f"{rejected / input_rows * 100:.2f}%",
            help="Дубликаты + карантин от всех входных строк.",
        )
        st.success(f"Баланс строк: {report['balance']} · OK={report['balance_ok']}")

        reasons = pd.DataFrame(
            [
                {"reason": key, "rows": value}
                for key, value in report["by_reason"].items()
            ]
        ).sort_values("rows", ascending=False)
        left, right = st.columns([3, 2])
        with left:
            fig = px.bar(
                reasons,
                x="rows",
                y="reason",
                orientation="h",
                title="Причины отклонения",
                labels={"rows": "Строк", "reason": "Причина"},
                color_discrete_sequence=["#ef4444"],
            )
            fig.update_layout(yaxis={"categoryorder": "total ascending"})
            st.plotly_chart(fig, width="stretch")
        with right:
            metrics06 = load_json(str(METRICS_06))
            metrics08 = load_json(str(METRICS_08))
            if metrics06 and metrics08:
                before = metrics06["paid_revenue"]
                after = metrics08["paid_revenue"]
                st.metric(
                    "Выручка до внесения ошибок",
                    f"{fmt(before)} ₸",
                    help="Сгенерированный оплаченный набор дня 6.",
                )
                st.metric(
                    "Выручка после очистки",
                    f"{fmt(after)} ₸",
                    help="Очищенный набор; это не «истинная» выручка, а оценка "
                    "без отброшенных и дублированных строк.",
                )
                st.metric(
                    "Расхождение",
                    f"{(after - before) / before * 100:+.2f}%",
                    help="Отрицательное значение — потеря строк при очистке.",
                )
            st.download_button(
                "Скачать отчёт JSON",
                json.dumps(report, ensure_ascii=False, indent=2).encode("utf-8"),
                file_name="cleaning_report.json",
                mime="application/json",
            )

        with st.expander("Правила очистки"):
            for rule in report.get("rules", []):
                st.write(f"- {rule}")

        quarantine = load_csv(str(QUARANTINE_PATH))
        if quarantine is not None and not quarantine.empty:
            st.subheader("Пример карантина")
            st.caption("Синтетические данные; реальные персональные данные не используются.")
            st.dataframe(quarantine.head(50), width="stretch", hide_index=True)

with tab_clients:
    st.subheader("RFM-сегментация клиентов")
    segments = load_csv(str(SEGMENTS_PATH))
    metrics08 = load_json(str(METRICS_08))
    if segments is None or metrics08 is None:
        st.info("Сегменты не найдены. Запустите `python day08/segment.py`.")
    else:
        st.caption(
            f"Источник: day08/data/segments.csv. Дата наблюдения "
            f"{metrics08['as_of']}, порог зоны риска "
            f"{metrics08['risk_threshold_days']} дней."
        )
        all_segments = ["новый", "постоянный", "в зоне риска", "прочий"]
        chosen = st.multiselect(
            "Фильтр сегментов", all_segments, default=all_segments
        )
        view = segments.loc[segments["segment"].isin(chosen)].copy()

        if view.empty:
            st.warning("Сегменты не выбраны — таблицы и графики пусты.")
        else:
            revenue = view["monetary"].sum()
            orders = view["frequency"].sum()
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Клиенты", fmt(len(view)))
            col2.metric("Выручка", f"{fmt(revenue)} ₸")
            col3.metric("Средний чек", f"{fmt(revenue / orders)} ₸")
            col4.metric(
                "Средний Recency", f"{fmt(view['recency'].mean(), 1)} дн."
            )

            left, right = st.columns(2)
            with left:
                by_segment = (
                    view.groupby("segment", as_index=False)
                    .agg(customers=("customer_id", "size"), revenue=("monetary", "sum"))
                )
                fig = px.bar(
                    by_segment,
                    x="segment",
                    y="customers",
                    title="Клиенты по сегментам",
                    labels={"segment": "Сегмент", "customers": "Клиентов"},
                    color="segment",
                    color_discrete_map=SEGMENT_COLORS,
                )
                fig.update_layout(showlegend=False)
                st.plotly_chart(fig, width="stretch")
            with right:
                fig = px.scatter(
                    view,
                    x="recency",
                    y="monetary",
                    color="segment",
                    title="Recency — Monetary",
                    labels={
                        "recency": "Recency, дней",
                        "monetary": "Monetary, ₸",
                        "segment": "Сегмент",
                    },
                    color_discrete_map=SEGMENT_COLORS,
                    opacity=0.55,
                )
                fig.update_yaxes(type="log")
                st.plotly_chart(fig, width="stretch")

            rules = load_csv(str(RULES_PATH))
            thresholds = load_csv(str(THRESHOLDS_PATH))
            left, right = st.columns(2)
            with left:
                st.subheader("Таблица правил")
                if rules is not None:
                    st.dataframe(rules, width="stretch", hide_index=True)
            with right:
                st.subheader("Сравнение порога зоны риска")
                if thresholds is not None:
                    st.dataframe(thresholds, width="stretch", hide_index=True)

            st.subheader("Клиенты")
            st.dataframe(view.head(1000), width="stretch", hide_index=True)
            csv = view.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                "Скачать сегменты CSV",
                csv,
                file_name="segments_filtered.csv",
                mime="text/csv",
            )

            with st.expander("Иллюстрации Matplotlib (день 8)"):
                show_image(CHARTS_08 / "segments.png", "Сегменты")
                show_image(
                    CHARTS_08 / "recency_monetary.png",
                    "Recency — Monetary",
                )

with tab_sql:
    st.subheader("Эксперимент SQL на 1 000 000 строк")
    benchmark = load_csv(str(BENCHMARK_SUMMARY))
    metrics09 = load_json(str(METRICS_09))
    if benchmark is None or metrics09 is None:
        st.info(
            "Результатов бенчмарка нет. Запустите "
            "`python day11/pipeline.py --mode benchmark`."
        )
    else:
        st.caption(
            "Источник: day09/results/benchmark_summary.csv и explain_plans.txt. "
            "Медиана по 5 запускам на одной и той же базе."
        )
        col1, col2, col3 = st.columns(3)
        col1.metric(
            "Строк в базе",
            fmt(config.get("n_rows_benchmark", 1_000_000)),
            help="Отдельная база day09/data/shop_large.db, shop.db не затрагивается.",
        )
        col2.metric("Размер базы", f"{metrics09['db_size_mb_after_index']} МБ")
        col3.metric(
            "Рост от индекса", f"+{metrics09['db_growth_mb']} МБ"
        )

        table = benchmark[
            ["query", "median_before_s", "median_after_s", "speedup_x", "rows_equal"]
        ].rename(
            columns={
                "query": "Запрос",
                "median_before_s": "До индекса, с",
                "median_after_s": "После индекса, с",
                "speedup_x": "Ускорение",
                "rows_equal": "Результат совпал",
            }
        )
        st.dataframe(table, width="stretch", hide_index=True)

        raw = load_csv(str(BENCHMARK_RAW))
        if raw is not None:
            fig = px.bar(
                raw,
                x="query",
                y="seconds",
                color="phase",
                barmode="group",
                title="Пять измерений до и после индекса",
                labels={
                    "query": "Запрос",
                    "seconds": "Время, с",
                    "phase": "Фаза",
                },
            )
            st.plotly_chart(fig, width="stretch")

        for row in benchmark.itertuples():
            if row.speedup_x and row.speedup_x >= 1:
                st.success(
                    f"{row.query}: ускорение x{row.speedup_x} "
                    f"({row.median_before_s:.6f} → {row.median_after_s:.6f} с)"
                )
            else:
                st.warning(
                    f"{row.query}: индекс замедлил запрос "
                    f"({row.median_before_s:.6f} → {row.median_after_s:.6f} с). "
                    "Статус paid покрывает около 90% строк — низкая селективность."
                )

        st.caption(
            "Компромисс: индекс ускоряет селективное чтение, но занимает место "
            "и замедляет вставку. EXPLAIN QUERY PLAN показывает план, а не время."
        )
        if BENCHMARK_PLANS.exists():
            with st.expander("EXPLAIN QUERY PLAN"):
                st.code(BENCHMARK_PLANS.read_text(encoding="utf-8"), language="text")

with tab_forecast:
    st.subheader("Прогноз продаж")
    forecast = load_csv(str(FORECAST_PATH), dates=["date"])
    metrics10 = load_json(str(METRICS_10))
    if forecast is None or metrics10 is None:
        st.info("Прогноза нет. Запустите `python day10/forecast.py`.")
    else:
        st.warning(
            "Прогноз построен на синтетических данных. Это учебная оценка, "
            "а не обещание будущей выручки."
        )
        col1, col2, col3 = st.columns(3)
        col1.metric(
            "Тестовая выборка",
            f"{metrics10['test_days']} дней",
            help="Последние 30 дней; обучение — более ранние дни.",
        )
        col2.metric(
            "Выбранная модель",
            metrics10["chosen_model"],
            help=metrics10["chosen_model_description"],
        )
        col3.metric(
            "MAE выбранной модели",
            f"{fmt(metrics10['mae'][metrics10['chosen_model']])} ₸",
            help="Среднее абсолютное отклонение на тесте.",
        )

        mae_table = pd.DataFrame(
            [
                {"model": name, "description": metrics10["models"][name], "mae": value}
                for name, value in metrics10["mae"].items()
            ]
        )
        st.dataframe(
            mae_table.rename(
                columns={"model": "Модель", "description": "Описание", "mae": "MAE, ₸"}
            ),
            width="stretch",
            hide_index=True,
        )

        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=forecast["date"],
                y=forecast["actual"],
                mode="lines+markers",
                name="Факт",
                line={"color": "#111827"},
            )
        )
        colors = {
            "baseline_shift7": "#ef4444",
            "moving_avg_7": "#3b82f6",
            "moving_avg_14": "#10b981",
        }
        for name in metrics10["models"]:
            fig.add_trace(
                go.Scatter(
                    x=forecast["date"],
                    y=forecast[name],
                    mode="lines",
                    name=f"{name} (MAE {fmt(metrics10['mae'][name])})",
                    line={"color": colors.get(name)},
                )
            )
        fig.update_layout(
            title="Факт и прогнозы за последние 30 дней",
            xaxis_title="Дата",
            yaxis_title="Выручка, ₸",
            legend={"orientation": "h"},
        )
        st.plotly_chart(fig, width="stretch")

        st.info(
            f"Прогноз на {metrics10['next_date']} "
            f"(один день вперёд): {fmt(metrics10['chosen_next_forecast'])} ₸. "
            "Случайное перемешивание здесь неверно: оно создало бы утечку будущего "
            "в обучающую выборку."
        )

        left, right = st.columns(2)
        with left:
            show_image(CHARTS_10 / "weekday.png", "Средняя выручка по дням недели")
        with right:
            show_image(CHARTS_10 / "monthly.png", "Средняя выручка по месяцам")

with st.sidebar:
    st.divider()
    st.caption(
        "Данные загружаются из файлов, созданным конвейером. "
        "Показатели пересчитываются при изменении фильтров. "
        "Кнопка «Обновить данные» сбрасывает кэш."
    )
