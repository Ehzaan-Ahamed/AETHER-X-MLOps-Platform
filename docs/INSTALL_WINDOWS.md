# AETHER-X — Windows 11 installation guide

Target: **Windows 11 + VS Code + PowerShell**. Nothing is assumed to be installed.

---

## 0. Check what you already have

```powershell
python --version      # need 3.11+ (3.12 recommended)
node --version        # need 18+ (20 recommended)
npm --version
git --version
psql --version        # only if you will use PostgreSQL
docker --version      # only if you will use Docker
```

Install anything missing:

| Tool | Link | Note |
|---|---|---|
| Python 3.12 | <https://www.python.org/downloads/windows/> | Tick **"Add python.exe to PATH"** during install |
| Node.js 20 LTS | <https://nodejs.org/> | |
| Git | <https://git-scm.com/download/win> | |
| PostgreSQL 16 | <https://www.postgresql.org/download/windows/> | Remember the `postgres` superuser password |
| Docker Desktop | <https://www.docker.com/products/docker-desktop/> | Needs WSL2 |

After installing, close and reopen PowerShell so the PATH changes take effect.

---

## 1. Get the project and open it

```powershell
cd $HOME\Projects                       # or wherever you keep code
# if you have the zip:
Expand-Archive .\aether-x.zip -DestinationPath .
cd aether-x
code .                                  # opens VS Code in the project
```

In VS Code install the extensions: **Python**, **Pylance**, **ESLint**, **Tailwind CSS IntelliSense**.

Select the interpreter: `Ctrl+Shift+P` → *Python: Select Interpreter* → the `.venv` you create below.

---

## 2. Backend — virtual environment and dependencies

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

Then:

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -r requirements-optional.txt      # optional: xgboost, mlflow, evidently
```

> `requirements-optional.txt` is genuinely optional. Without it the platform runs with Scikit-learn
> algorithms, a local registry and the native drift engine.

---

## 3. Configuration

```powershell
cd ..
Copy-Item .env.example .env
notepad .env
```

Generate a real secret:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Paste it into `SECRET_KEY=`. Then choose your database:

**Option A — PostgreSQL (recommended for the report)**

Create the role and database once:

```powershell
$env:PGPASSWORD="postgres"      # the password you set during PostgreSQL install
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE ROLE aether LOGIN PASSWORD 'aether';"
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "CREATE DATABASE aetherx OWNER aether;"
```

`.env`:

```
DATABASE_URL=postgresql+psycopg2://aether:aether@localhost:5432/aetherx
```

Check the service is running:

```powershell
Get-Service postgresql*        # Status should be Running
Start-Service postgresql-x64-16   # if it is not
```

**Option B — SQLite (zero setup, fastest path)**

```
DATABASE_URL=sqlite:///./aether.db
```

---

## 4. Create the schema

```powershell
cd backend
.\.venv\Scripts\Activate.ps1

# Alembic (records the migration history)
alembic upgrade head

# or let the app create anything missing on start — it does this automatically
```

---

## 5. Run the backend

```powershell
uvicorn app.main:app --reload --port 8000
```

* Swagger: <http://localhost:8000/docs>
* Health: <http://localhost:8000/api/system/health>
* Bootstrap administrator: `admin@aetherx.ai` / `Admin@12345` — **change it** before any public demo by
  setting `ADMIN_EMAIL` / `ADMIN_PASSWORD` in `.env` before the first run.

Common startup problems:

| Symptom | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'app'` | run the command from the `backend` folder |
| `psycopg2.OperationalError` | PostgreSQL service not running, or wrong password in `DATABASE_URL` |
| `Activate.ps1 cannot be loaded` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| Port 8000 in use | `uvicorn app.main:app --port 8001` |

---

## 6. Run the frontend

Open a **second** PowerShell window:

```powershell
cd aether-x\frontend
npm install
npm run dev
```

Open <http://localhost:5173>. The Vite dev server proxies `/api` to `127.0.0.1:8000`, so no CORS setup is
needed in development.

To point at a different API host, create `frontend\.env.local`:

```
VITE_API_URL=http://192.168.1.20:8000/api
```

Production build:

```powershell
npm run build      # output in frontend\dist
npm run preview    # serves the build on port 4173
```

---

## 7. Load sample data and run the full workflow

```powershell
cd aether-x\backend
.\.venv\Scripts\Activate.ps1
python scripts\generate_sample_data.py
python scripts\seed_demo.py --base-url http://localhost:8000
```

You will see the dataset profile, the winning algorithm, drift detection, the challenger comparison and
the approval step printed as they happen. Refresh the dashboard to see the same numbers.

---

## 8. Test the APIs by hand

```powershell
# 1. login and keep the token
$body = @{ email = "admin@aetherx.ai"; password = "Admin@12345" } | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/auth/login `
          -ContentType "application/json" -Body $body).access_token
$headers = @{ Authorization = "Bearer $token" }

# 2. upload a dataset
curl.exe -X POST http://localhost:8000/api/datasets/upload `
  -H "Authorization: Bearer $token" `
  -F "file=@..\sample_data\customer_churn.csv" -F "name=Customer Churn"

# 3. health and current deployment
Invoke-RestMethod http://localhost:8000/api/system/health
Invoke-RestMethod -Headers $headers http://localhost:8000/api/deployments/status

# 4. a prediction
$predict = @{ records = @(@{ tenure_months = 12; monthly_spend = 88.5; contract_type = "monthly" }) } | ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Post -Headers $headers -ContentType "application/json" `
  -Uri http://localhost:8000/api/predict -Body $predict
```

Postman: import `http://localhost:8000/openapi.json` — every endpoint appears with its schema. Set a
collection variable `token` and use `Bearer {{token}}` in the collection auth tab.

---

## 9. Run the tests

```powershell
cd aether-x\backend
.\.venv\Scripts\Activate.ps1
pytest -v
```

The suite uses a temporary SQLite database and a temporary artifact folder, so it never touches your
development data.

---

## 10. Docker

```powershell
docker compose up --build
```

| Service | URL |
|---|---|
| Frontend (nginx) | <http://localhost:8080> |
| API | <http://localhost:8000/docs> |
| PostgreSQL | `localhost:5432` (user `aether`, password `aether`, db `aetherx`) |

Stop with `Ctrl+C`, then `docker compose down`. Add `-v` to also delete the database volume.

---

## 11. Resetting everything

```powershell
# SQLite
Remove-Item backend\aether.db

# PostgreSQL
docker compose down -v
# or, for a local install:
& "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -c "DROP DATABASE aetherx;" -c "CREATE DATABASE aetherx OWNER aether;"

# artifacts
Remove-Item -Recurse -Force backend\artifacts\models\*
```

---

## 12. VS Code launch configuration

`.vscode\launch.json`:

```json
{
  "version": "0.2.0",
  "configurations": [
    {
      "name": "FastAPI (uvicorn)",
      "type": "debugpy",
      "request": "launch",
      "module": "uvicorn",
      "args": ["app.main:app", "--reload", "--port", "8000"],
      "cwd": "${workspaceFolder}/backend",
      "envFile": "${workspaceFolder}/.env",
      "jinja": true
    },
    {
      "name": "pytest",
      "type": "debugpy",
      "request": "launch",
      "module": "pytest",
      "args": ["-v"],
      "cwd": "${workspaceFolder}/backend"
    }
  ]
}
```
