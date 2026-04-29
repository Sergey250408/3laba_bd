# Task 3. Postgre — исправленный вариант под локальный Docker PostgreSQL

Этот комплект сделан так, чтобы лабораторная работала **без учебного сервера `10.129.0.25`**.

Главное отличие от старых файлов: локальный PostgreSQL публикуется на **`localhost:5433`**, а не на `5432`. Это сделано специально, чтобы не цепляться к старому сломанному контейнеру/volume, из-за которого была ошибка:

```text
could not open file "global/pg_filenode.map": Input/output error
```

## Быстрый запуск

Открой PowerShell в папке проекта и выполни:

```powershell
Set-ExecutionPolicy -Scope Process Bypass -Force
.\RUN_THIS_FIRST.ps1
```

После этого открой в VS Code файл:

```text
Task_3_Postgre_local_ready_FIXED.ipynb
```

Выбери kernel:

```text
Python (task3-postgre-local-clean)
```

И запускай ноутбук сверху вниз.

## Если база опять сломалась или Docker использует старый volume

Выполни:

```powershell
Set-ExecutionPolicy -Scope Process Bypass -Force
.\reset_docker_postgres.ps1
```

После этого снова запусти ноутбук сверху вниз.

## Проверка подключения

```powershell
docker compose ps
python -c "import psycopg2; conn=psycopg2.connect(dbname='demo', user='lab_user', password='lab_password', host='localhost', port=5433); print('OK'); conn.close()"
```

Если выводит `OK`, подключение работает.

## Параметры подключения из VS Code/Windows

```text
host: localhost
port: 5433
database: demo
user: lab_user
password: lab_password
```

## Параметры подключения внутри Docker

```text
host: postgres
port: 5432
database: demo
user: lab_user
password: lab_password
```

Поэтому есть два env-файла:

- `.env` — для запуска из VS Code/Windows;
- `.env.docker` — для запуска Python-контейнера внутри Docker Compose.

## Запуск Python-скрипта без ноутбука

```powershell
docker compose up -d postgres

.\.venv\Scripts\Activate.ps1
python lab_postgres_task3_local.py
```

## Полный запуск лабораторной внутри Docker

```powershell
docker compose up -d postgres
docker compose run --rm lab
```

## Что находится в проекте

- `Task_3_Postgre_local_ready_FIXED.ipynb` — исправленный ноутбук для VS Code/Jupyter.
- `lab_postgres_task3_local.py` — готовый Python-код лабораторной.
- `docker-compose.yml` — локальный PostgreSQL на `localhost:5433`.
- `initdb/01_schema_data.sql` — создание таблиц и тестовых данных.
- `initdb/02_compatibility_schema.sql` — совместимость с `bookings`, `aircrafts`, `airports`.
- `RUN_THIS_FIRST.ps1` — первый запуск: Docker + `.venv` + kernel.
- `reset_docker_postgres.ps1` — полный сброс Docker-базы.
- `requirements.txt` — зависимости Python.
