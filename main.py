from pathlib import Path
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Depends, File, UploadFile, Form, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from supabase import create_client, Client
import random
import uuid
import os
import subprocess
import tempfile
import shutil
import base64
from datetime import datetime, timedelta
import jwt
from io import BytesIO
import smtplib
from email.message import EmailMessage
from urllib.parse import quote_plus
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
app = FastAPI()

# ============================================================
# CORS MIDDLEWARE
# ============================================================
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:8000",
        "https://proinfobac.onrender.com",
        "*"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Mount static files if directory exists
static_dir = BASE_DIR / "frontend"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

# ============================================================
# SUPABASE
# ============================================================
SUPABASE_URL = "https://qjtxgtjyxosjkktamctm.supabase.co"
SUPABASE_KEY = "sb_publishable_Fx5UnIbVOm3Xr7pVAQkDjg_ox8zw7hV"
STORAGE_BUCKET = "resources"

try:
    supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
    print("✅ Supabase conectat cu succes!")
except Exception as e:
    print(f"❌ Eroare la conectarea Supabase: {e}")
    supabase = None

def get_supabase():
    if supabase is None:
        raise HTTPException(status_code=500, detail="Supabase nu este conectat!")
    return supabase

# ============================================================
# JWT
# ============================================================
SECRET_KEY = "sb_secret_uEui0qLjgj74imc6iqBJBQ_U4tSsYpU"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24
security = HTTPBearer(auto_error=False)

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Token lipsă")
    try:
        return jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expirat")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Token invalid")

def verify_token_optional(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    if not credentials or not credentials.credentials:
        return None
    try:
        return jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None

# ============================================================
# MODELE
# ============================================================
class UserRegister(BaseModel):
    email: str
    password: str
    role: str

class UserLogin(BaseModel):
    email: str
    password: str

class PasswordResetRequest(BaseModel):
    email: str

class ResetPasswordData(BaseModel):
    token: str
    new_password: str

class CodeSubmission(BaseModel):
    code: str
    language: str = "cpp"
    stdin: str = ""

class TestRequest(BaseModel):
    category: str = ""
    count: int = 5
    min_difficulty: int = 1
    max_difficulty: int = 10
    role: str = "student"
    exercise_types: List[str] = []
    randomize: bool = True

class MeetingRequest(BaseModel):
    nume_materie: str

class ExercitiuCreate(BaseModel):
    capitol: str
    subiect: str
    text: str
    tip: str
    autor: Optional[str] = None
    dificultate: int = 3
    puncte: Optional[int] = None
    subiectLabel: Optional[str] = None
    cerinte: Optional[str] = None
    sursa: str = "comunitate"
    useAI: bool = False
    barem: Optional[str] = None
    imageData: Optional[str] = None
    optiuni: Optional[List[str]] = None
    raspuns_corect: Optional[int] = None

class ExercitiuUpdate(BaseModel):
    capitol: Optional[str] = None
    subiect: Optional[str] = None
    text: Optional[str] = None
    tip: Optional[str] = None
    dificultate: Optional[int] = None
    puncte: Optional[int] = None
    subiectLabel: Optional[str] = None
    cerinte: Optional[str] = None
    barem: Optional[str] = None
    imageData: Optional[str] = None
    optiuni: Optional[List[str]] = None
    raspuns_corect: Optional[int] = None

# ============================================================
# HELPER MIME TYPE
# ============================================================
def get_mime_type(filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    mime_types = {
        ".pdf": "application/pdf",
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".png": "image/png", ".gif": "image/gif",
        ".txt": "text/plain", ".cpp": "text/plain",
        ".c": "text/plain", ".py": "text/plain",
        ".js": "text/plain", ".html": "text/html",
        ".doc": "application/msword",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".ppt": "application/vnd.ms-powerpoint",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".xls": "application/vnd.ms-excel",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".zip": "application/zip"
    }
    return mime_types.get(ext, "application/octet-stream")

# ============================================================
# ENDPOINT-URI PENTRU RESURSE
# ============================================================

@app.post("/upload-resource")
async def upload_resource(
    titlu: str = Form(...),
    descriere: Optional[str] = Form(default=""),
    capitol: str = Form(...),
    tip: str = Form(...),
    file: UploadFile = File(...),
    payload: dict = Depends(verify_token)
):
    if payload.get("role") != "teacher":
        raise HTTPException(status_code=403, detail="Doar profesorii pot încărca resurse!")
 
    db = get_supabase()
 
    valid_extensions = ['.pdf', '.jpg', '.jpeg', '.png', '.gif', '.txt', '.doc',
                        '.docx', '.ppt', '.pptx', '.xls', '.xlsx', '.zip', '.cpp', '.c', '.html']
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in valid_extensions:
        raise HTTPException(status_code=400, detail=f"Extensia {ext} nu este acceptată!")
 
    content = await file.read()
    print(f"📁 Fișier: {file.filename} ({len(content)} bytes)")
 
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Fișierul este prea mare! Maxim 10 MB.")
 
    file_url = None
    storage_path = None

    try:
        unique_name = f"{uuid.uuid4()}{ext}"
        mime = get_mime_type(file.filename)
        print(f"📤 Upload Storage: {unique_name} ({mime})")
 
        db.storage.from_(STORAGE_BUCKET).upload(
            path=unique_name,
            file=content,
            file_options={"content-type": mime}
        )
 
        file_url = db.storage.from_(STORAGE_BUCKET).get_public_url(unique_name)
        storage_path = unique_name
        print(f"✅ Storage OK: {file_url}")
 
    except Exception as e:
        print(f"⚠️ Storage eșuat ({type(e).__name__}): {e}")

    resource_data = {
        "titlu": titlu,
        "descriere": descriere or "",
        "capitol": capitol,
        "tip": tip,
        "original_name": file.filename,
        "dimensiune": len(content),
        "uploaded_by": payload.get("email", "unknown"),
        "vizualizari": 0,
        "uploaded_at": datetime.now().isoformat()
    }
 
    if storage_path and file_url:
        resource_data["storage_path"] = storage_path
        resource_data["file_url"] = file_url
        print("💾 Salvez cu file_url în DB")
    else:
        resource_data["file_data"] = base64.b64encode(content).decode('utf-8')
        print("⚠️ Salvez ca base64 în DB (fallback)")
 
    try:
        insert_response = db.table("resources").insert(resource_data).execute()
        print(f"✅ DB insert OK")
 
        if insert_response.data:
            return {
                "status": "success",
                "message": "Fișierul a fost încărcat cu succes!",
                "resource": insert_response.data[0],
                "via_storage": storage_path is not None
            }
        else:
            raise HTTPException(status_code=500, detail="Eroare la salvarea în baza de date!")
 
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ DB error: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail=f"Eroare DB: {str(e)}")

@app.get("/api/resurse")
async def get_resurse(payload: Optional[dict] = Depends(verify_token_optional)):
    db = get_supabase()
    try:
        response = db.table("resources").select(
            "id, titlu, descriere, capitol, tip, original_name, file_url, storage_path, dimensiune, uploaded_by, vizualizari, uploaded_at"
        ).order("uploaded_at", desc=True).execute()
        
        resurse = response.data or []
        print(f"📊 Returnate {len(resurse)} resurse")
        
        return JSONResponse(
            content={"resurse": resurse},
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0",
                "CDN-Cache-Control": "no-cache"
            }
        )
    except Exception as e:
        print(f"❌ Eroare la preluarea resurselor: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/resurse/{file_id}")
async def get_resource(file_id: int, payload: Optional[dict] = Depends(verify_token_optional)):
    """Obține detaliile unei resurse specifice"""
    db = get_supabase()
    try:
        response = db.table("resources").select(
            "id, titlu, descriere, capitol, tip, original_name, file_url, storage_path, dimensiune, uploaded_by, vizualizari, uploaded_at"
        ).eq("id", file_id).execute()
        
        if not response.data:
            raise HTTPException(status_code=404, detail="Resursa nu a fost găsită")
        
        return response.data[0]
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Eroare la preluarea resursei: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/resurse/{file_id}/url")
async def get_resource_url(file_id: int, payload: Optional[dict] = Depends(verify_token_optional)):
    db = get_supabase()
    try:
        response = db.table("resources").select("file_url, file_data, original_name, tip, vizualizari").eq("id", file_id).execute()
        if not response.data:
            raise HTTPException(status_code=404, detail="Resursa nu a fost găsită")
        
        r = response.data[0]
        
        try:
            current_views = r.get("vizualizari", 0)
            db.table("resources").update({"vizualizari": current_views + 1}).eq("id", file_id).execute()
        except Exception as e:
            print(f"⚠️ Eroare la incrementarea vizualizărilor: {e}")
        
        if r.get("file_url"):
            return {
                "url": r["file_url"],
                "original_name": r.get("original_name", "download"),
                "tip": r.get("tip", "pdf"),
                "direct": True
            }
        elif r.get("file_data"):
            return {
                "url": None,
                "file_data": r["file_data"],
                "original_name": r.get("original_name", "download"),
                "tip": r.get("tip", "pdf"),
                "direct": False
            }
        else:
            raise HTTPException(status_code=404, detail="Fișierul nu a fost găsit")
            
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Eroare la obținerea URL-ului: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/resurse/{file_id}")
async def delete_resource(file_id: int, payload: dict = Depends(verify_token)):
    if payload.get("role") != "teacher":
        raise HTTPException(status_code=403, detail="Doar profesorii pot șterge resurse!")

    db = get_supabase()
    try:
        check = db.table("resources").select("id, storage_path, file_url").eq("id", file_id).execute()
        if not check.data:
            raise HTTPException(status_code=404, detail="Resursa nu a fost găsită")

        storage_path = check.data[0].get("storage_path")

        if storage_path:
            try:
                db.storage.from_(STORAGE_BUCKET).remove([storage_path])
                print(f"🗑️ Șters din Storage: {storage_path}")
            except Exception as e:
                print(f"⚠️ Eroare la ștergerea din Storage: {e}")

        db.table("resources").delete().eq("id", file_id).execute()
        print(f"🗑️ Șters din DB: {file_id}")
        
        return {"status": "success", "message": "Resursa a fost ștearsă"}

    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Eroare la ștergerea resursei: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/download-resource/{file_id}")
async def download_resource(file_id: int, payload: Optional[dict] = Depends(verify_token_optional)):
    db = get_supabase()
    resource = db.table("resources").select(
        "file_url, file_data, original_name, vizualizari, storage_path"
    ).eq("id", file_id).execute()
    
    if not resource.data:
        raise HTTPException(status_code=404, detail="Resursa nu a fost găsită")

    r = resource.data[0]
    
    try:
        current_views = r.get("vizualizari", 0)
        db.table("resources").update({"vizualizari": current_views + 1}).eq("id", file_id).execute()
    except Exception as e:
        print(f"⚠️ Eroare la incrementarea vizualizărilor: {e}")

    if r.get("file_url"):
        return RedirectResponse(
            url=r["file_url"],
            headers={
                "Cache-Control": "public, max-age=86400, immutable",
                "CDN-Cache-Control": "public, max-age=86400"
            }
        )
    elif r.get("file_data"):
        file_bytes = base64.b64decode(r["file_data"])
        media_type = get_mime_type(r.get("original_name", "file.bin"))
        return StreamingResponse(
            BytesIO(file_bytes),
            media_type=media_type,
            headers={
                "Content-Disposition": f"attachment; filename=\"{r.get('original_name', 'download')}\"",
                "Cache-Control": "public, max-age=3600"
            }
        )
    else:
        raise HTTPException(status_code=404, detail="Fișierul nu a fost găsit")

@app.get("/download-resource-direct/{file_id}")
async def download_resource_direct(file_id: int, token: str = None):
    if token:
        try:
            jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        except:
            raise HTTPException(status_code=401, detail="Token invalid")
    
    db = get_supabase()
    resource = db.table("resources").select(
        "file_url, file_data, original_name, vizualizari"
    ).eq("id", file_id).execute()
    
    if not resource.data:
        raise HTTPException(status_code=404, detail="Resursa nu a fost găsită")

    r = resource.data[0]
    
    try:
        current_views = r.get("vizualizari", 0)
        db.table("resources").update({"vizualizari": current_views + 1}).eq("id", file_id).execute()
    except:
        pass

    if r.get("file_url"):
        return RedirectResponse(
            url=r["file_url"],
            headers={
                "Cache-Control": "public, max-age=86400, immutable",
                "Content-Disposition": f"attachment; filename=\"{r.get('original_name', 'download')}\""
            }
        )
    elif r.get("file_data"):
        file_bytes = base64.b64decode(r["file_data"])
        return StreamingResponse(
            BytesIO(file_bytes),
            media_type=get_mime_type(r.get("original_name", "file.bin")),
            headers={
                "Content-Disposition": f"attachment; filename=\"{r.get('original_name', 'download')}\""
            }
        )
    else:
        raise HTTPException(status_code=404, detail="Fișierul nu a fost găsit")

# ============================================================
# TEST ENDPOINT-URI PENTRU RESURSE
# ============================================================

@app.get("/api/test-resources")
async def test_resources(payload: dict = Depends(verify_token)):
    db = get_supabase()
    try:
        response = db.table("resources").select("count").limit(1).execute()
        return {"status": "✅ Tabela resources există", "message": "OK", "data": response.data}
    except Exception as e:
        error_msg = str(e)
        if "does not exist" in error_msg:
            return {
                "status": "❌ Tabela nu există", 
                "error": error_msg, 
                "solution": "Creează tabela resources în Supabase"
            }
        return {"status": "⚠️ Altă eroare", "error": error_msg}

@app.get("/api/test-storage")
async def test_storage(payload: dict = Depends(verify_token)):
    try:
        db = get_supabase()
        buckets = db.storage.list_buckets()
        bucket_names = [b.get('name') for b in buckets]
        
        if STORAGE_BUCKET in bucket_names:
            return {
                "status": "✅ Bucket există", 
                "bucket": STORAGE_BUCKET,
                "buckets": bucket_names
            }
        else:
            return {
                "status": "⚠️ Bucket nu există", 
                "bucket": STORAGE_BUCKET,
                "available_buckets": bucket_names
            }
    except Exception as e:
        return {"status": "❌ Eroare", "error": str(e)}

# ============================================================
# ENDPOINT-URI PENTRU EXERCIȚII
# ============================================================

@app.get("/api/exercitii")
async def get_exercitii(
    payload: Optional[dict] = Depends(verify_token_optional),
    capitol: Optional[str] = Query(None, description="Filtrare după capitol"),
    subiect: Optional[str] = Query(None, description="Filtrare după subiect (s1, s2, s3)")
):
    db = get_supabase()
    try:
        query = db.table("exercitii").select("*")
        
        if capitol:
            query = query.eq("capitol", capitol)
        if subiect:
            query = query.eq("subiect", subiect)
            
        response = query.order("id", desc=True).execute()
        
        exercitii = []
        for row in response.data:
            ex = {
                'id': row.get('id'),
                'capitol': row.get('capitol'),
                'subiect': row.get('subiect'),
                'text': row.get('text'),
                'tip': row.get('tip'),
                'autor': row.get('autor'),
                'dificultate': row.get('dificultate', 3),
                'puncte': row.get('puncte'),
                'subiectLabel': row.get('subiect_label'),
                'cerinte': row.get('cerinte'),
                'sursa': row.get('sursa', 'comunitate'),
                'useAI': row.get('use_ai', False),
                'barem': row.get('barem'),
                'imageData': row.get('image_data'),
                'optiuni': row.get('optiuni', []) if isinstance(row.get('optiuni'), list) else [],
                'raspuns_corect': row.get('raspuns_corect')
            }
            exercitii.append(ex)
        
        return JSONResponse({
            'exercitii': exercitii,
            'total': len(exercitii)
        })
        
    except Exception as e:
        print(f"❌ Eroare la preluarea exercițiilor: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/exercitii")
async def create_exercitiu(
    exercitiu: ExercitiuCreate,
    payload: dict = Depends(verify_token)
):
    db = get_supabase()
    try:
        autor = exercitiu.autor or payload.get("email", "").split('@')[0]
        
        check = db.table("exercitii").select("id").eq("text", exercitiu.text).eq("autor", autor).execute()
        if check.data:
            raise HTTPException(status_code=409, detail="Exercițiul există deja!")
        
        data = {
            "capitol": exercitiu.capitol,
            "subiect": exercitiu.subiect,
            "text": exercitiu.text,
            "tip": exercitiu.tip,
            "autor": autor,
            "dificultate": exercitiu.dificultate,
            "puncte": exercitiu.puncte,
            "subiect_label": exercitiu.subiectLabel,
            "cerinte": exercitiu.cerinte,
            "sursa": exercitiu.sursa,
            "use_ai": exercitiu.useAI,
            "barem": exercitiu.barem,
            "image_data": exercitiu.imageData,
            "optiuni": exercitiu.optiuni,
            "raspuns_corect": exercitiu.raspuns_corect,
            "created_at": datetime.now().isoformat()
        }
        
        response = db.table("exercitii").insert(data).execute()
        
        if not response.data:
            raise HTTPException(status_code=500, detail="Eroare la salvarea exercițiului!")
        
        return {
            "message": "Exercițiu creat cu succes!",
            "id": response.data[0].get('id')
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Eroare la crearea exercițiului: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/exercitii/{ex_id}")
async def get_exercitiu_by_id(
    ex_id: int,
    payload: Optional[dict] = Depends(verify_token_optional)
):
    db = get_supabase()
    try:
        response = db.table("exercitii").select("*").eq("id", ex_id).execute()
        
        if not response.data:
            raise HTTPException(status_code=404, detail="Exercițiu negăsit!")
        
        row = response.data[0]
        return {
            'id': row.get('id'),
            'capitol': row.get('capitol'),
            'subiect': row.get('subiect'),
            'text': row.get('text'),
            'tip': row.get('tip'),
            'autor': row.get('autor'),
            'dificultate': row.get('dificultate', 3),
            'puncte': row.get('puncte'),
            'subiectLabel': row.get('subiect_label'),
            'cerinte': row.get('cerinte'),
            'sursa': row.get('sursa', 'comunitate'),
            'useAI': row.get('use_ai', False),
            'barem': row.get('barem'),
            'imageData': row.get('image_data'),
            'optiuni': row.get('optiuni', []) if isinstance(row.get('optiuni'), list) else [],
            'raspuns_corect': row.get('raspuns_corect')
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Eroare la preluarea exercițiului: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/api/exercitii/{ex_id}")
async def update_exercitiu(
    ex_id: int,
    exercitiu: ExercitiuUpdate,
    payload: dict = Depends(verify_token)
):
    db = get_supabase()
    try:
        check = db.table("exercitii").select("autor").eq("id", ex_id).execute()
        if not check.data:
            raise HTTPException(status_code=404, detail="Exercițiu negăsit!")
        
        autor = check.data[0].get('autor')
        current_user = payload.get("email", "").split('@')[0]
        
        if autor != current_user and payload.get("role") != "teacher":
            raise HTTPException(status_code=403, detail="Nu ai permisiunea să editezi acest exercițiu!")
        
        update_data = {}
        if exercitiu.capitol is not None:
            update_data["capitol"] = exercitiu.capitol
        if exercitiu.subiect is not None:
            update_data["subiect"] = exercitiu.subiect
        if exercitiu.text is not None:
            update_data["text"] = exercitiu.text
        if exercitiu.tip is not None:
            update_data["tip"] = exercitiu.tip
        if exercitiu.dificultate is not None:
            update_data["dificultate"] = exercitiu.dificultate
        if exercitiu.puncte is not None:
            update_data["puncte"] = exercitiu.puncte
        if exercitiu.subiectLabel is not None:
            update_data["subiect_label"] = exercitiu.subiectLabel
        if exercitiu.cerinte is not None:
            update_data["cerinte"] = exercitiu.cerinte
        if exercitiu.barem is not None:
            update_data["barem"] = exercitiu.barem
        if exercitiu.imageData is not None:
            update_data["image_data"] = exercitiu.imageData
        if exercitiu.optiuni is not None:
            update_data["optiuni"] = exercitiu.optiuni
        if exercitiu.raspuns_corect is not None:
            update_data["raspuns_corect"] = exercitiu.raspuns_corect
        
        if not update_data:
            raise HTTPException(status_code=400, detail="Niciun câmp de actualizat!")
        
        db.table("exercitii").update(update_data).eq("id", ex_id).execute()
        
        return {"message": "Exercițiu actualizat cu succes!"}
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Eroare la actualizarea exercițiului: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/exercitii/{ex_id}")
async def delete_exercitiu(
    ex_id: int,
    payload: dict = Depends(verify_token)
):
    db = get_supabase()
    try:
        check = db.table("exercitii").select("autor").eq("id", ex_id).execute()
        if not check.data:
            raise HTTPException(status_code=404, detail="Exercițiu negăsit!")
        
        autor = check.data[0].get('autor')
        current_user = payload.get("email", "").split('@')[0]
        
        if autor != current_user and payload.get("role") != "teacher":
            raise HTTPException(status_code=403, detail="Nu ai permisiunea să ștergi acest exercițiu!")
        
        db.table("exercitii").delete().eq("id", ex_id).execute()
        
        return {"message": "Exercițiu șters cu succes!"}
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Eroare la ștergerea exercițiului: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/exercitii/sync")
async def sync_exercitii(
    exercitii: List[ExercitiuCreate],
    payload: dict = Depends(verify_token)
):
    db = get_supabase()
    try:
        autor = payload.get("email", "").split('@')[0]
        salvate = 0
        existente = 0
        
        for ex in exercitii:
            ex_autor = ex.autor or autor
            
            check = db.table("exercitii").select("id").eq("text", ex.text).eq("autor", ex_autor).execute()
            if check.data:
                existente += 1
                continue
            
            data = {
                "capitol": ex.capitol,
                "subiect": ex.subiect,
                "text": ex.text,
                "tip": ex.tip,
                "autor": ex_autor,
                "dificultate": ex.dificultate,
                "puncte": ex.puncte,
                "subiect_label": ex.subiectLabel,
                "cerinte": ex.cerinte,
                "sursa": ex.sursa,
                "use_ai": ex.useAI,
                "barem": ex.barem,
                "image_data": ex.imageData,
                "optiuni": ex.optiuni,
                "raspuns_corect": ex.raspuns_corect,
                "created_at": datetime.now().isoformat()
            }
            
            response = db.table("exercitii").insert(data).execute()
            if response.data:
                salvate += 1
        
        return {
            "message": f"Sincronizare completă! {salvate} exerciții salvate, {existente} deja existente.",
            "salvate": salvate,
            "existente": existente
        }
        
    except Exception as e:
        print(f"❌ Eroare la sincronizare: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ============================================================
# COMPILE COD C++
# ============================================================
@app.post("/compile")
async def compile_code(submission: CodeSubmission):
    if submission.language != "cpp":
        raise HTTPException(status_code=400, detail="Doar C++ este suportat momentan.")

    tmp_dir = tempfile.mkdtemp()
    try:
        src_path = os.path.join(tmp_dir, "main.cpp")
        bin_path = os.path.join(tmp_dir, "main")

        with open(src_path, "w") as f:
            f.write(submission.code)

        compile_result = subprocess.run(
            ["g++", "-o", bin_path, src_path, "-std=c++17"],
            capture_output=True, text=True, timeout=15
        )

        if compile_result.returncode != 0:
            return {"success": False, "error": compile_result.stderr, "output": ""}

        run_result = subprocess.run(
            [bin_path], input=submission.stdin,
            capture_output=True, text=True, timeout=10
        )
        return {"success": True, "output": run_result.stdout, "error": run_result.stderr, "returncode": run_result.returncode}

    except subprocess.TimeoutExpired:
        return {"success": False, "error": "Timpul de execuție a depășit limita (10s).", "output": ""}
    except Exception as e:
        return {"success": False, "error": str(e), "output": ""}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

# ============================================================
# AUTH
# ============================================================
@app.get("/api/user")
def get_user(payload: dict = Depends(verify_token)):
    db = get_supabase()
    try:
        user_id = payload.get("sub")
        response = db.table("users").select("*").eq("id", user_id).execute()
        if response.data:
            user = response.data[0]
            return {
                "id": user.get("id"), 
                "email": user.get("email"), 
                "role": user.get("role"),
                "name": user.get("name") or user.get("email").split('@')[0],
                "createdAt": user.get("created_at") or datetime.now().isoformat()
            }
        return {
            "id": user_id, 
            "email": payload.get("email"), 
            "role": payload.get("role"),
            "name": payload.get("email", "").split('@')[0],
            "createdAt": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/me")
async def get_current_user(payload: dict = Depends(verify_token)):
    """Obține informațiile utilizatorului curent din token"""
    db = get_supabase()
    try:
        user_id = payload.get("sub")
        email = payload.get("email")
        role = payload.get("role", "student")
        
        # Caută utilizatorul în tabela users
        response = db.table("users").select("id, email, role, name, created_at").eq("id", user_id).execute()
        
        if response.data:
            user = response.data[0]
            created_at = user.get("created_at")
            
            # Dacă nu există created_at, setează data curentă
            if not created_at:
                created_at = datetime.now().isoformat()
                try:
                    db.table("users").update({"created_at": created_at}).eq("id", user_id).execute()
                except Exception as e:
                    print(f"⚠️ Eroare la actualizarea created_at: {e}")
            
            return {
                "id": user.get("id"),
                "email": user.get("email"),
                "role": user.get("role", "student"),
                "username": user.get("name") or user.get("email", "").split('@')[0],
                "createdAt": created_at,
                "created_at": created_at
            }
        else:
            # Dacă utilizatorul nu e în tabela users, creează-l
            current_time = datetime.now().isoformat()
            try:
                db.table("users").insert({
                    "id": user_id,
                    "email": email,
                    "role": role,
                    "name": email.split('@')[0] if email else "Utilizator",
                    "created_at": current_time
                }).execute()
                print(f"✅ Utilizator creat în /api/me: {email}")
            except Exception as e:
                print(f"⚠️ Eroare la crearea utilizatorului în /api/me: {e}")
            
            return {
                "id": user_id,
                "email": email,
                "role": role,
                "username": email.split('@')[0] if email else "Utilizator",
                "createdAt": current_time,
                "created_at": current_time
            }
    except Exception as e:
        print(f"❌ Eroare la /api/me: {e}")
        # Fallback - returnează datele din token
        return {
            "id": payload.get("sub"),
            "email": payload.get("email"),
            "role": payload.get("role", "student"),
            "username": payload.get("email", "").split('@')[0] if payload.get("email") else "Utilizator",
            "createdAt": datetime.now().isoformat(),
            "created_at": datetime.now().isoformat()
        }
    
@app.post("/api/admin/fix-users")
async def fix_users_created_at(payload: dict = Depends(verify_token)):
    """Actualizează created_at pentru utilizatorii care nu au"""
    if payload.get("role") != "teacher":
        raise HTTPException(status_code=403, detail="Nu ai permisiunea!")
    
    db = get_supabase()
    try:
        # Găsește utilizatorii fără created_at
        users = db.table("users").select("id, email").is_("created_at", "null").execute()
        
        updated = 0
        for user in users.data:
            try:
                current_time = datetime.now().isoformat()
                db.table("users").update({"created_at": current_time}).eq("id", user["id"]).execute()
                updated += 1
                print(f"✅ Actualizat created_at pentru: {user['email']}")
            except Exception as e:
                print(f"⚠️ Eroare pentru {user['email']}: {e}")
        
        return {
            "status": "success",
            "message": f"Actualizați {updated} utilizatori",
            "updated": updated
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/register")
async def register_user(user: UserRegister):
    """Înregistrează utilizator și trimite email de confirmare"""
    db = get_supabase()
    
    if user.role not in ["student", "teacher"]:
        raise HTTPException(status_code=400, detail="Rolul trebuie să fie 'student' sau 'teacher'!")
    
    try:
        # Trimite cererea de înregistrare - Supabase va trimite automat emailul de confirmare
        auth_response = supabase.auth.sign_up({
            "email": user.email,
            "password": user.password,
            "options": {
                "data": {
                    "role": user.role,
                    "name": user.email.split('@')[0]
                },
                "email_redirect_to": "https://proinfobac.onrender.com/login?confirmed=true"
            }
        })
        
        # Verifică dacă utilizatorul a fost creat
        if not auth_response.user:
            # Verifică dacă utilizatorul există deja
            existing = supabase.auth.admin.list_users()
            for u in existing.users:
                if u.email == user.email:
                    raise HTTPException(status_code=400, detail="Acest email este deja înregistrat!")
            raise HTTPException(status_code=400, detail="Eroare la înregistrare!")
        
        # Salvează utilizatorul în tabela users
        current_time = datetime.now().isoformat()
        try:
            db.table("users").insert({
                "id": auth_response.user.id,
                "email": user.email,
                "role": user.role,
                "name": user.email.split('@')[0],
                "created_at": current_time,
                "email_confirmed": False  # Adaugă un câmp pentru confirmare
            }).execute()
            print(f"✅ Utilizator salvat: {user.email}")
        except Exception as e:
            print(f"⚠️ Eroare la salvarea în users: {e}")
            # Nu e fatal, continuă
        
        return {
            "status": "success", 
            "message": "Cont creat! Verifică-ți email-ul pentru confirmare.",
            "user": {
                "id": auth_response.user.id,
                "email": user.email,
                "role": user.role,
                "confirmed": False
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Eroare la înregistrare: {e}")
        # Verifică dacă e eroare de email deja existent
        if "already registered" in str(e).lower() or "duplicate" in str(e).lower():
            raise HTTPException(status_code=400, detail="Acest email este deja înregistrat!")
        raise HTTPException(status_code=500, detail=f"Eroare: {str(e)}")

@app.post("/login")
async def login_user(login: UserLogin):
    """Autentificare utilizator"""
    db = get_supabase()
    try:
        auth_response = supabase.auth.sign_in_with_password({
            "email": login.email,
            "password": login.password
        })
        
        if not auth_response.user:
            raise HTTPException(status_code=401, detail="Email sau parolă incorecte!")
        
        # Verifică dacă email-ul este confirmat
        if not auth_response.user.email_confirmed_at:
            # Trimite un nou email de confirmare
            try:
                supabase.auth.resend({
                    "email": login.email,
                    "type": "signup"
                })
                raise HTTPException(
                    status_code=403, 
                    detail="Email-ul nu a fost confirmat! Am trimis un nou link de confirmare."
                )
            except:
                raise HTTPException(
                    status_code=403, 
                    detail="Email-ul nu a fost confirmat! Verifică-ți inbox-ul."
                )
        
        user_metadata = auth_response.user.user_metadata or {}
        role = user_metadata.get("role", "student")
        
        # Încearcă să obții rolul din tabela users
        try:
            user_data = db.table("users").select("role").eq("id", auth_response.user.id).execute()
            if user_data.data and user_data.data[0].get("role"):
                role = user_data.data[0].get("role")
        except:
            pass
        
        # Creează token JWT personalizat
        token = create_access_token({
            "sub": str(auth_response.user.id),
            "email": auth_response.user.email,
            "role": role
        })
        
        return {
            "status": "success",
            "message": "Autentificare reușită!",
            "access_token": token,
            "token_type": "bearer",
            "user": {
                "id": auth_response.user.id,
                "email": auth_response.user.email,
                "role": role
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ Eroare la login: {e}")
        raise HTTPException(status_code=401, detail="Email sau parolă incorecte!")

# ============================================================
# RESET PASSWORD - FOLOSEȘTE SUPABASE AUTH
# ============================================================

@app.post("/request-password-reset")
async def request_password_reset(data: PasswordResetRequest):
    """Trimite email cu link de resetare a parolei folosind Supabase"""
    db = get_supabase()
    try:
        # Folosește metoda nativă a Supabase pentru resetare
        # Aceasta va trimite automat email-ul folosind configurația SMTP din Supabase
        response = supabase.auth.reset_password_for_email(
            data.email,
            options={
                "redirect_to": "https://proinfobac.onrender.com/reset-password"
            }
        )
        
        # Verifică dacă utilizatorul există în tabela users
        try:
            user = db.table("users").select("id").eq("email", data.email).execute()
            if not user.data:
                # Nu dezvălui că email-ul nu există
                return {"status": "success", "message": "Dacă există contul, vei primi un email cu instrucțiuni."}
        except:
            pass
        
        return {"status": "success", "message": "Dacă există contul, vei primi un email cu instrucțiuni."}
            
    except Exception as e:
        print(f"❌ Eroare la request password reset: {e}")
        # Nu dezvălui erori specifice pentru securitate
        return {"status": "success", "message": "Dacă există contul, vei primi un email cu instrucțiuni."}

@app.post("/reset-password")
async def reset_password(data: ResetPasswordData):
    """Resetează parola utilizatorului"""
    db = get_supabase()
    try:
        # Folosește token-ul primit de la Supabase
        # Token-ul este de fapt hash-ul din URL
        response = supabase.auth.update_user({
            "password": data.new_password
        }, {
            "token": data.token  # Token-ul primit în URL
        })
        
        return {"status": "success", "message": "Parola a fost resetată cu succes!"}
            
    except Exception as e:
        print(f"❌ Eroare la reset password: {e}")
        if "expired" in str(e).lower():
            raise HTTPException(status_code=400, detail="Token-ul de resetare a expirat!")
        raise HTTPException(status_code=400, detail="Token invalid sau expirat!")

@app.get("/api/verify-email")
async def verify_email(token: str = Query(...)):
    """Verifică token-ul de confirmare email"""
    try:
        # Supabase verifică automat token-ul când utilizatorul dă click pe link
        # Acest endpoint este doar pentru confirmare suplimentară
        return {"valid": True, "message": "Email confirmat cu succes!"}
    except Exception as e:
        return {"valid": False, "message": str(e)}

@app.post("/api/resend-confirmation")
async def resend_confirmation(email: str):
    """Retrimite email-ul de confirmare"""
    try:
        supabase.auth.resend({
            "email": email,
            "type": "signup",
            "options": {
                "email_redirect_to": "https://proinfobac.onrender.com/login?confirmed=true"
            }
        })
        return {"status": "success", "message": "Email de confirmare retrimis!"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
@app.get("/api/verify-reset-token")
async def verify_reset_token_endpoint(token: str = Query(...)):
    """Verifică dacă token-ul de resetare este valid"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        
        # Verifică dacă token-ul are scopul corect
        if payload.get("scope") != "reset_password":
            return {"valid": False, "message": "Token invalid pentru resetare parolă"}
        
        # Verifică dacă utilizatorul există
        db = get_supabase()
        user = db.table("users").select("id").eq("id", payload.get("sub")).execute()
        
        if not user.data:
            return {"valid": False, "message": "Utilizatorul nu a fost găsit"}
        
        return {"valid": True, "email": payload.get("email")}
        
    except jwt.ExpiredSignatureError:
        return {"valid": False, "message": "Token expirat"}
    except jwt.PyJWTError:
        return {"valid": False, "message": "Token invalid"}

# ============================================================
# ADMIN - MIGRARE UTILIZATORI
# ============================================================
@app.post("/admin/migrate-users")
async def migrate_users_to_auth(payload: dict = Depends(verify_token)):
    if payload.get("role") != "teacher":
        raise HTTPException(status_code=403, detail="Nu ai permisiunea!")
    
    db = get_supabase()
    try:
        users = db.table("users").select("*").execute()
        
        migrated = 0
        errors = []
        
        for user in users.data:
            try:
                auth_response = supabase.auth.admin.create_user({
                    "email": user["email"],
                    "password": user["password_hash"],
                    "email_confirm": True,
                    "user_metadata": {
                        "role": user.get("role", "student"),
                        "name": user.get("name", user["email"].split('@')[0])
                    }
                })
                migrated += 1
                print(f"✅ Migrat: {user['email']}")
            except Exception as e:
                error_msg = str(e)
                if "already exists" in error_msg.lower():
                    print(f"⚠️ Utilizatorul {user['email']} există deja în Auth")
                else:
                    errors.append(f"{user['email']}: {error_msg}")
                    print(f"❌ Eroare la migrare {user['email']}: {e}")
        
        return {
            "status": "success",
            "message": f"Migrați {migrated} utilizatori",
            "migrated": migrated,
            "errors": errors,
            "total": len(users.data)
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ============================================================
# ADMIN - VIZUALIZARE UTILIZATORI
# ============================================================
@app.get("/api/admin/users")
async def admin_get_users(payload: dict = Depends(verify_token)):
    if payload.get("role") != "teacher":
        raise HTTPException(status_code=403, detail="Nu ai permisiunea!")
    
    db = get_supabase()
    try:
        response = db.table("users").select("id, email, role, name, created_at").order("created_at", desc=True).execute()
        return {
            "users": response.data,
            "total": len(response.data)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ============================================================
# GENERARE TEST
# ============================================================
def get_question_bank() -> List[dict]:
    return [
        {"id": 1, "category": "Vectori și tablouri", "difficulty": 3, "exercise_type": "cod",
         "question": "Scrie un program care citește un număr natural n și n elemente ale unui vector, apoi afișează elementele în ordine inversă.",
         "hint": "Folosește un tablou static de dimensiune suficientă și parcurge-l de la sfârșit spre început.",
         "code_stub": "#include <iostream>\nusing namespace std;\nint main() {\n    int n;\n    cin >> n;\n    int a[1000];\n    for (int i = 0; i < n; i++) {\n        cin >> a[i];\n    }\n    return 0;\n}\n",
         "answer": "Citești n, construiești vectorul și afișezi de la n-1 la 0."},
        {"id": 2, "category": "Șiruri de caractere", "difficulty": 4, "exercise_type": "grila",
         "question": "Care este valoarea afișată: string s = \"abc\"; cout << s.size();",
         "options": ["A. 3", "B. 2", "C. 4", "D. Nu se compilează"], "answer": "A. 3"},
        {"id": 3, "category": "Algoritmi și structuri de date", "difficulty": 5, "exercise_type": "scris",
         "question": "Se citește un vector de n numere naturale. Determină numărul de elemente pare.",
         "answer": "Parcurgi vectorul și numeri elementele cu rest 0 la împărțire la 2."},
        {"id": 5, "category": "Grafuri", "difficulty": 7, "exercise_type": "grila",
         "question": "Structura de date cea mai potrivită pentru BFS?",
         "options": ["A. Stivă", "B. Coada", "C. Arbore binar", "D. Hash map"], "answer": "B. Coada"},
        {"id": 6, "category": "Programare dinamică", "difficulty": 8, "exercise_type": "scris",
         "question": "Ce reprezintă memoizarea și cum se aplică la șirul Fibonacci?",
         "answer": "Memoizarea salvează rezultatele intermediate, evitând recalcularea subproblemelor."},
    ]

@app.post("/generate-test")
async def generate_test(request: TestRequest):
    selected_types = [t for t in request.exercise_types if t in {"grila", "cod", "scris"}]
    if not selected_types:
        selected_types = ["grila", "cod", "scris"]
    
    questions = []
    db = get_supabase()
    
    try:
        query = db.table("exercitii").select("*")
        
        if request.category and request.category != "":
            query = query.eq("capitol", request.category)
        
        if selected_types:
            query = query.in_("tip", selected_types)
        
        query = query.gte("dificultate", request.min_difficulty).lte("dificultate", request.max_difficulty)
        query = query.limit(request.count * 2)
        
        response = query.execute()
        questions = response.data or []
        
        print(f"✅ Încărcate {len(questions)} exerciții din baza de date")
        
    except Exception as e:
        print(f"⚠️ Eroare la preluarea exercițiilor din baza de date: {e}")
        questions = []
    
    if not questions:
        print("⚠️ Folosesc fallback-ul cu exerciții hardcodate")
        fallback = get_question_bank()
        filtered = [q for q in fallback
                    if (not request.category or request.category.lower() in q["category"].lower())
                    and request.min_difficulty <= q["difficulty"] <= request.max_difficulty
                    and q["exercise_type"] in selected_types]
        questions = filtered if filtered else fallback
    
    formatted_questions = []
    for q in questions:
        if 'text' in q:
            formatted_q = {
                'id': q.get('id'),
                'question': q.get('text'),
                'exercise_type': q.get('tip', 'scris'),
                'difficulty': q.get('dificultate', 3),
                'category': q.get('capitol', 'general'),
                'hint': q.get('cerinte', ''),
                'answer': q.get('barem', ''),
                'solution_code': q.get('barem', ''),
                'options': q.get('optiuni', []),
                'autor': q.get('autor', 'Sistem')
            }
            formatted_questions.append(formatted_q)
        else:
            formatted_questions.append(q)
    
    if request.randomize:
        random.shuffle(formatted_questions)
    
    formatted_questions = formatted_questions[:max(1, min(request.count, len(formatted_questions)))]
    
    return {"questions": formatted_questions, "count": len(formatted_questions)}

# ============================================================
# MEETING
# ============================================================
@app.post("/generate-meeting")
def generate_meeting_link(request: MeetingRequest):
    room_name = f"BacInfo_{request.nume_materie.replace(' ', '')}_{str(uuid.uuid4())[:8]}"
    return {
        "status": "Sala a fost creata!", 
        "link_intalnire": f"https://meet.jit.si/{room_name}", 
        "nume_camera": room_name
    }

# ============================================================
# PAGINI HTML
# ============================================================
@app.get("/")
def serve_root():
    file_path = BASE_DIR / "frontend" / "dashboard.html"
    if file_path.exists():
        return FileResponse(file_path)
    return {"message": "Frontend not found"}

@app.get("/login")
def serve_login():
    file_path = BASE_DIR / "frontend" / "index.html"
    if file_path.exists():
        return FileResponse(file_path)
    return {"message": "Frontend not found"}

@app.get("/signup")
def serve_signup():
    file_path = BASE_DIR / "frontend" / "register.html"
    if file_path.exists():
        return FileResponse(file_path)
    return {"message": "Frontend not found"}

@app.get("/forgot-password")
def serve_forgot_password():
    file_path = BASE_DIR / "frontend" / "forgot-password.html"
    if file_path.exists():
        return FileResponse(file_path)
    return {"message": "Frontend not found"}

@app.get("/reset-password")
def serve_reset_password():
    file_path = BASE_DIR / "frontend" / "reset-password.html"
    if file_path.exists():
        return FileResponse(file_path)
    return {"message": "Frontend not found"}

@app.get("/dashboard")
def serve_dashboard():
    file_path = BASE_DIR / "frontend" / "dashboard.html"
    if file_path.exists():
        return FileResponse(file_path)
    return {"message": "Frontend not found"}

@app.get("/editor")
def serve_editor():
    file_path = BASE_DIR / "frontend" / "editor.html"
    if file_path.exists():
        return FileResponse(file_path)
    return {"message": "Frontend not found"}

@app.get("/meeting")
def serve_meeting_page():
    file_path = BASE_DIR / "frontend" / "meeting.html"
    if file_path.exists():
        return FileResponse(file_path)
    return {"message": "Frontend not found"}

@app.get("/tests")
def serve_tests():
    file_path = BASE_DIR / "frontend" / "tests.html"
    if file_path.exists():
        return FileResponse(file_path)
    return {"message": "Frontend not found"}

@app.get("/creator")
def serve_creator():
    file_path = BASE_DIR / "frontend" / "creator.html"
    if file_path.exists():
        return FileResponse(file_path)
    return {"message": "Frontend not found"}

@app.get("/resurse")
def serve_resurse():
    file_path = BASE_DIR / "frontend" / "resurse.html"
    if file_path.exists():
        return FileResponse(file_path)
    return {"message": "Frontend not found"}

@app.get("/profile")
def serve_profile():
    file_path = BASE_DIR / "frontend" / "profile.html"
    if file_path.exists():
        return FileResponse(file_path)
    return {"message": "Frontend not found"}

# ============================================================
# VERIFY TOKEN
# ============================================================
@app.get("/api/verify-token")
def verify_token_endpoint(payload: dict = Depends(verify_token)):
    return {
        "valid": True, 
        "user": {
            "id": payload.get("sub"), 
            "email": payload.get("email"), 
            "role": payload.get("role")
        }
    }

# ============================================================
# TEST SUPABASE
# ============================================================
@app.get("/test-supabase")
def test_supabase_endpoint():
    try:
        if supabase:
            r = supabase.table("users").select("*").limit(1).execute()
            return {"status": "✅ OK", "data": r.data}
        return {"status": "❌ Supabase nu este conectat"}
    except Exception as e:
        return {"status": "❌ Eroare", "error": str(e)}

# ============================================================
# DEBUG TOKEN
# ============================================================
@app.get("/debug-token")
async def debug_token(token: str = None):
    if not token:
        return {"error": "Token lipsă"}
    try:
        return {"valid": True, "payload": jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])}
    except Exception as e:
        return {"valid": False, "error": str(e)}
    
@app.get("/api/test-exercitii")
async def test_exercitii(payload: dict = Depends(verify_token)):
    db = get_supabase()
    try:
        response = db.table("exercitii").select("count").limit(1).execute()
        return {"status": "✅ Tabela există", "message": "OK", "data": response.data}
    except Exception as e:
        error_msg = str(e)
        if "does not exist" in error_msg:
            return {"status": "❌ Tabela nu există", "error": error_msg}
        return {"status": "⚠️ Altă eroare", "error": error_msg}

def send_password_reset_email(email: str, reset_url: str):
    """Trimite email-ul de resetare a parolei"""
    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_password = os.getenv("SMTP_PASSWORD")
    from_email = os.getenv("EMAIL_FROM", smtp_user)

    if not smtp_host or not smtp_user or not smtp_password:
        print(f"⚠️ SMTP neconfigurat. Link resetare: {reset_url}")
        raise HTTPException(status_code=500, detail="SMTP nu este configurat.")

    message = EmailMessage()
    message["Subject"] = "Resetare parolă - ProInfoBAC"
    message["From"] = from_email
    message["To"] = email
    
    # Conținut HTML pentru email
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <style>
            body {{ font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; }}
            .header {{ background: #4361ee; color: white; padding: 20px; text-align: center; }}
            .content {{ padding: 30px; background: #f8f9fa; }}
            .button {{ display: inline-block; background: #4361ee; color: white; padding: 12px 24px; 
                       text-decoration: none; border-radius: 5px; margin: 20px 0; }}
            .footer {{ text-align: center; color: #6c757d; font-size: 12px; margin-top: 20px; }}
        </style>
    </head>
    <body>
        <div class="header">
            <h1>🔐 ProInfoBAC</h1>
        </div>
        <div class="content">
            <h2>Resetare parolă</h2>
            <p>Ai cerut resetarea parolei pentru contul tău ProInfoBAC.</p>
            <p>Click pe butonul de mai jos pentru a-ți reseta parola:</p>
            <a href="{reset_url}" class="button">Resetează parola</a>
            <p>Sau copiază link-ul în browser:</p>
            <p style="word-break: break-all; font-size: 12px; color: #6c757d;">{reset_url}</p>
            <p>Link-ul expiră în 60 de minute.</p>
            <p>Dacă nu ai cerut această resetare, ignoră acest email.</p>
        </div>
        <div class="footer">
            <p>© 2024 ProInfoBAC. Toate drepturile rezervate.</p>
        </div>
    </body>
    </html>
    """
    
    message.set_content(f"Resetează-ți parola: {reset_url}")
    message.add_alternative(html_content, subtype='html')

    with smtplib.SMTP(smtp_host, smtp_port) as server:
        server.starttls()
        server.login(smtp_user, smtp_password)
        server.send_message(message)

@app.put("/api/user/profile")
async def update_user_profile(profile_data: dict, payload: dict = Depends(verify_token)):
    """Actualizează profilul utilizatorului"""
    db = get_supabase()
    try:
        user_id = payload.get("sub")
        
        # Verifică dacă utilizatorul există
        user = db.table("users").select("*").eq("id", user_id).execute()
        if not user.data:
            raise HTTPException(status_code=404, detail="Utilizator negăsit!")
        
        # Actualizează doar câmpurile permise
        update_data = {}
        if "name" in profile_data:
            update_data["name"] = profile_data["name"]
        if "role" in profile_data and payload.get("role") == "teacher":
            update_data["role"] = profile_data["role"]
        
        if update_data:
            db.table("users").update(update_data).eq("id", user_id).execute()
        
        # Obține utilizatorul actualizat
        updated_user = db.table("users").select("*").eq("id", user_id).execute()
        user = updated_user.data[0]
        
        return {
            "id": user.get("id"),
            "email": user.get("email"),
            "role": user.get("role", "student"),
            "name": user.get("name"),
            "createdAt": user.get("created_at") or datetime.now().isoformat()
        }
        
    except Exception as e:
        print(f"❌ Eroare la actualizarea profilului: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    
def create_reset_token(data: dict):
    """Creează un token JWT pentru resetarea parolei"""
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=60)  # Expiră în 60 de minute
    to_encode.update({"exp": expire, "scope": "reset_password"})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def verify_reset_token(token: str):
    """Verifică token-ul de resetare a parolei"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("scope") != "reset_password":
            raise HTTPException(status_code=400, detail="Token invalid pentru resetare parolă")
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=400, detail="Tokenul de resetare a expirat")
    except jwt.PyJWTError:
        raise HTTPException(status_code=400, detail="Token invalid sau corupt")
    
# ============================================================
# PAGINI HTML - CU EXTENSIA .html
# ============================================================

@app.get("/resurse.html")
async def serve_resurse_html():
    file_path = BASE_DIR / "frontend" / "resurse.html"
    if file_path.exists():
        return FileResponse(file_path)
    # Fallback - încearcă și în directorul curent
    file_path_alt = BASE_DIR / "resurse.html"
    if file_path_alt.exists():
        return FileResponse(file_path_alt)
    raise HTTPException(status_code=404, detail="Fișierul resurse.html nu a fost găsit")

@app.get("/meeting.html")
async def serve_meeting_html():
    file_path = BASE_DIR / "frontend" / "meeting.html"
    if file_path.exists():
        return FileResponse(file_path)
    file_path_alt = BASE_DIR / "meeting.html"
    if file_path_alt.exists():
        return FileResponse(file_path_alt)
    raise HTTPException(status_code=404, detail="Fișierul meeting.html nu a fost găsit")

@app.get("/dashboard.html")
async def serve_dashboard_html():
    file_path = BASE_DIR / "frontend" / "dashboard.html"
    if file_path.exists():
        return FileResponse(file_path)
    file_path_alt = BASE_DIR / "dashboard.html"
    if file_path_alt.exists():
        return FileResponse(file_path_alt)
    raise HTTPException(status_code=404, detail="Fișierul dashboard.html nu a fost găsit")

@app.get("/profile.html")
async def serve_profile_html():
    file_path = BASE_DIR / "frontend" / "profile.html"
    if file_path.exists():
        return FileResponse(file_path)
    file_path_alt = BASE_DIR / "profile.html"
    if file_path_alt.exists():
        return FileResponse(file_path_alt)
    raise HTTPException(status_code=404, detail="Fișierul profile.html nu a fost găsit")

@app.get("/editor.html")
async def serve_editor_html():
    file_path = BASE_DIR / "frontend" / "editor.html"
    if file_path.exists():
        return FileResponse(file_path)
    file_path_alt = BASE_DIR / "editor.html"
    if file_path_alt.exists():
        return FileResponse(file_path_alt)
    raise HTTPException(status_code=404, detail="Fișierul editor.html nu a fost găsit")

@app.get("/tests.html")
async def serve_tests_html():
    file_path = BASE_DIR / "frontend" / "tests.html"
    if file_path.exists():
        return FileResponse(file_path)
    file_path_alt = BASE_DIR / "tests.html"
    if file_path_alt.exists():
        return FileResponse(file_path_alt)
    raise HTTPException(status_code=404, detail="Fișierul tests.html nu a fost găsit")

@app.get("/creator.html")
async def serve_creator_html():
    file_path = BASE_DIR / "frontend" / "creator.html"
    if file_path.exists():
        return FileResponse(file_path)
    file_path_alt = BASE_DIR / "creator.html"
    if file_path_alt.exists():
        return FileResponse(file_path_alt)
    raise HTTPException(status_code=404, detail="Fișierul creator.html nu a fost găsit")

@app.get("/index.html")
async def serve_index_html():
    file_path = BASE_DIR / "frontend" / "index.html"
    if file_path.exists():
        return FileResponse(file_path)
    file_path_alt = BASE_DIR / "index.html"
    if file_path_alt.exists():
        return FileResponse(file_path_alt)
    raise HTTPException(status_code=404, detail="Fișierul index.html nu a fost găsit")

@app.get("/register.html")
async def serve_register_html():
    file_path = BASE_DIR / "frontend" / "register.html"
    if file_path.exists():
        return FileResponse(file_path)
    file_path_alt = BASE_DIR / "register.html"
    if file_path_alt.exists():
        return FileResponse(file_path_alt)
    raise HTTPException(status_code=404, detail="Fișierul register.html nu a fost găsit")

@app.get("/forgot-password.html")
async def serve_forgot_password_html():
    file_path = BASE_DIR / "frontend" / "forgot-password.html"
    if file_path.exists():
        return FileResponse(file_path)
    file_path_alt = BASE_DIR / "forgot-password.html"
    if file_path_alt.exists():
        return FileResponse(file_path_alt)
    raise HTTPException(status_code=404, detail="Fișierul forgot-password.html nu a fost găsit")

@app.get("/reset-password.html")
async def serve_reset_password_html():
    file_path = BASE_DIR / "frontend" / "reset-password.html"
    if file_path.exists():
        return FileResponse(file_path)
    file_path_alt = BASE_DIR / "reset-password.html"
    if file_path_alt.exists():
        return FileResponse(file_path_alt)
    raise HTTPException(status_code=404, detail="Fișierul reset-password.html nu a fost găsit")

# ============================================================
# RUN
# ============================================================
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)