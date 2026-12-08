import os
import shutil
import socket
import uuid
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from compressor import compress_any_file, decompress_text_file, decompress_zip_file
from database import Base, engine, get_db, is_db_alive
from models import SharedFile, User
from security import (
    create_access_token,
    decode_access_token,
    decrypt_text,
    encrypt_text,
    hash_password,
    verify_password,
)

load_dotenv()

SERVER_IP = os.getenv("SERVER_IP", "127.0.0.1")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"

# Database tables khud bana lein agar pehle se mojood na hon
Base.metadata.create_all(bind=engine)

app = FastAPI(title="CompressHub API", version="1.0.0")


# ==========================================
# CONSISTENT RESPONSE & ERROR HANDLERS
# ==========================================

def ok_response(message: str, data: dict | list | None = None, status_code: int = 200):
    return JSONResponse(
        status_code=status_code,
        content={"success": True, "message": message, "data": data},
    )


# Pydantic validation errors ko 422 ke bajaye 400 banana
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=400,
        content={"success": False, "message": "Invalid input data", "errors": exc.errors()},
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"success": False, "message": exc.detail},
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"success": False, "message": "Internal server error"},
    )


# ==========================================
# PYDANTIC REQUEST SCHEMAS
# ==========================================

class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=4)
    phone_number: str = Field(..., min_length=7, max_length=20)


class LoginRequest(BaseModel):
    username: str
    password: str


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str = Field(..., min_length=4)


# ==========================================
# AUTH DEPENDENCIES (401 & 403 CHECKS)
# ==========================================

def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get("access_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not logged in")

    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired session")

    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


# ==========================================
# 1. SYSTEM & NETWORK ENDPOINTS
# ==========================================

@app.get("/api/v1/health")
def health_check():
    return ok_response(
        "Health status fetched",
        {
            "hostname": socket.gethostname(),
            "IP": SERVER_IP,
            "database": is_db_alive(),
        },
    )


@app.get("/api/v1/whoami")
def whoami(request: Request):
    client_ip = request.client.host if request.client else "127.0.0.1"
    location_type = "LOCAL" if client_ip in ("127.0.0.1", "::1", SERVER_IP) else "REMOTE"
    return ok_response(
        "Client network info",
        {
            "client_ip": client_ip,
            "server_ip": SERVER_IP,
            "type": location_type,
        },
    )


# ==========================================
# 2. AUTHENTICATION ENDPOINTS
# ==========================================

@app.post("/api/v1/auth/register")
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.username == body.username).first()
    if existing:
        raise HTTPException(status_code=400, detail="Username already taken")

    new_user = User(
        username=body.username,
        password_hash=hash_password(body.password),
        role="user",
        encrypted_phone=encrypt_text(body.phone_number),
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return ok_response(
        "Account created successfully",
        {
            "id": new_user.id,
            "username": new_user.username,
            "role": new_user.role,
            "phone_number": decrypt_text(new_user.encrypted_phone),
        },
        status_code=201,
    )


@app.post("/api/v1/auth/login")
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == body.username).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Wrong username or password")

    token = create_access_token(user.id, user.username, user.role)

    response = ok_response(
        "Login successful",
        {
            "id": user.id,
            "username": user.username,
            "role": user.role,
            "phone_number": decrypt_text(user.encrypted_phone),
        },
    )
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        max_age=30 * 60,
    )
    return response


@app.post("/api/v1/auth/logout")
def logout():
    response = ok_response("Logged out successfully")
    response.delete_cookie("access_token")
    return response


@app.get("/api/v1/auth/me")
def get_me(current_user: User = Depends(get_current_user)):
    return ok_response(
        "Current user profile",
        {
            "id": current_user.id,
            "username": current_user.username,
            "role": current_user.role,
            "phone_number": decrypt_text(current_user.encrypted_phone),
        },
    )


@app.patch("/api/v1/auth/change-password")
def change_password(
    body: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(body.old_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Old password is incorrect")

    current_user.password_hash = hash_password(body.new_password)
    db.commit()
    return ok_response("Password updated successfully")


# Admin-only route
@app.get("/api/v1/admin/users")
def list_all_users(
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    users = db.query(User).all()
    user_list = [
        {
            "id": u.id,
            "username": u.username,
            "role": u.role,
            "phone_number": decrypt_text(u.encrypted_phone),
        }
        for u in users
    ]
    return ok_response("All registered users", user_list)


# ==========================================
# 3. FILE COMPRESS, SEND BY USERNAME, DECOMPRESS & DOWNLOAD
# ==========================================

@app.post("/api/v1/files/compress-and-send")
def compress_and_send_file(
    recipient_username: str = Form(...),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Target user ko PostgreSQL mein dhoondein
    recipient = db.query(User).filter(User.username == recipient_username).first()
    if not recipient:
        raise HTTPException(status_code=404, detail=f"User '{recipient_username}' does not exist")

    # Temporary raw file save karein
    os.makedirs("uploads/temp", exist_ok=True)
    os.makedirs("uploads/compressed", exist_ok=True)

    unique_prefix = uuid.uuid4().hex[:8]
    clean_filename = os.path.basename(file.filename or "uploaded_file")
    safe_name = f"{unique_prefix}_{clean_filename}"
    temp_path = os.path.join("uploads/temp", safe_name)

    with open(temp_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # File ko compress karein (Text -> Huffman, Baaki -> ZIP/Image/PDF/Video)
    try:
        stats = compress_any_file(temp_path, "uploads/compressed", safe_name)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

    # Database mein file record save karein aur recipient se link karein
    record = SharedFile(
        original_filename=clean_filename,
        stored_path=stats["stored_path"],
        file_category=stats["file_category"],
        algorithm_used=stats["algorithm_used"],
        original_size=stats["original_size"],
        compressed_size=stats["compressed_size"],
        space_saved_percent=stats["space_saved_percent"],
        time_taken_ms=stats["time_taken_ms"],
        sender_id=current_user.id,
        receiver_id=recipient.id,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return ok_response(
        f"File compressed and sent to {recipient.username}",
        {
            "file_id": record.id,
            "original_filename": record.original_filename,
            "sent_to": recipient.username,
            "category": record.file_category,
            "algorithm": record.algorithm_used,
            "original_size_bytes": record.original_size,
            "compressed_size_bytes": record.compressed_size,
            "space_saved_percent": record.space_saved_percent,
            "time_taken_ms": record.time_taken_ms,
        },
        status_code=201,
    )


@app.get("/api/v1/files/received")
def get_received_files(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    files = db.query(SharedFile).filter(SharedFile.receiver_id == current_user.id).all()
    result = []
    for f in files:
        sender = db.query(User).filter(User.id == f.sender_id).first()
        result.append(
            {
                "file_id": f.id,
                "original_filename": f.original_filename,
                "from_user": sender.username if sender else "unknown",
                "category": f.file_category,
                "algorithm": f.algorithm_used,
                "original_size_bytes": f.original_size,
                "compressed_size_bytes": f.compressed_size,
                "space_saved_percent": f.space_saved_percent,
                "time_taken_ms": f.time_taken_ms,
            }
        )
    return ok_response("Received files", result)


@app.get("/api/v1/files/sent")
def get_sent_files(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    files = db.query(SharedFile).filter(SharedFile.sender_id == current_user.id).all()
    result = []
    for f in files:
        receiver = db.query(User).filter(User.id == f.receiver_id).first()
        result.append(
            {
                "file_id": f.id,
                "original_filename": f.original_filename,
                "to_user": receiver.username if receiver else "unknown",
                "category": f.file_category,
                "algorithm": f.algorithm_used,
                "original_size_bytes": f.original_size,
                "compressed_size_bytes": f.compressed_size,
                "space_saved_percent": f.space_saved_percent,
                "time_taken_ms": f.time_taken_ms,
            }
        )
    return ok_response("Sent files", result)


@app.get("/api/v1/files/{file_id}/download")
def download_compressed_file(
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(SharedFile).filter(SharedFile.id == file_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="File not found")

    if current_user.id not in (record.sender_id, record.receiver_id):
        raise HTTPException(status_code=403, detail="You do not have permission to access this file")

    return FileResponse(
        path=record.stored_path,
        filename=os.path.basename(record.stored_path),
        media_type="application/octet-stream",
    )


@app.post("/api/v1/files/{file_id}/decompress")
def decompress_shared_file(
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(SharedFile).filter(SharedFile.id == file_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="File not found")

    if current_user.id not in (record.sender_id, record.receiver_id):
        raise HTTPException(status_code=403, detail="You do not have permission to access this file")

    os.makedirs("uploads/decompressed", exist_ok=True)

    if record.file_category == "text":
        out_path = os.path.join("uploads/decompressed", f"restored_{record.original_filename}")
        decompress_text_file(record.stored_path, out_path)
        return FileResponse(
            path=out_path,
            filename=f"restored_{record.original_filename}",
            media_type="text/plain",
        )

    elif record.file_category == "zip":
        extract_dir = os.path.join("uploads/decompressed", f"extracted_{record.id}")
        decompress_zip_file(record.stored_path, extract_dir)
        extracted_files = os.listdir(extract_dir)
        return ok_response(
            "ZIP archive extracted successfully",
            {"extracted_folder": extract_dir, "files": extracted_files},
        )

    else:
        # Image, PDF, aur Video seedha viewable/playable format mein compressed hain
        return FileResponse(
            path=record.stored_path,
            filename=os.path.basename(record.stored_path),
        )


@app.delete("/api/v1/files/{file_id}")
def delete_file(
    file_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    record = db.query(SharedFile).filter(SharedFile.id == file_id).first()
    if not record:
        raise HTTPException(status_code=404, detail="File not found")

    if record.sender_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the sender can delete this file")

    if record.stored_path and os.path.exists(record.stored_path):
        os.remove(record.stored_path)

    db.delete(record)
    db.commit()
    return ok_response("File deleted")