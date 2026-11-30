from fastapi import APIRouter, Depends, HTTPException, Header, Request
from pydantic import BaseModel
from typing import List, Optional
from bson import ObjectId
from datetime import datetime, timezone
from database import db
from clients.rutas import verificar_usuario

router = APIRouter(prefix="/api/orders", tags=["Orders"])

class ItemCarrito(BaseModel):
    nombre: str
    precio: int
    cantidad: int

class PedidoCreate(BaseModel):
    items: List[ItemCarrito]
    total: int

@router.post("/crear", status_code=201)
async def crear_pedido(pedido: PedidoCreate, request: Request, usuario: dict = Depends(verificar_usuario), x_idempotency_key: Optional[str] = Header(default=None, alias="X-Idempotency-Key")):
    if not pedido.items:
        raise HTTPException(status_code=400, detail="El carrito no puede estar vacío")
    email_actual = usuario["email"]
    correlation_id = getattr(request.state, "correlation_id", "N/A")
    if x_idempotency_key:
        pedido_previo = await db.orders.find_one({"email_cliente": email_actual, "idempotency_key": x_idempotency_key})
        if pedido_previo:
            return {"mensaje": "Operación idempotente: se retorna pedido ya registrado sin duplicar", "idempotente": True, "pedido_id": str(pedido_previo["_id"]), "estado": pedido_previo["estado"], "total": pedido_previo["total"], "correlation_id": correlation_id}
    total_calculado = 0
    for item in pedido.items:
        if item.cantidad <= 0:
            raise HTTPException(status_code=400, detail=f"Cantidad inválida para {item.nombre}")
        prod_db = await db.inventory.find_one({"nombre": item.nombre})
        if not prod_db:
            raise HTTPException(status_code=404, detail=f"Producto no disponible: {item.nombre}")
        if prod_db["stock"] < item.cantidad:
            raise HTTPException(status_code=409, detail=f"Stock insuficiente para {item.nombre} (disponible: {prod_db['stock']})")
        total_calculado += prod_db["precio"] * item.cantidad
    for item in pedido.items:
        await db.inventory.update_one({"nombre": item.nombre}, {"$inc": {"stock": -item.cantidad}})
    nuevo_pedido = {"email_cliente": email_actual, "items": [item.model_dump() for item in pedido.items], "total": total_calculado, "estado": "pendiente_pago", "idempotency_key": x_idempotency_key, "correlation_id": correlation_id, "creado_en": datetime.now(timezone.utc).isoformat()}
    resultado = await db.orders.insert_one(nuevo_pedido)
    return {"mensaje": "Pedido creado exitosamente", "idempotente": False, "pedido_id": str(resultado.inserted_id), "estado": "pendiente_pago", "total": total_calculado, "correlation_id": correlation_id}

@router.get("/mis-pedidos")
async def listar_mis_pedidos(usuario: dict = Depends(verificar_usuario)):
    cursor = db.orders.find({"email_cliente": usuario["email"]}).sort("_id", -1)
    pedidos = await cursor.to_list(length=50)
    for p in pedidos:
        p["pedido_id"] = str(p.pop("_id"))
    return {"pedidos": pedidos, "total": len(pedidos)}

@router.get("/{pedido_id}")
async def obtener_pedido_por_id(pedido_id: str, usuario: dict = Depends(verificar_usuario)):
    if not ObjectId.is_valid(pedido_id):
        raise HTTPException(status_code=400, detail="Identificador de pedido inválido")
    pedido_db = await db.orders.find_one({"_id": ObjectId(pedido_id)})
    if not pedido_db:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    if pedido_db["email_cliente"] != usuario["email"] and usuario.get("rol") != "operador":
        raise HTTPException(status_code=403, detail="Acceso denegado: no tienes permisos para consultar un pedido de otro cliente.")
    pedido_db["pedido_id"] = str(pedido_db.pop("_id"))
    return pedido_db