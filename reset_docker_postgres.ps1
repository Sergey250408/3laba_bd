Write-Host "Reset local PostgreSQL for Task 3..." -ForegroundColor Cyan

docker compose down -v --remove-orphans

# Remove old containers from previous versions of the lab if they still exist.
docker rm -f task3_postgre_local task3_postgre_lab task3_postgre_local_clean_5433 task3_postgre_lab_clean 2>$null

# Remove old and new volumes. It is safe: this lab database is generated from initdb SQL.
docker volume rm task3_postgre_local_server_postgres_data task3_postgre_clean_pgdata_v3 2>$null

docker compose up -d postgres
docker compose ps

Write-Host ""
Write-Host "Done. If postgres is healthy, open the notebook and run cells from top to bottom." -ForegroundColor Green
