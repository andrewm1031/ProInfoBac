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
            # Returnează resursa pentru a fi adăugată instantaneu în UI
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