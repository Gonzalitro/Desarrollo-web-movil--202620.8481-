from fastapi import FastAPI, HTTPException, Header, Depends
from pydantic import BaseModel
from typing import List, Optional
from bson import ObjectId
from datetime import datetime, timezone
from urllib.parse import quote
from motor.motor_asyncio import AsyncIOMotorClient
import httpx, sys, os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from secrets_manager import obtener_secreto

app = FastAPI(title="Mr. Sandwich - Orders Microservice", version="2.0.0")

MONGO_URI = obtener_secreto("MONGO_URI", "mongodb://localhost:27017")
INTERNAL_API_KEY = obtener_secreto("INTERNAL_API_KEY")
INVENTORY_URL = obtener_secreto("INVENTORY_URL", "http://127.0.0.1:8002")

client_mongo = AsyncIOMotorClient(MONGO_URI)
db = client_mongo["mr_sandwich_orders"]

def verificar_gateway_interno(x_internal_key: str | None = Header(default=None, alias="X-Internal-Key")):
    if x_internal_key != INTERNAL_API_KEY:
        raise HTTPException(status_code=403, detail="Acceso directo denegado al microservicio Orders. Use el API Gateway (8000).")

class ItemCarrito(BaseModel):
    nombre: str
    precio: int = 0
    cantidad: int

class PedidoCreate(BaseModel):
    items: List[ItemCarrito]
    total: int = 0

async def sembrar_pedido_ajeno():
    if await db.orders.count_documents({"idempotency_key": "SEED-AJENO-001"}) == 0:
        res = await db.orders.insert_one({
            "email_cliente": "cliente2@mrsandwich.cl",
            "items": [{"nombre": "Sandwich Umami", "precio": 6500, "cantidad": 1}],
            "total": 6500,
            "estado": "pagado",
            "idempotency_key": "SEED-AJENO-001",
            "correlation_id": "REQ-SEED001"
        })
        return str(res.inserted_id)
    doc = await db.orders.find_one({"idempotency_key": "SEED-AJENO-001"})
    return str(doc["_id"])

@app.on_event("startup")
async def startup():
    await sembrar_pedido_ajeno()

@app.post("/api/orders/crear", status_code=201, dependencies=[Depends(verificar_gateway_interno)])
async def crear_pedido(
    pedido: PedidoCreate,
    x_user_email: str = Header(alias="X-User-Email"),
    x_correlation_id: str = Header(default="N/A", alias="X-Correlation-ID"),
    x_idempotency_key: Optional[str] = Header(default=None, alias="X-Idempotency-Key")
):
    if not pedido.items:
        raise HTTPException(status_code=400, detail="El carrito no puede estar vacío")

    if x_idempotency_key:
        pedido_previo = await db.orders.find_one({"email_cliente": x_user_email, "idempotency_key": x_idempotency_key})
        if pedido_previo:
            return {"mensaje": "Operación idempotente: se retorna pedido ya registrado sin duplicar", "idempotente": True, "pedido_id": str(pedido_previo["_id"]), "estado": pedido_previo["estado"], "total": pedido_previo["total"], "correlation_id": x_correlation_id}

    total_calculado = 0
    items_oficiales = []
    headers_internos = {"X-Internal-Key": INTERNAL_API_KEY, "X-Correlation-ID": x_correlation_id}

    async with httpx.AsyncClient(timeout=5.0) as client_http:
        for item in pedido.items:
            if item.cantidad <= 0:
                raise HTTPException(status_code=400, detail=f"Cantidad inválida para {item.nombre}")
            resp_prod = await client_http.get(f"{INVENTORY_URL}/api/inventory/productos/{quote(item.nombre)}", headers=headers_internos)
            if resp_prod.status_code == 404:
                raise HTTPException(status_code=404, detail=f"Producto no disponible: {item.nombre}")
            resp_prod.raise_for_status()
            prod_inv = resp_prod.json()

            if prod_inv["stock"] < item.cantidad:
                raise HTTPException(status_code=409, detail=f"Stock insuficiente para {item.nombre} (disponible: {prod_inv['stock']})")

            precio_oficial = int(prod_inv["precio"])
            total_calculado += precio_oficial * item.cantidad
            items_oficiales.append({"nombre": prod_inv["nombre"], "precio": precio_oficial, "cantidad": item.cantidad})

        resp_reserva = await client_http.post(
            f"{INVENTORY_URL}/api/inventory/reservar",
            json={"items": [{"nombre": it["nombre"], "cantidad": it["cantidad"]} for it in items_oficiales]},
            headers=headers_internos
        )
        if resp_reserva.status_code != 200:
            raise HTTPException(status_code=resp_reserva.status_code, detail="No se pudo reservar stock en Inventory")

    nuevo_pedido = {
        "email_cliente": x_user_email,
        "items": items_oficiales,
        "total": total_calculado,
        "estado": "pendiente_pago",
        "idempotency_key": x_idempotency_key,
        "correlation_id": x_correlation_id,
        "creado_en": datetime.now(timezone.utc).isoformat()
    }
    resultado = await db.orders.insert_one(nuevo_pedido)
    return {"mensaje": "Pedido creado exitosamente", "idempotente": False, "pedido_id": str(resultado.inserted_id), "estado": "pendiente_pago", "total": total_calculado, "correlation_id": x_correlation_id}

@app.get("/api/orders/mis-pedidos", dependencies=[Depends(verificar_gateway_interno)])
async def listar_mis_pedidos(x_user_email: str = Header(alias="X-User-Email")):
    cursor = db.orders.find({"email_cliente": x_user_email}).sort("_id", -1)
    pedidos = await cursor.to_list(length=50)
    for p in pedidos:
        p["pedido_id"] = str(p.pop("_id"))
    return {"pedidos": pedidos, "total": len(pedidos)}

@app.get("/api/orders/{pedido_id}", dependencies=[Depends(verificar_gateway_interno)])
async def obtener_pedido_por_id(pedido_id: str, x_user_email: str = Header(alias="X-User-Email"), x_user_role: str = Header(default="cliente", alias="X-User-Role")):
    if not ObjectId.is_valid(pedido_id):
        raise HTTPException(status_code=400, detail="Identificador de pedido inválido")
    pedido_db = await db.orders.find_one({"_id": ObjectId(pedido_id)})
    if not pedido_db:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    if pedido_db["email_cliente"] != x_user_email and x_user_role != "operador":
        raise HTTPException(status_code=403, detail="Acceso denegado: no tienes permisos para consultar un pedido de otro cliente.")
    pedido_db["pedido_id"] = str(pedido_db.pop("_id"))
    return pedido_db

@app.get("/api/orders/interno/{pedido_id}", dependencies=[Depends(verificar_gateway_interno)])
async def obtener_pedido_interno(pedido_id: str):
    if not ObjectId.is_valid(pedido_id):
        raise HTTPException(status_code=400, detail="ID de pedido inválido")
    pedido_db = await db.orders.find_one({"_id": ObjectId(pedido_id)})
    if not pedido_db:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    pedido_db["pedido_id"] = str(pedido_db.pop("_id"))
    return pedido_db

@app.get("/api/orders/interno/cliente/{email}", dependencies=[Depends(verificar_gateway_interno)])
async def listar_pedidos_cliente_interno(email: str):
    cursor = db.orders.find({"email_cliente": email}).sort("_id", -1)
    pedidos = await cursor.to_list(length=20)
    for p in pedidos:
        p["id"] = str(p.pop("_id"))
    return pedidos

@app.patch("/api/orders/interno/{pedido_id}/pagado", dependencies=[Depends(verificar_gateway_interno)])
async def marcar_pedido_pagado(pedido_id: str):
    if not ObjectId.is_valid(pedido_id):
        raise HTTPException(status_code=400, detail="ID de pedido inválido")
    await db.orders.update_one({"_id": ObjectId(pedido_id)}, {"$set": {"estado": "pagado"}})
    return {"ok": True}

@app.post("/api/orders/interno/reset", dependencies=[Depends(verificar_gateway_interno)])
async def reset_orders():
    await db.orders.delete_many({})
    ajeno_id = await sembrar_pedido_ajeno()
    return {"ok": True, "pedido_ajeno_id": ajeno_id}