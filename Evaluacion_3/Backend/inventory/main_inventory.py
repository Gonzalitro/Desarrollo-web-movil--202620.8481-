from fastapi import FastAPI, HTTPException, Header, Depends
from pydantic import BaseModel
from typing import List
from motor.motor_asyncio import AsyncIOMotorClient
import sys, os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from secrets_manager import obtener_secreto
from inventory.rutas import CATALOGO_INICIAL

app = FastAPI(title="Mr. Sandwich - Inventory Microservice", version="2.0.0")

MONGO_URI = obtener_secreto("MONGO_URI", "mongodb://localhost:27017")
INTERNAL_API_KEY = obtener_secreto("INTERNAL_API_KEY")

client_mongo = AsyncIOMotorClient(MONGO_URI)
db = client_mongo["mr_sandwich_inventory"]

def verificar_gateway_interno(x_internal_key: str | None = Header(default=None, alias="X-Internal-Key")):
    if x_internal_key != INTERNAL_API_KEY:
        raise HTTPException(status_code=403, detail="Acceso directo denegado al microservicio Inventory. Use el API Gateway (8000).")

async def asegurar_catalogo():
    if await db.inventory.count_documents({}) == 0:
        await db.inventory.insert_many([dict(p) for p in CATALOGO_INICIAL])

@app.on_event("startup")
async def startup():
    await asegurar_catalogo()

@app.get("/api/inventory/productos", dependencies=[Depends(verificar_gateway_interno)])
async def obtener_catalogo(categoria: str | None = None, q: str | None = None):
    await asegurar_catalogo()
    filtro = {}
    if categoria:
        filtro["categoria"] = categoria
    if q:
        filtro["nombre"] = {"$regex": q, "$options": "i"}
    cursor = db.inventory.find(filtro, {"_id": 0})
    productos = await cursor.to_list(length=100)
    return {"catalogo": productos, "total": len(productos)}

@app.get("/api/inventory/productos/{nombre}", dependencies=[Depends(verificar_gateway_interno)])
async def obtener_producto(nombre: str):
    await asegurar_catalogo()
    prod = await db.inventory.find_one({"nombre": nombre}, {"_id": 0})
    if not prod:
        raise HTTPException(status_code=404, detail="Producto no encontrado en inventario")
    return prod

class ItemReserva(BaseModel):
    nombre: str
    cantidad: int

class SolicitudReserva(BaseModel):
    items: List[ItemReserva]

@app.post("/api/inventory/reservar", dependencies=[Depends(verificar_gateway_interno)])
async def reservar_stock(solicitud: SolicitudReserva):
    for item in solicitud.items:
        prod = await db.inventory.find_one({"nombre": item.nombre})
        if not prod or prod["stock"] < item.cantidad:
            raise HTTPException(status_code=409, detail=f"Stock insuficiente para {item.nombre}")
    for item in solicitud.items:
        await db.inventory.update_one({"nombre": item.nombre}, {"$inc": {"stock": -item.cantidad}})
    return {"mensaje": "Stock descontado correctamente"}

@app.post("/api/inventory/interno/reset", dependencies=[Depends(verificar_gateway_interno)])
async def reset_inventory():
    await db.inventory.delete_many({})
    await asegurar_catalogo()
    return {"ok": True, "productos_cargados": len(CATALOGO_INICIAL)}