from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from bson import ObjectId
from datetime import datetime, timezone
from database import db
from clients.rutas import verificar_usuario

router = APIRouter(prefix="/api/payments", tags=["Payments"])

class PagoCreate(BaseModel):
    pedido_id: str
    monto_total: int

@router.post("/procesar")
async def procesar_pago(pago: PagoCreate, request: Request, usuario: dict = Depends(verificar_usuario)):
    if not ObjectId.is_valid(pago.pedido_id):
        raise HTTPException(status_code=400, detail="ID de pedido inválido")
    pedido_db = await db.orders.find_one({"_id": ObjectId(pago.pedido_id)})
    if not pedido_db:
        raise HTTPException(status_code=404, detail="Pedido no encontrado para procesar pago")
    if pedido_db["email_cliente"] != usuario["email"]:
        raise HTTPException(status_code=403, detail="No puedes pagar un pedido que no te pertenece")
    if pedido_db["estado"] == "pagado":
        pago_previo = await db.payments.find_one({"pedido_id": pago.pedido_id})
        return {"mensaje": "El pedido ya se encontraba pagado", "pago_id": str(pago_previo["_id"]) if pago_previo else "N/A", "estado": "Aprobado", "pedido_id": pago.pedido_id}
    correlation_id = getattr(request.state, "correlation_id", "N/A")
    nuevo_pago = {"pedido_id": pago.pedido_id, "email_cliente": usuario["email"], "monto_total": pedido_db["total"], "estado": "Aprobado", "correlation_id": correlation_id, "fecha_pago": datetime.now(timezone.utc).isoformat()}
    res_pago = await db.payments.insert_one(nuevo_pago)
    await db.orders.update_one({"_id": ObjectId(pago.pedido_id)}, {"$set": {"estado": "pagado"}})
    return {"mensaje": "Pago procesado exitosamente", "pago_id": str(res_pago.inserted_id), "estado": "Aprobado", "pedido_id": pago.pedido_id, "monto_total": pedido_db["total"], "correlation_id": correlation_id}