# Project: placement_web_app (FastAPI + file-backed storage)
# Files included below. Save each file to the project folder structure exactly as shown.

--- FILE: README.md ---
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

--- FILE: requirements.txt ---
fastapi
uvicorn[standard]
pandas
rapidfuzz
jinja2
python-multipart
aiofiles

--- FILE: main.py ---
from fastapi import FastAPI, UploadFile, File, Form, Request, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import shutil
import os
from storage import idempotent_merge, list_unmatched, resolve_unmatched_row, class_summary

app = FastAPI()

UPLOAD_FOLDER = "incoming_uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

@app.get('/', response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse('index.html', {"request": request})

@app.post('/upload', response_class=HTMLResponse)
async def upload(request: Request, file: UploadFile = File(...), event_name: str = Form(None)):
    save_path = os.path.join(UPLOAD_FOLDER, file.filename)
    with open(save_path, 'wb') as f:
        shutil.copyfileobj(file.file, f)
    try:
        added = idempotent_merge(save_path, event_name=event_name)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return templates.TemplateResponse('upload_result.html', {"request": request, "added_count": added, "filename": file.filename})

@app.get('/resolve', response_class=HTMLResponse)
async def resolve_page(request: Request):
    rows = list_unmatched()
    from storage import list_students
    students = list_students()
    return templates.TemplateResponse('resolve.html', {"request": request, "rows": rows, "students": students})

@app.post('/resolve_row')
async def resolve_row(request: Request, fingerprint: str = Form(...), student_id: str = Form(...)):
    ok = resolve_unmatched_row(fingerprint, student_id)
    if not ok:
        raise HTTPException(status_code=400, detail="Could not resolve row")
    return RedirectResponse(url='/resolve', status_code=303)

@app.get('/api/class_summary/{class_id}')
async def api_class_summary(class_id: str):
    try:
        summary = class_summary(class_id)
        return JSONResponse(content=summary)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get('/api/unmatched')
async def api_unmatched():
    return JSONResponse(content=list_unmatched())

--- FILE: storage.py ---
import pandas as pd
import os
import uuid
import hashlib
from rapidfuzz import process, fuzz

MASTER_FILE = 'students_master.csv'
OUTPUT_ATTENDANCE = 'attendance_log.csv'
OUTPUT_FP = 'attendance_fingerprints.csv'
OUTPUT_REVIEW = 'review_unmatched.csv'

FUZZY_THRESHOLD_ACCEPT = 92

def row_fingerprint_series(row):
    parts = [
        (row.get('name') or '').strip().lower(),
        (row.get('email') or '').strip().lower(),
        (row.get('company_or_organizer') or '').strip().lower(),
        (row.get('event_type') or '').strip().lower(),
        (row.get('event_date') or '').strip().lower(),
        (row.get('result') or '').strip().lower(),
        str(row.get('lpa') or '').strip().lower()
    ]
    s = '||'.join(parts)
    return hashlib.sha1(s.encode()).hexdigest()

def load_master_df():
    if not os.path.exists(MASTER_FILE):
        raise FileNotFoundError('students_master.csv missing')
    m = pd.read_csv(MASTER_FILE, dtype=str).fillna('')
    m['email_norm'] = m['email'].str.strip().str.lower()
    m['name_norm'] = m['name'].str.strip().str.lower()
    return m

def load_fp_map():
    if not os.path.exists(OUTPUT_FP):
        return {}
    df = pd.read_csv(OUTPUT_FP, dtype=str).fillna('')
    return dict(zip(df['fingerprint'], df['attendance_id']))

def save_fp_map(fp_map):
    df = pd.DataFrame([{"fingerprint": k, "attendance_id": v} for k, v in fp_map.items()])
    df.to_csv(OUTPUT_FP, index=False)

def idempotent_merge(incoming_path, event_name=None):
    master = load_master_df()
    inc = pd.read_csv(incoming_path, dtype=str).fillna('')
    fp_map = load_fp_map()
    existing_fp = set(fp_map.keys())

    master_index_by_email = {e: sid for e, sid in zip(master['email_norm'], master['student_id']) if e}
    master_names = master['name_norm'].tolist()
    master_ids = master['student_id'].tolist()

    new_rows, suggestions = [], []
    added_fp = {}

    for _, r in inc.iterrows():
        fp = row_fingerprint_series(r)
        if fp in existing_fp:
            continue
        raw_name = r.get('name', '')
        raw_email = (r.get('email', '') or '').lower().strip()
        incoming_sid = (r.get('student_id', '') or '').strip()
        company = r.get('company_or_organizer', '')
        etype = r.get('event_type', '')
        edate = r.get('event_date', '')
        result = r.get('result', '')
        lpa = r.get('lpa', '')
        status = r.get('attendance_status', 'Attended')

        matched = False
        matched_id = ''
        match_score = ''

        if incoming_sid and incoming_sid in set(master['student_id']):
            matched = True
            matched_id = incoming_sid
        elif raw_email in master_index_by_email:
            matched = True
            matched_id = master_index_by_email[raw_email]
        else:
            choice = process.extractOne(raw_name.lower().strip(), master_names, scorer=fuzz.token_sort_ratio)
            if choice and choice[1] >= FUZZY_THRESHOLD_ACCEPT:
                matched = True
                matched_id = master_ids[choice[2]]
                match_score = choice[1]

        attendance_id = str(uuid.uuid4())
        new_rows.append({
            "attendance_id": attendance_id,
            "event_name": (company + ' ' + etype).strip(),
            "event_date": edate,
            "company_or_organizer": company,
            "event_type": etype,
            "raw_name": raw_name,
            "raw_email": raw_email,
            "student_id": matched_id,
            "attendance_status": status,
            "result": result,
            "lpa": lpa,
            "matched": matched,
            "match_score": match_score
        })

        if not matched:
            suggestions.append({
                "fingerprint": fp,
                "raw_name": raw_name,
                "raw_email": raw_email,
                "company_or_organizer": company,
                "event_type": etype,
                "result": result,
                "lpa": lpa
            })

        added_fp[fp] = attendance_id

    if new_rows:
        df_new = pd.DataFrame(new_rows)
        if os.path.exists(OUTPUT_ATTENDANCE):
            old = pd.read_csv(OUTPUT_ATTENDANCE, dtype=str).fillna('')
            pd.concat([old, df_new], ignore_index=True).to_csv(OUTPUT_ATTENDANCE, index=False)
        else:
            df_new.to_csv(OUTPUT_ATTENDANCE, index=False)

    fp_map.update(added_fp)
    save_fp_map(fp_map)
    pd.DataFrame(suggestions).to_csv(OUTPUT_REVIEW, index=False)

    return len(new_rows)

def list_unmatched():
    if not os.path.exists(OUTPUT_REVIEW):
        return []
    return pd.read_csv(OUTPUT_REVIEW, dtype=str).fillna('')