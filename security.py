import os
from datetime import datetime, timedelta, timezone
import bcrypt
import jwt
from cryptography.fernet import Fernet
from dotenv import load_dotenv

load_dotenv()

JWT_SECRET = os.getenv("JWT_SECRET")
FERNET_KEY = os.getenv("FERNET_KEY")
if not JWT_SECRET or not FERNET_KEY:
    raise RuntimeError("JWT_SECRET and FERNET_KEY must be set in .env")
fernet = Fernet(FERNET_KEY.encode())
JWT_ALGORITHM = "HS256"
TOKEN_EXPIRE_MINUTES = 30

FERNET_KEY = os.getenv("FERNET_KEY")
fernet = Fernet(FERNET_KEY.encode())

# 1. Password Hash aur Verify (bcrypt)
def hash_password(plain_password: str) -> str:
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(plain_password.encode("utf-8"), salt)
    return hashed.decode("utf-8")

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))

# 2. Sensitive Field (phone_number) Encrypt aur Decrypt (Fernet)
def encrypt_text(plain_text: str) -> str:
    return fernet.encrypt(plain_text.encode("utf-8")).decode("utf-8")

def decrypt_text(cipher_text: str) -> str:
    return fernet.decrypt(cipher_text.encode("utf-8")).decode("utf-8")

# 3. JWT Token Banana aur Parhna (PyJWT)
def create_access_token(user_id: int, username: str, role: str) -> str:
    expire_time = datetime.now(timezone.utc) + timedelta(minutes=TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "exp": expire_time,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None