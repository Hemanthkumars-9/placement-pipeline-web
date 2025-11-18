# Placement Web App (FastAPI)

This is a minimal web application to:
- Upload incoming event CSVs via browser (idempotent import)
- List unmatched rows and resolve them to students
- Show class summary via JSON endpoint

It uses the existing CSV pipeline you already built. Later you can migrate to Postgres.

## Requirements
- Python 3.10+
- Windows/Mac/Linux

## Install & Run (local)
```bash
cd placement_web_app
python -m venv venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```
Open http://localhost:8000
