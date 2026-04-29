Set-ExecutionPolicy -Scope Process Bypass -Force

Write-Host "Starting clean local PostgreSQL on localhost:5433..." -ForegroundColor Cyan

docker compose up -d postgres
docker compose ps

if (-not (Test-Path ".venv")) {
    py -m venv .venv
}

.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip setuptools wheel
python -m pip install -r requirements.txt
python -m ipykernel install --user --name task3-postgre-local-clean --display-name "Python (task3-postgre-local-clean)"

Write-Host ""
Write-Host "Ready. In VS Code select kernel: Python (task3-postgre-local-clean)" -ForegroundColor Green
