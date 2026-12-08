from fastapi import FastAPI, HTTPException, Header, Depends
from pydantic import BaseModel
from datetime import datetime, timezone
from motor.motor_asyncio import AsyncIOMotorClient
import httpx, sys, os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from secrets_manager import obtener_secreto

app = FastAPI(title="Mr. Sandwich - Payments Microservice", version="2.0.0")

MONGO_URI = obtener_secreto("MONGO_URI", "mongodb://localhost:27017")
INTERNAL_API_KEY = obtener_secreto("INTERNAL_API_KEY")
ORDERS_URL = obtener_secreto("ORDERS_URL", "http://127.0.0.1:8003")

client_mongo = AsyncIOMotorClient(MONGO_URI)
db = client_mongo["mr_sandwich_payments"]

def verificar_gateway_interno(x_internal_key: str | None = Header(default=None, alias="X-Internal-Key")):
    if x_internal_key != INTERNAL_API_KEY:
        raise HTTPException(status_code=403, detail="Acceso directo denegado al microservicio Payments. Use el API Gateway (8000).")

class PagoCreate(BaseModel):
    pedido_id: str
    monto_total: int = 0

@app.post("/api/payments/procesar", dependencies=[Depends(verificar_gateway_interno)])
async def procesar_pago(
    pago: PagoCreate,
    x_user_email: str = Header(alias="X-User-Email"),
    x_correlation_id: str = Header(default="N/A", alias="X-Correlation-ID")
):
    headers_internos = {"X-Internal-Key": INTERNAL_API_KEY, "X-Correlation-ID": x_correlation_id}

    async with httpx.AsyncClient(timeout=5.0) as client_http:
        resp_pedido = await client_http.get(f"{ORDERS_URL}/api/orders/interno/{pago.pedido_id}", headers=headers_internos)
        if resp_pedido.status_code != 200:
            detalle = resp_pedido.json().get("detail", "Pedido no encontrado")
            raise HTTPException(status_code=resp_pedido.status_code, detail=detalle)
        pedido_remoto = resp_pedido.json()

        if pedido_remoto["email_cliente"] != x_user_email:
            raise HTTPException(status_code=403, detail="No puedes pagar un pedido que no te pertenece")

        if pedido_remoto["estado"] == "pagado":
            pago_previo = await db.payments.find_one({"pedido_id": pago.pedido_id})
            return {"mensaje": "El pedido ya se encontraba pagado", "pago_id": str(pago_previo["_id"]) if pago_previo else "N/A", "estado": "Aprobado", "pedido_id": pago.pedido_id}

        monto_oficial = int(pedido_remoto["total"])
        nuevo_pago = {
            "pedido_id": pago.pedido_id,
            "email_cliente": x_user_email,
            "monto_total": monto_oficial,
            "estado": "Aprobado",
            "correlation_id": x_correlation_id,
            "fecha_pago": datetime.now(timezone.utc).isoformat()
        }
        res_pago = await db.payments.insert_one(nuevo_pago)
        await client_http.patch(f"{ORDERS_URL}/api/orders/interno/{pago.pedido_id}/pagado", headers=headers_internos)

    return {"mensaje": "Pago procesado exitosamente", "pago_id": str(res_pago.inserted_id), "estado": "Aprobado", "pedido_id": pago.pedido_id, "monto_total": monto_oficial, "correlation_id": x_correlation_id}

@app.post("/api/payments/interno/reset", dependencies=[Depends(verificar_gateway_interno)])
async def reset_payments():
    await db.payments.delete_many({})
    return {"ok": True}