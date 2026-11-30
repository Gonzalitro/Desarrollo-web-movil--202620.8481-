from fastapi import APIRouter, HTTPException, status, Depends
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, EmailStr
from passlib.context import CryptContext
import hashlib, jwt
from datetime import datetime, timedelta, timezone
from database import db
from secrets_manager import obtener_secreto

router = APIRouter(prefix="/api/clients", tags=["Clients"])
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
SECRET_KEY = obtener_secreto("JWT_SECRET_KEY")
ALGORITHM = "HS256"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/clients/login")

def hashear_password(password: str) -> str:
    try:
        return pwd_context.hash(password[:72])
    except Exception:
        return "sha256$" + hashlib.sha256(password.encode()).hexdigest()

def verificar_password(plain: str, hashed: str) -> bool:
    if hashed.startswith("sha256$"):
        return hashed == "sha256$" + hashlib.sha256(plain.encode()).hexdigest()
    try:
        return pwd_context.verify(plain[:72], hashed)
    except Exception:
        return False

def crear_token(email: str, rol: str = "cliente", minutos: int = 120):
    expiracion = datetime.now(timezone.utc) + timedelta(minutes=minutos)
    return jwt.encode({"sub": email, "rol": rol, "exp": expiracion}, SECRET_KEY, algorithm=ALGORITHM)

async def verificar_usuario(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email = payload.get("sub")
        if email is None:
            raise HTTPException(status_code=401, detail="Token inválido: sin sujeto")
        return {"email": email, "rol": payload.get("rol", "cliente")}
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Sesión expirada. Inicia sesión nuevamente.")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Token inválido o malformado")

class UserCreate(BaseModel):
    nombre_usuario: str
    email: EmailStr
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

@router.post("/register", status_code=status.HTTP_201_CREATED)
async def registrar_cliente(user: UserCreate):
    if len(user.password) < 4:
        raise HTTPException(status_code=400, detail="La contraseña debe tener al menos 4 caracteres")
    if await db.clients.find_one({"email": user.email}):
        raise HTTPException(status_code=400, detail="El correo ya está registrado")
    nuevo_cliente = {
        "nombre_usuario": user.nombre_usuario.strip(),
        "email": user.email.lower().strip(),
        "password_hash": hashear_password(user.password),
        "rol": "cliente",
    }
    await db.clients.insert_one(nuevo_cliente)
    token = crear_token(nuevo_cliente["email"], "cliente")
    return {"mensaje": "Usuario registrado exitosamente", "access_token": token, "token_type": "bearer", "usuario": nuevo_cliente["nombre_usuario"], "email": nuevo_cliente["email"]}

@router.post("/login")
async def iniciar_sesion(user: UserLogin):
    email_norm = user.email.lower().strip()
    db_user = await db.clients.find_one({"email": email_norm})
    if not db_user or not verificar_password(user.password, db_user["password_hash"]):
        raise HTTPException(status_code=401, detail="Correo o contraseña incorrectos")
    token = crear_token(email_norm, db_user.get("rol", "cliente"))
    return {"access_token": token, "token_type": "bearer", "usuario": db_user["nombre_usuario"], "email": email_norm, "rol": db_user.get("rol", "cliente")}

@router.get("/me")
async def perfil_actual(usuario: dict = Depends(verificar_usuario)):
    db_user = await db.clients.find_one({"email": usuario["email"]}, {"_id": 0, "password_hash": 0})
    if not db_user:
        raise HTTPException(status_code=404, detail="Perfil no encontrado")
    return db_user