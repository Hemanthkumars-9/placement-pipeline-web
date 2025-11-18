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
