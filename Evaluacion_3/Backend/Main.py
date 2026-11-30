from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import strawberry
from strawberry.fastapi import GraphQLRouter
from strawberry.extensions import SchemaExtension
from graphql import GraphQLError
from typing import List, Optional
import uuid, jwt

from database import db
from clients.rutas import router as clients_router, SECRET_KEY, ALGORITHM, hashear_password
from inventory.rutas import router as inventory_router, asegurar_catalogo, CATALOGO_INICIAL
from orders.rutas import router as orders_router
from payments.rutas import router as payments_router

app = FastAPI(title="Mr. Sandwich API Gateway", version="3.0.0")

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"], expose_headers=["X-Correlation-ID"])

@app.middleware("http")
async def agregar_correlation_id(request: Request, call_next):
    corr_id = request.headers.get("X-Correlation-ID") or f"REQ-{uuid.uuid4().hex[:8].upper()}"
    request.state.correlation_id = corr_id
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = corr_id
    return response

app.include_router(clients_router)
app.include_router(inventory_router)
app.include_router(orders_router)
app.include_router(payments_router)

@app.post("/api/system/reset-pruebas", tags=["System"])
async def restaurar_entorno_pruebas():
    await db.inventory.delete_many({})
    await db.orders.delete_many({})
    await db.payments.delete_many({})
    await db.clients.delete_many({})
    await db.inventory.insert_many([dict(p) for p in CATALOGO_INICIAL])
    usuarios_base = [
        {"nombre_usuario": "Cliente Uno", "email": "cliente1@mrsandwich.cl", "password_hash": hashear_password("123456"), "rol": "cliente"},
        {"nombre_usuario": "Cliente Dos", "email": "cliente2@mrsandwich.cl", "password_hash": hashear_password("123456"), "rol": "cliente"},
    ]
    await db.clients.insert_many(usuarios_base)
    pedido_ajeno = await db.orders.insert_one({"email_cliente": "cliente2@mrsandwich.cl", "items": [{"nombre": "Sandwich Umami", "precio": 6500, "cantidad": 1}], "total": 6500, "estado": "pagado", "idempotency_key": "SEED-AJENO-001", "correlation_id": "REQ-SEED001"})
    return {"mensaje": "Entorno restaurado a estado inicial controlado", "productos_cargados": len(CATALOGO_INICIAL), "cuentas_prueba": ["cliente1@mrsandwich.cl (clave: 123456)", "cliente2@mrsandwich.cl (clave: 123456)"], "pedido_ajeno_id": str(pedido_ajeno.inserted_id)}

@app.on_event("startup")
async def startup_event():
    await asegurar_catalogo()
    if await db.clients.count_documents({"email": "cliente1@mrsandwich.cl"}) == 0:
        await restaurar_entorno_pruebas()

class LimiteComplejidadExtension(SchemaExtension):
    def on_execute(self):
        query_str = self.execution_context.query or ""
        profundidad = 0
        max_profundidad = 0
        for ch in query_str:
            if ch == "{":
                profundidad += 1
                max_profundidad = max(max_profundidad, profundidad)
            elif ch == "}":
                profundidad -= 1
        if max_profundidad > 4 or len(query_str) > 900:
            raise GraphQLError(f"QueryComplexityExceeded: La consulta excede el límite permitido (profundidad={max_profundidad}, máx=4).")
        yield

def extraer_usuario_graphql(info: strawberry.Info) -> dict:
    request: Request = info.context["request"]
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise GraphQLError("401 Unauthorized: Se requiere token Bearer válido para consultar GraphQL.")
    token = auth_header.split(" ", 1)[1]
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return {"email": payload["sub"], "rol": payload.get("rol", "cliente")}
    except jwt.PyJWTError:
        raise GraphQLError("401 Unauthorized: Token inválido o expirado.")

@strawberry.type
class ClienteGQL:
    nombre_usuario: str
    email: str

@strawberry.type
class ItemPedidoGQL:
    nombre: str
    cantidad: int
    precio: int
    stock_actual_inventario: Optional[int]
    estado_inventario: str

@strawberry.type
class PedidoAgregadoGQL:
    id: str
    total: int
    estado: str
    correlation_id: Optional[str]
    cliente_info: ClienteGQL
    items_enriquecidos: List[ItemPedidoGQL]

@strawberry.type
class Query:
    @strawberry.field
    async def mis_pedidos_agregados(self, info: strawberry.Info, simular_fallo_inventario: bool = False) -> List[PedidoAgregadoGQL]:
        usuario = extraer_usuario_graphql(info)
        cliente_db = await db.clients.find_one({"email": usuario["email"]})
        cliente_obj = ClienteGQL(nombre_usuario=cliente_db["nombre_usuario"] if cliente_db else "Cliente", email=usuario["email"])
        cursor = db.orders.find({"email_cliente": usuario["email"]}).sort("_id", -1)
        pedidos_db = await cursor.to_list(length=20)
        resultados = []
        for p in pedidos_db:
            items_gql = []
            for it in p.get("items", []):
                if simular_fallo_inventario:
                    items_gql.append(ItemPedidoGQL(nombre=it["nombre"], cantidad=it["cantidad"], precio=it["precio"], stock_actual_inventario=None, estado_inventario="ERROR_DEPENDENCIA: Subsistema inventory no disponible"))
                else:
                    prod_inv = await db.inventory.find_one({"nombre": it["nombre"]})
                    items_gql.append(ItemPedidoGQL(nombre=it["nombre"], cantidad=it["cantidad"], precio=it["precio"], stock_actual_inventario=prod_inv["stock"] if prod_inv else 0, estado_inventario="OK"))
            resultados.append(PedidoAgregadoGQL(id=str(p["_id"]), total=p["total"], estado=p["estado"], correlation_id=p.get("correlation_id", "N/A"), cliente_info=cliente_obj, items_enriquecidos=items_gql))
        return resultados

async def get_graphql_context(request: Request):
    return {"request": request}

schema = strawberry.Schema(query=Query, extensions=[LimiteComplejidadExtension])
graphql_app = GraphQLRouter(schema, context_getter=get_graphql_context)
app.include_router(graphql_app, prefix="/graphql")