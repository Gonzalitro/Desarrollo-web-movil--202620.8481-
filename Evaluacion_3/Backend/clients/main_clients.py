from fastapi import FastAPI, HTTPException, status, Header, Depends
from pydantic import BaseModel, EmailStr
from motor.motor_asyncio import AsyncIOMotorClient
from passlib.context import CryptContext
from datetime import datetime, timedelta, timezone
import hashlib, jwt, sys, os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from secrets_manager import obtener_secreto

app = FastAPI(title="Mr. Sandwich - Clients Microservice", version="2.0.0")

MONGO_URI = obtener_secreto("MONGO_URI", "mongodb://localhost:27017")
SECRET_KEY = obtener_secreto("JWT_SECRET_KEY")
INTERNAL_API_KEY = obtener_secreto("INTERNAL_API_KEY")
ALGORITHM = "HS256"

client_mongo = AsyncIOMotorClient(MONGO_URI)
db = client_mongo["mr_sandwich_clients"]
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def verificar_gateway_interno(x_internal_key: str | None = Header(default=None, alias="X-Internal-Key")):
    if x_internal_key != INTERNAL_API_KEY:
        raise HTTPException(status_code=403, detail="Acceso directo denegado al microservicio Clients. Use el API Gateway (8000).")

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

class UserCreate(BaseModel):
    nombre_usuario: str
    email: EmailStr
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

async def sembrar_clientes_base():
    if await db.clients.count_documents({"email": "cliente1@mrsandwich.cl"}) == 0:
        await db.clients.insert_many([
            {"nombre_usuario": "Cliente Uno", "email": "cliente1@mrsandwich.cl", "password_hash": hashear_password("123456"), "rol": "cliente"},
            {"nombre_usuario": "Cliente Dos", "email": "cliente2@mrsandwich.cl", "password_hash": hashear_password("123456"), "rol": "cliente"},
        ])

@app.on_event("startup")
async def startup():
    await sembrar_clientes_base()

@app.post("/api/clients/register", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verificar_gateway_interno)])
async def registrar_cliente(user: UserCreate):
    if len(user.password) < 4:
        raise HTTPException(status_code=400, detail="La contraseña debe tener al menos 4 caracteres")
    email_norm = user.email.lower().strip()
    if await db.clients.find_one({"email": email_norm}):
        raise HTTPException(status_code=400, detail="El correo ya está registrado")
    nuevo_cliente = {
        "nombre_usuario": user.nombre_usuario.strip(),
        "email": email_norm,
        "password_hash": hashear_password(user.password),
        "rol": "cliente",
    }
    await db.clients.insert_one(nuevo_cliente)
    token = crear_token(email_norm, "cliente")
    return {"mensaje": "Usuario registrado exitosamente", "access_token": token, "token_type": "bearer", "usuario": nuevo_cliente["nombre_usuario"], "email": email_norm}

@app.post("/api/clients/login", dependencies=[Depends(verificar_gateway_interno)])
async def iniciar_sesion(user: UserLogin):
    email_norm = user.email.lower().strip()
    db_user = await db.clients.find_one({"email": email_norm})
    if not db_user or not verificar_password(user.password, db_user["password_hash"]):
        raise HTTPException(status_code=401, detail="Correo o contraseña incorrectos")
    token = crear_token(email_norm, db_user.get("rol", "cliente"))
    return {"access_token": token, "token_type": "bearer", "usuario": db_user["nombre_usuario"], "email": email_norm, "rol": db_user.get("rol", "cliente")}

@app.get("/api/clients/me", dependencies=[Depends(verificar_gateway_interno)])
async def perfil_actual(x_user_email: str = Header(alias="X-User-Email")):
    db_user = await db.clients.find_one({"email": x_user_email}, {"_id": 0, "password_hash": 0})
    if not db_user:
        raise HTTPException(status_code=404, detail="Perfil no encontrado")
    return db_user

@app.get("/api/clients/interno/{email}", dependencies=[Depends(verificar_gateway_interno)])
async def obtener_cliente_interno(email: str):
    db_user = await db.clients.find_one({"email": email.lower().strip()}, {"_id": 0, "password_hash": 0})
    if not db_user:
        return {"nombre_usuario": "Cliente", "email": email}
    return db_user

@app.post("/api/clients/interno/reset", dependencies=[Depends(verificar_gateway_interno)])
async def reset_clients():
    await db.clients.delete_many({})
    await sembrar_clientes_base()
    return {"ok": True}