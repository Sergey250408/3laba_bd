"""
Лабораторная работа: Task 3. Postgre

Готовый Python-скрипт для VS Code и Docker.
Он подключается к демонстрационной БД demo, выполняет задания 1-10
и дополнительное задание с тремя аналитическими SQL-запросами.

Запуск локально:
    python lab_postgres_task3_local.py

Запуск через Docker:
    docker compose run --rm lab
"""

from __future__ import annotations

import os
import sys
import time
from contextlib import contextmanager
from typing import Any, Dict, Iterable, List, Optional, Tuple
from pathlib import Path

import pandas as pd
import psycopg2
from psycopg2 import sql

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None


if load_dotenv is not None:
    load_dotenv(override=True)


DB_CONFIG = {
    "host": os.getenv("POSTGRESQL_HOST", "localhost"),
    "port": int(os.getenv("POSTGRESQL_PORT", "5433")),
    "dbname": os.getenv("POSTGRESQL_DB", "demo"),
    "user": os.getenv("POSTGRESQL_USER", "lab_user"),
    "password": os.getenv("POSTGRESQL_PASSWORD", "lab_password"),
    "connect_timeout": int(os.getenv("POSTGRESQL_CONNECT_TIMEOUT", "10")),
}

RUN_EXPLAIN_ANALYZE = os.getenv("RUN_EXPLAIN_ANALYZE", "1") == "1"


TABLE_DESCRIPTIONS: Dict[str, str] = {
    "aircrafts_data": "Справочник моделей воздушных судов: код самолёта, модель в JSON-формате, максимальная дальность полёта.",
    "airports_data": "Справочник аэропортов: код, название, город, координаты и часовой пояс.",
    "boarding_passes": "Посадочные талоны: связь билета и рейса, номер посадки и назначенное место.",
    "bookings": "Бронирования: код бронирования, дата бронирования и итоговая сумма заказа.",
    "flights": "Рейсы: номер рейса, расписание и фактическое время вылета/прилёта, аэропорты, статус и самолёт.",
    "seats": "Схема мест в самолётах: код самолёта, номер места, класс/тариф обслуживания.",
    "ticket_flights": "Перелёты в составе билетов: билет, рейс, тариф и стоимость сегмента.",
    "tickets": "Билеты пассажиров: номер билета, бронирование, пассажир и контактные данные.",
    "departments": "Учебный справочник подразделений: идентификатор подразделения, название, руководитель.",
    "department": "Учебный справочник подразделений, дублирующий/альтернативный набор HR-данных.",
    "employees": "Учебный справочник сотрудников: сотрудник, должность, зарплата, руководитель и подразделение.",
    "employee": "Учебный справочник сотрудников, дублирующий/альтернативный набор HR-данных.",
}


def print_header(title: str) -> None:
    line = "=" * len(title)
    print(f"\n{line}\n{title}\n{line}")


def print_subheader(title: str) -> None:
    print(f"\n--- {title} ---")


@contextmanager
def get_connection():
    conn = None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        with conn.cursor() as cur:
            cur.execute("SET search_path TO bookings, public;")
        yield conn
    finally:
        if conn is not None:
            conn.close()


def read_df(conn, query: str, params: Optional[Iterable[Any]] = None) -> pd.DataFrame:
    """Выполнить SELECT-запрос и вернуть результат как DataFrame."""
    clean_query = query.strip().rstrip(";")
    return pd.read_sql_query(clean_query, conn, params=params)


def print_df(title: str, df: pd.DataFrame, max_rows: int = 25) -> None:
    print_subheader(title)
    if df.empty:
        print("Нет строк в результате.")
        return
    if len(df) > max_rows:
        print(df.head(max_rows).to_markdown(index=False))
        print(f"... показано {max_rows} из {len(df)} строк")
    else:
        print(df.to_markdown(index=False))


def execute_scalar(conn, query: str, params: Optional[Iterable[Any]] = None) -> Any:
    with conn.cursor() as cur:
        cur.execute(query, params)
        row = cur.fetchone()
        return row[0] if row else None


def list_public_tables(conn) -> List[str]:
    query = """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_type = 'BASE TABLE'
        ORDER BY table_name;
    """
    return read_df(conn, query)["table_name"].tolist()


def table_columns(conn, table_name: str) -> pd.DataFrame:
    query = """
        SELECT
            ordinal_position,
            column_name,
            data_type,
            udt_name,
            is_nullable
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = %s
        ORDER BY ordinal_position;
    """
    return read_df(conn, query, [table_name])


def count_rows(conn, table_name: str) -> int:
    query = sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(table_name))
    return int(execute_scalar(conn, query.as_string(conn)))


def timed_query(conn, title: str, query: str) -> Tuple[pd.DataFrame, float]:
    start = time.perf_counter()
    df = read_df(conn, query)
    elapsed = time.perf_counter() - start
    print_df(f"{title} | время Python-замера: {elapsed:.6f} сек.", df)
    return df, elapsed


def explain_analyze(conn, title: str, query: str, max_lines: int = 80) -> None:
    """Печать EXPLAIN ANALYZE для SELECT-запроса."""
    if not RUN_EXPLAIN_ANALYZE:
        print_subheader(f"{title}: EXPLAIN ANALYZE пропущен")
        print("RUN_EXPLAIN_ANALYZE=0")
        return

    clean_query = query.strip().rstrip(";")
    explain_query = "EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) " + clean_query
    with conn.cursor() as cur:
        cur.execute(explain_query)
        rows = [row[0] for row in cur.fetchall()]

    print_subheader(title)
    for line in rows[:max_lines]:
        print(line)
    if len(rows) > max_lines:
        print(f"... показано {max_lines} из {len(rows)} строк EXPLAIN")


# ----------------------------- SQL-запросы -----------------------------

QUERY_FARE_CONDITIONS = """
SELECT DISTINCT fare_conditions
FROM (
    SELECT fare_conditions FROM seats
    UNION
    SELECT fare_conditions FROM ticket_flights
) AS fare_source
ORDER BY fare_conditions;
"""

QUERY_REVENUE_BY_FARE = """
SELECT
    fare_conditions,
    SUM(amount)::numeric(14, 2) AS total_revenue
FROM ticket_flights
GROUP BY fare_conditions
ORDER BY total_revenue DESC;
"""

QUERY_MAX_REVENUE_FARE = """
WITH revenue_by_fare AS (
    SELECT
        fare_conditions,
        SUM(amount)::numeric(14, 2) AS total_revenue
    FROM ticket_flights
    GROUP BY fare_conditions
), max_revenue AS (
    SELECT MAX(total_revenue) AS max_total_revenue
    FROM revenue_by_fare
)
SELECT r.fare_conditions, r.total_revenue
FROM revenue_by_fare AS r
JOIN max_revenue AS m
  ON r.total_revenue = m.max_total_revenue
ORDER BY r.fare_conditions;
"""

QUERY_MIN_RANGE_AIRCRAFT_ORDER_BY = """
SELECT
    aircraft_code,
    COALESCE(model ->> 'ru', model ->> 'en', model::text) AS aircraft_model,
    "range" AS max_range
FROM aircrafts_data
ORDER BY "range" ASC
LIMIT 1;
"""

QUERY_MIN_RANGE_AIRCRAFT_SUBQUERY = """
SELECT
    aircraft_code,
    COALESCE(model ->> 'ru', model ->> 'en', model::text) AS aircraft_model,
    "range" AS max_range
FROM aircrafts_data
WHERE "range" = (SELECT MIN("range") FROM aircrafts_data)
ORDER BY aircraft_code;
"""

QUERY_FLIGHTS_WITH_MAX_DURATION = """
WITH durations AS (
    SELECT
        flight_id,
        scheduled_arrival - scheduled_departure AS duration
    FROM flights
), max_duration AS (
    SELECT MAX(duration) AS duration
    FROM durations
)
SELECT
    COUNT(*) AS flights_with_max_duration,
    (SELECT duration FROM max_duration)::text AS max_duration
FROM durations AS d
JOIN max_duration AS m
  ON d.duration = m.duration;
"""

QUERY_ROUTES_WITH_GLOBAL_MAX_DURATION = """
WITH route_durations AS (
    SELECT
        departure_airport,
        arrival_airport,
        MAX(scheduled_arrival - scheduled_departure) AS duration
    FROM flights
    GROUP BY departure_airport, arrival_airport
), max_duration AS (
    SELECT MAX(duration) AS duration
    FROM route_durations
)
SELECT
    rd.duration::text AS duration,
    dep.airport_code AS departure_airport_code,
    COALESCE(dep.airport_name ->> 'ru', dep.airport_name ->> 'en') AS departure_airport_name,
    COALESCE(dep.city ->> 'ru', dep.city ->> 'en') AS departure_city,
    arr.airport_code AS arrival_airport_code,
    COALESCE(arr.airport_name ->> 'ru', arr.airport_name ->> 'en') AS arrival_airport_name,
    COALESCE(arr.city ->> 'ru', arr.city ->> 'en') AS arrival_city
FROM route_durations AS rd
JOIN max_duration AS md
  ON rd.duration = md.duration
JOIN airports_data AS dep
  ON dep.airport_code = rd.departure_airport
JOIN airports_data AS arr
  ON arr.airport_code = rd.arrival_airport
ORDER BY rd.duration DESC, departure_city, arrival_city;
"""

QUERY_BUSIEST_AIRPORTS = """
WITH dep AS (
    SELECT departure_airport AS airport_code, COUNT(*) AS departures
    FROM flights
    GROUP BY departure_airport
), arr AS (
    SELECT arrival_airport AS airport_code, COUNT(*) AS arrivals
    FROM flights
    GROUP BY arrival_airport
), load_by_airport AS (
    SELECT
        COALESCE(dep.airport_code, arr.airport_code) AS airport_code,
        COALESCE(dep.departures, 0) AS departures,
        COALESCE(arr.arrivals, 0) AS arrivals,
        COALESCE(dep.departures, 0) + COALESCE(arr.arrivals, 0) AS total_operations
    FROM dep
    FULL OUTER JOIN arr
      ON dep.airport_code = arr.airport_code
), max_load AS (
    SELECT MAX(total_operations) AS total_operations
    FROM load_by_airport
)
SELECT
    l.airport_code,
    COALESCE(a.airport_name ->> 'ru', a.airport_name ->> 'en') AS airport_name,
    COALESCE(a.city ->> 'ru', a.city ->> 'en') AS city,
    l.departures,
    l.arrivals,
    l.total_operations
FROM load_by_airport AS l
JOIN max_load AS m
  ON l.total_operations = m.total_operations
JOIN airports_data AS a
  ON a.airport_code = l.airport_code
ORDER BY l.total_operations DESC, airport_name;
"""

QUERY_AVG_SEATS_BY_FARE = """
WITH seats_by_aircraft AS (
    SELECT
        aircraft_code,
        fare_conditions,
        COUNT(*) AS seat_count
    FROM seats
    GROUP BY aircraft_code, fare_conditions
)
SELECT
    fare_conditions,
    ROUND(AVG(seat_count)::numeric, 2) AS avg_seat_count
FROM seats_by_aircraft
GROUP BY fare_conditions
ORDER BY fare_conditions;
"""

QUERY_MOST_EXPENSIVE_FLIGHTS_OPTIMIZED = """
WITH revenue_by_flight AS (
    SELECT
        flight_id,
        SUM(amount)::numeric(14, 2) AS final_amount
    FROM ticket_flights
    GROUP BY flight_id
), max_revenue AS (
    SELECT MAX(final_amount) AS final_amount
    FROM revenue_by_flight
)
SELECT
    r.flight_id,
    r.final_amount,
    COALESCE(dep.airport_name ->> 'ru', dep.airport_name ->> 'en') AS departure_airport,
    COALESCE(dep.city ->> 'ru', dep.city ->> 'en') AS departure_city,
    COALESCE(arr.airport_name ->> 'ru', arr.airport_name ->> 'en') AS arrival_airport,
    COALESCE(arr.city ->> 'ru', arr.city ->> 'en') AS arrival_city
FROM revenue_by_flight AS r
JOIN max_revenue AS m
  ON r.final_amount = m.final_amount
JOIN flights AS f
  ON f.flight_id = r.flight_id
JOIN airports_data AS dep
  ON dep.airport_code = f.departure_airport
JOIN airports_data AS arr
  ON arr.airport_code = f.arrival_airport
ORDER BY r.flight_id;
"""

QUERY_COUNT_MOST_EXPENSIVE_FLIGHTS = """
WITH revenue_by_flight AS (
    SELECT
        flight_id,
        SUM(amount)::numeric(14, 2) AS final_amount
    FROM ticket_flights
    GROUP BY flight_id
), max_revenue AS (
    SELECT MAX(final_amount) AS final_amount
    FROM revenue_by_flight
)
SELECT COUNT(*) AS flights_with_max_revenue
FROM revenue_by_flight AS r
JOIN max_revenue AS m
  ON r.final_amount = m.final_amount;
"""

BOTTLENECK_QUERY_1_AIRPORT_DEPARTURE_DELAYS = """
SELECT
    f.departure_airport AS airport_code,
    COALESCE(a.airport_name ->> 'ru', a.airport_name ->> 'en') AS airport_name,
    COALESCE(a.city ->> 'ru', a.city ->> 'en') AS city,
    COUNT(*) AS delayed_departures,
    ROUND(AVG(EXTRACT(EPOCH FROM (f.actual_departure - f.scheduled_departure)) / 60)::numeric, 2) AS avg_delay_min,
    ROUND(MAX(EXTRACT(EPOCH FROM (f.actual_departure - f.scheduled_departure)) / 60)::numeric, 2) AS max_delay_min
FROM flights AS f
JOIN airports_data AS a
  ON a.airport_code = f.departure_airport
WHERE f.actual_departure IS NOT NULL
  AND f.actual_departure > f.scheduled_departure
GROUP BY f.departure_airport, airport_name, city
HAVING COUNT(*) >= 10
ORDER BY avg_delay_min DESC, delayed_departures DESC
LIMIT 10;
"""

BOTTLENECK_QUERY_2_ROUTE_ARRIVAL_DELAYS = """
SELECT
    f.departure_airport,
    COALESCE(dep.city ->> 'ru', dep.city ->> 'en') AS departure_city,
    f.arrival_airport,
    COALESCE(arr.city ->> 'ru', arr.city ->> 'en') AS arrival_city,
    COUNT(*) AS delayed_arrivals,
    ROUND(AVG(EXTRACT(EPOCH FROM (f.actual_arrival - f.scheduled_arrival)) / 60)::numeric, 2) AS avg_arrival_delay_min
FROM flights AS f
JOIN airports_data AS dep
  ON dep.airport_code = f.departure_airport
JOIN airports_data AS arr
  ON arr.airport_code = f.arrival_airport
WHERE f.actual_arrival IS NOT NULL
  AND f.actual_arrival > f.scheduled_arrival
GROUP BY f.departure_airport, departure_city, f.arrival_airport, arrival_city
HAVING COUNT(*) >= 5
ORDER BY avg_arrival_delay_min DESC, delayed_arrivals DESC
LIMIT 10;
"""

BOTTLENECK_QUERY_3_LOW_OCCUPANCY_ROUTES = """
WITH seats_per_aircraft AS (
    SELECT aircraft_code, COUNT(*) AS seats_total
    FROM seats
    GROUP BY aircraft_code
), passengers_per_flight AS (
    SELECT flight_id, COUNT(*) AS sold_seats
    FROM ticket_flights
    GROUP BY flight_id
), flight_occupancy AS (
    SELECT
        f.flight_id,
        f.departure_airport,
        f.arrival_airport,
        f.aircraft_code,
        COALESCE(p.sold_seats, 0) AS sold_seats,
        s.seats_total,
        COALESCE(p.sold_seats, 0)::numeric / NULLIF(s.seats_total, 0) AS occupancy_rate
    FROM flights AS f
    JOIN seats_per_aircraft AS s
      ON s.aircraft_code = f.aircraft_code
    LEFT JOIN passengers_per_flight AS p
      ON p.flight_id = f.flight_id
)
SELECT
    fo.departure_airport,
    COALESCE(dep.city ->> 'ru', dep.city ->> 'en') AS departure_city,
    fo.arrival_airport,
    COALESCE(arr.city ->> 'ru', arr.city ->> 'en') AS arrival_city,
    COUNT(*) AS flights_count,
    ROUND(AVG(fo.occupancy_rate * 100)::numeric, 2) AS avg_occupancy_percent
FROM flight_occupancy AS fo
JOIN airports_data AS dep
  ON dep.airport_code = fo.departure_airport
JOIN airports_data AS arr
  ON arr.airport_code = fo.arrival_airport
GROUP BY fo.departure_airport, departure_city, fo.arrival_airport, arrival_city
HAVING COUNT(*) >= 5
ORDER BY avg_occupancy_percent ASC, flights_count DESC
LIMIT 10;
"""


def task_1(conn, tables: List[str]) -> None:
    print_header("Задание 1. Структура и назначение таблиц")
    for table in tables:
        description = TABLE_DESCRIPTIONS.get(
            table,
            "Таблица обнаружена в схеме public; назначение определяется по её полям и данным.",
        )
        print_subheader(f"Таблица: {table}")
        print(f"Назначение: {description}")
        df = table_columns(conn, table)
        print(df[["column_name", "data_type", "udt_name", "is_nullable"]].to_markdown(index=False))


def task_2(conn, tables: List[str]) -> Dict[str, int]:
    print_header("Задание 2. Типы столбцов, количество записей и самая большая таблица")
    table_counts: Dict[str, int] = {}

    for table in tables:
        print_subheader(f"Таблица: {table}")
        columns = table_columns(conn, table)
        print(columns[["column_name", "data_type", "udt_name"]].to_markdown(index=False))
        rows_count = count_rows(conn, table)
        table_counts[table] = rows_count
        print(f"Количество записей: {rows_count}")

    counts_df = pd.DataFrame(
        sorted(table_counts.items(), key=lambda item: item[1], reverse=True),
        columns=["table_name", "rows_count"],
    )
    print_df("Словарь/таблица с количеством записей", counts_df, max_rows=50)

    max_count = max(table_counts.values()) if table_counts else 0
    max_tables = [table for table, count in table_counts.items() if count == max_count]
    print("\nТаблица(ы) с максимальным количеством записей:")
    for table in max_tables:
        print(f"- {table}: {max_count}")

    return table_counts


def task_3(conn) -> None:
    print_header("Задание 3. Названия тарифов")
    df = read_df(conn, QUERY_FARE_CONDITIONS)
    print_df("Тарифы, предлагаемые пассажирам", df)


def task_4(conn) -> None:
    print_header("Задание 4. Общая выручка по каждому тарифу")
    df = read_df(conn, QUERY_REVENUE_BY_FARE)
    print_df("Выручка по тарифам", df)


def task_5_revenue(conn) -> None:
    print_header("Задание 5a. Тариф с максимальным доходом")
    df = read_df(conn, QUERY_MAX_REVENUE_FARE)
    print_df("Тариф(ы) с максимальной суммарной выручкой", df)


def task_5_aircraft_min_range(conn) -> None:
    print_header("Задание 5b. Модель самолёта с минимальной максимальной дальностью полёта")
    _, elapsed_1 = timed_query(
        conn,
        "Способ 1: ORDER BY range ASC LIMIT 1",
        QUERY_MIN_RANGE_AIRCRAFT_ORDER_BY,
    )
    _, elapsed_2 = timed_query(
        conn,
        "Способ 2: WHERE range = (SELECT MIN(range) ...)",
        QUERY_MIN_RANGE_AIRCRAFT_SUBQUERY,
    )

    if elapsed_1 < elapsed_2:
        faster = "первый способ"
    elif elapsed_2 < elapsed_1:
        faster = "второй способ"
    else:
        faster = "оба способа сработали примерно одинаково"

    print("\nОценка скорости:")
    print(f"Быстрее по Python-замеру: {faster}.")
    print(
        "Пояснение: таблица aircrafts_data обычно небольшая, поэтому разница может быть "
        "минимальной. ORDER BY ... LIMIT 1 ищет минимальную строку через сортировку/Top-N, "
        "а вариант с MIN сначала вычисляет агрегат, затем фильтрует строки. На больших таблицах "
        "оба подхода выигрывают от индекса по aircrafts_data(\"range\")."
    )


def task_6(conn) -> None:
    print_header("Задание 6. Количество рейсов с максимальной длительностью полёта")
    df = read_df(conn, QUERY_FLIGHTS_WITH_MAX_DURATION)
    print_df("Максимальная плановая длительность и количество таких рейсов", df)
    print("\nПримечание: длительность считается по расписанию: scheduled_arrival - scheduled_departure.")


def task_7(conn) -> None:
    print_header("Задание 7. Уникальные маршруты с максимальной длительностью полёта")
    df = read_df(conn, QUERY_ROUTES_WITH_GLOBAL_MAX_DURATION)
    print_df("Маршруты с глобально максимальной длительностью", df, max_rows=100)


def task_8(conn) -> None:
    print_header("Задание 8. Аэропорт с максимальной нагрузкой по отправлениям и прибытиям")
    df = read_df(conn, QUERY_BUSIEST_AIRPORTS)
    print_df("Аэропорт(ы) с максимальной нагрузкой", df, max_rows=50)


def task_9(conn) -> None:
    print_header("Задание 9. Среднее количество мест по каждому классу обслуживания")
    df = read_df(conn, QUERY_AVG_SEATS_BY_FARE)
    print_df("Среднее количество мест в самолётах по классу обслуживания", df)


def task_10(conn) -> None:
    print_header("Задание 10. Самый дорогой перелёт и EXPLAIN ANALYZE")
    df = read_df(conn, QUERY_MOST_EXPENSIVE_FLIGHTS_OPTIMIZED)
    print_df("Рейс(ы) с максимальной выручкой", df, max_rows=50)

    count_df = read_df(conn, QUERY_COUNT_MOST_EXPENSIVE_FLIGHTS)
    print_df("Количество рейсов с максимальной суммой выручки", count_df)

    explain_analyze(
        conn,
        "EXPLAIN ANALYZE для оптимизированного запроса задания 10",
        QUERY_MOST_EXPENSIVE_FLIGHTS_OPTIMIZED,
    )

    print_subheader("Анализ и рекомендации по оптимизации")
    print(
        "1. Запрос сначала агрегирует ticket_flights по flight_id, а уже потом присоединяет flights "
        "и airports_data. Это уменьшает объём данных, участвующих в JOIN.\n"
        "2. Если в плане видны Seq Scan по крупной таблице ticket_flights, полезен индекс "
        "ticket_flights(flight_id). В read-only режиме лабораторной БД создать индекс нельзя, "
        "но в собственной БД команда была бы: CREATE INDEX idx_ticket_flights_flight_id ON ticket_flights(flight_id).\n"
        "3. Для JOIN с flights обычно полезен первичный ключ/индекс по flights(flight_id). "
        "Для справочника airports_data полезен индекс/PK по airport_code.\n"
        "4. Если сортировка/агрегация занимают основное время, можно материализовать revenue_by_flight "
        "в отдельную таблицу/материализованное представление и обновлять её по расписанию."
    )


def additional_task(conn) -> None:
    print_header("Дополнительное задание. 3 запроса для поиска узких мест авиаперевозчика")
    print(
        "Ниже три практических запроса: задержки по аэропортам отправления, задержки по маршрутам "
        "прибытия и маршруты с низкой средней загрузкой самолётов."
    )

    print_df(
        "1) Топ аэропортов по средней задержке вылета",
        read_df(conn, BOTTLENECK_QUERY_1_AIRPORT_DEPARTURE_DELAYS),
        max_rows=20,
    )
    print_df(
        "2) Топ маршрутов по средней задержке прибытия",
        read_df(conn, BOTTLENECK_QUERY_2_ROUTE_ARRIVAL_DELAYS),
        max_rows=20,
    )
    print_df(
        "3) Маршруты с минимальной средней загрузкой мест",
        read_df(conn, BOTTLENECK_QUERY_3_LOW_OCCUPANCY_ROUTES),
        max_rows=20,
    )




def ensure_compatibility_schema(conn) -> None:
    """Create the bookings schema and short views used by original notebook cells.

    This keeps the local Docker database compatible with examples that use
    SELECT * FROM aircrafts; or query information_schema for schema bookings.
    """
    sql_path = Path(__file__).resolve().parent / "initdb" / "02_compatibility_schema.sql"
    if not sql_path.exists():
        return
    with conn.cursor() as cur:
        cur.execute(sql_path.read_text(encoding="utf-8"))
    conn.commit()


REQUIRED_PUBLIC_TABLES = [
    "aircrafts_data",
    "airports_data",
    "seats",
    "flights",
    "bookings",
    "tickets",
    "ticket_flights",
    "boarding_passes",
]


def ensure_required_public_tables(conn) -> None:
    """Проверить, что локальная demo-БД действительно создана SQL-скриптами initdb."""
    existing = set(list_public_tables(conn))
    missing = [table for table in REQUIRED_PUBLIC_TABLES if table not in existing]
    if missing:
        raise RuntimeError(
            "В базе demo не найдены обязательные таблицы: "
            + ", ".join(missing)
            + ". Пересоздай локальную БД командой: .\\reset_docker_postgres.ps1"
        )


def print_connection_info(conn) -> None:
    params = conn.get_dsn_parameters()
    safe_params = {key: value for key, value in params.items() if key != "password"}
    print_header("Проверка подключения к PostgreSQL")
    print(f"host={safe_params.get('host')} port={safe_params.get('port')} dbname={safe_params.get('dbname')} user={safe_params.get('user')}")

    version_df = read_df(conn, "SELECT version() AS postgres_version;")
    print_df("Версия PostgreSQL", version_df)


def main(exit_on_error: bool = False) -> None:
    print("Лабораторная работа Task 3. Postgre")
    print("Используемые параметры подключения:")
    print(f"  POSTGRESQL_HOST={DB_CONFIG['host']}")
    print(f"  POSTGRESQL_PORT={DB_CONFIG['port']}")
    print(f"  POSTGRESQL_DB={DB_CONFIG['dbname']}")
    print(f"  POSTGRESQL_USER={DB_CONFIG['user']}")
    print("  POSTGRESQL_PASSWORD=***")

    try:
        with get_connection() as conn:
            print_connection_info(conn)
            ensure_required_public_tables(conn)
            ensure_compatibility_schema(conn)
            tables = list_public_tables(conn)
            print_df("Найденные таблицы public", pd.DataFrame({"table_name": tables}), max_rows=100)

            task_1(conn, tables)
            task_2(conn, tables)
            task_3(conn)
            task_4(conn)
            task_5_revenue(conn)
            task_5_aircraft_min_range(conn)
            task_6(conn)
            task_7(conn)
            task_8(conn)
            task_9(conn)
            task_10(conn)
            additional_task(conn)

        print_header("Готово")
        print("Все задания выполнены. Результаты выведены в терминал.")

    except psycopg2.OperationalError as exc:
        print("\nОШИБКА ПОДКЛЮЧЕНИЯ К POSTGRESQL", file=sys.stderr)
        print(str(exc), file=sys.stderr)
        print(
            "\nЧто проверить:\n"
            "1. Запущен ли локальный PostgreSQL: docker compose up -d postgres.\n"
            "2. Дождались ли статуса healthy: docker compose ps.\n"
            "3. Правильно ли заполнен .env: host=localhost, port=5433, db=demo, user=lab_user.\n"
            "4. Если раньше была ошибка global/pg_filenode.map, запусти: .\\reset_docker_postgres.ps1\n",
            file=sys.stderr,
        )
        if exit_on_error:
            sys.exit(2)
        return


if __name__ == "__main__":
    main(exit_on_error=True)
