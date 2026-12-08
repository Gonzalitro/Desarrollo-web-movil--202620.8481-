from fastapi import FastAPI, Request, Response, HTTPException, Depends
from fastapi.security import OAuth2PasswordBearer
from fastapi.middleware.cors import CORSMiddleware
import strawberry
from strawberry.fastapi import GraphQLRouter
from strawberry.extensions import SchemaExtension
from graphql import GraphQLError
from typing import List, Optional
from urllib.parse import quote
import uuid, jwt, httpx

from secrets_manager import obtener_secreto

app = FastAPI(title="Mr. Sandwich API Gateway & GraphQL", version="3.1.0")

SECRET_KEY = obtener_secreto("JWT_SECRET_KEY")
INTERNAL_API_KEY = obtener_secreto("INTERNAL_API_KEY")
CLIENTS_URL = obtener_secreto("CLIENTS_URL", "http://127.0.0.1:8001")
INVENTORY_URL = obtener_secreto("INVENTORY_URL", "http://127.0.0.1:8002")
ORDERS_URL = obtener_secreto("ORDERS_URL", "http://127.0.0.1:8003")
PAYMENTS_URL = obtener_secreto("PAYMENTS_URL", "http://127.0.0.1:8004")
ALGORITHM = "HS256"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/clients/login")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Correlation-ID"]
)

@app.middleware("http")
async def agregar_correlation_id(request: Request, call_next):
    corr_id = request.headers.get("X-Correlation-ID") or f"REQ-{uuid.uuid4().hex[:8].upper()}"
    request.state.correlation_id = corr_id
    response = await call_next(request)
    response.headers["X-Correlation-ID"] = corr_id
    return response

async def verificar_usuario_gateway(token: str = Depends(oauth2_scheme)) -> dict:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email = payload.get("sub")
        if not email:
            raise HTTPException(status_code=401, detail="Token inválido: sin sujeto")
        return {"email": email, "rol": payload.get("rol", "cliente")}
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Sesión expirada. Inicia sesión nuevamente.")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Token inválido o malformado")

async def proxy_microservicio(request: Request, url_destino: str, usuario: dict | None = None) -> Response:
    body = await request.body()
    headers = {
        "X-Internal-Key": INTERNAL_API_KEY,
        "X-Correlation-ID": getattr(request.state, "correlation_id", "N/A"),
        "Content-Type": request.headers.get("content-type", "application/json"),
    }
    if "x-idempotency-key" in request.headers:
        headers["X-Idempotency-Key"] = request.headers["x-idempotency-key"]
    if usuario:
        headers["X-User-Email"] = usuario["email"]
        headers["X-User-Role"] = usuario.get("rol", "cliente")

    try:
        async with httpx.AsyncClient(timeout=8.0) as client_http:
            resp = await client_http.request(
                method=request.method,
                url=url_destino,
                params=request.query_params,
                content=body,
                headers=headers,
            )
        return Response(content=resp.content, status_code=resp.status_code, media_type=resp.headers.get("content-type", "application/json"))
    except httpx.RequestError:
        raise HTTPException(status_code=503, detail=f"Subsistema no disponible en {url_destino}")

# --- Rutas Enrutadas hacia Clients (8001) ---
@app.post("/api/clients/register", tags=["Gateway -> Clients"])
async def gw_register(request: Request):
    return await proxy_microservicio(request, f"{CLIENTS_URL}/api/clients/register")

@app.post("/api/clients/login", tags=["Gateway -> Clients"])
async def gw_login(request: Request):
    return await proxy_microservicio(request, f"{CLIENTS_URL}/api/clients/login")

@app.get("/api/clients/me", tags=["Gateway -> Clients"])
async def gw_me(request: Request, usuario: dict = Depends(verificar_usuario_gateway)):
    return await proxy_microservicio(request, f"{CLIENTS_URL}/api/clients/me", usuario)

# --- Rutas Enrutadas hacia Inventory (8002) ---
@app.get("/api/inventory/productos", tags=["Gateway -> Inventory"])
async def gw_productos(request: Request):
    return await proxy_microservicio(request, f"{INVENTORY_URL}/api/inventory/productos")

@app.get("/api/inventory/productos/{nombre}", tags=["Gateway -> Inventory"])
async def gw_producto_detalle(nombre: str, request: Request):
    return await proxy_microservicio(request, f"{INVENTORY_URL}/api/inventory/productos/{quote(nombre)}")

# --- Rutas Enrutadas hacia Orders (8003) ---
@app.post("/api/orders/crear", tags=["Gateway -> Orders"])
async def gw_crear_pedido(request: Request, usuario: dict = Depends(verificar_usuario_gateway)):
    return await proxy_microservicio(request, f"{ORDERS_URL}/api/orders/crear", usuario)

@app.get("/api/orders/mis-pedidos", tags=["Gateway -> Orders"])
async def gw_mis_pedidos(request: Request, usuario: dict = Depends(verificar_usuario_gateway)):
    return await proxy_microservicio(request, f"{ORDERS_URL}/api/orders/mis-pedidos", usuario)

@app.get("/api/orders/{pedido_id}", tags=["Gateway -> Orders"])
async def gw_pedido_id(pedido_id: str, request: Request, usuario: dict = Depends(verificar_usuario_gateway)):
    return await proxy_microservicio(request, f"{ORDERS_URL}/api/orders/{pedido_id}", usuario)

# --- Rutas Enrutadas hacia Payments (8004) ---
@app.post("/api/payments/procesar", tags=["Gateway -> Payments"])
async def gw_procesar_pago(request: Request, usuario: dict = Depends(verificar_usuario_gateway)):
    return await proxy_microservicio(request, f"{PAYMENTS_URL}/api/payments/procesar", usuario)

# --- Orquestación de Reset Distribuido ---
@app.post("/api/system/reset-pruebas", tags=["System"])
async def restaurar_entorno_pruebas(request: Request):
    headers = {"X-Internal-Key": INTERNAL_API_KEY, "X-Correlation-ID": getattr(request.state, "correlation_id", "N/A")}
    async with httpx.AsyncClient(timeout=8.0) as client_http:
        await client_http.post(f"{CLIENTS_URL}/api/clients/interno/reset", headers=headers)
        r_inv = await client_http.post(f"{INVENTORY_URL}/api/inventory/interno/reset", headers=headers)
        r_ord = await client_http.post(f"{ORDERS_URL}/api/orders/interno/reset", headers=headers)
        await client_http.post(f"{PAYMENTS_URL}/api/payments/interno/reset", headers=headers)

    return {
        "mensaje": "Entorno distribuido restaurado en los 4 microservicios",
        "productos_cargados": r_inv.json().get("productos_cargados", 17),
        "cuentas_prueba": ["cliente1@mrsandwich.cl (clave: 123456)", "cliente2@mrsandwich.cl (clave: 123456)"],
        "pedido_ajeno_id": r_ord.json().get("pedido_ajeno_id")
    }

# --- GraphQL Gateway Agregado entre Servicios Independientes ---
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
        headers = {"X-Internal-Key": INTERNAL_API_KEY}

        async with httpx.AsyncClient(timeout=5.0) as client_http:
            r_cli = await client_http.get(f"{CLIENTS_URL}/api/clients/interno/{usuario['email']}", headers=headers)
            cli_data = r_cli.json() if r_cli.status_code == 200 else {"nombre_usuario": "Cliente", "email": usuario["email"]}
            cliente_obj = ClienteGQL(nombre_usuario=cli_data["nombre_usuario"], email=cli_data["email"])

            r_ord = await client_http.get(f"{ORDERS_URL}/api/orders/interno/cliente/{usuario['email']}", headers=headers)
            pedidos_remotos = r_ord.json() if r_ord.status_code == 200 else []

            resultados = []
            for p in pedidos_remotos:
                items_gql = []
                for it in p.get("items", []):
                    if simular_fallo_inventario:
                        items_gql.append(ItemPedidoGQL(nombre=it["nombre"], cantidad=it["cantidad"], precio=it["precio"], stock_actual_inventario=None, estado_inventario="ERROR_DEPENDENCIA: Subsistema inventory no disponible"))
                    else:
                        try:
                            r_inv = await client_http.get(f"{INVENTORY_URL}/api/inventory/productos/{quote(it['nombre'])}", headers=headers)
                            if r_inv.status_code == 200:
                                prod_inv = r_inv.json()
                                items_gql.append(ItemPedidoGQL(nombre=it["nombre"], cantidad=it["cantidad"], precio=it["precio"], stock_actual_inventario=prod_inv["stock"], estado_inventario="OK"))
                            else:
                                items_gql.append(ItemPedidoGQL(nombre=it["nombre"], cantidad=it["cantidad"], precio=it["precio"], stock_actual_inventario=0, estado_inventario="NO_ENCONTRADO"))
                        except httpx.RequestError:
                            items_gql.append(ItemPedidoGQL(nombre=it["nombre"], cantidad=it["cantidad"], precio=it["precio"], stock_actual_inventario=None, estado_inventario="ERROR_DEPENDENCIA: Microservicio Inventory (8002) caído"))

                resultados.append(PedidoAgregadoGQL(id=p["id"], total=p["total"], estado=p["estado"], correlation_id=p.get("correlation_id", "N/A"), cliente_info=cliente_obj, items_enriquecidos=items_gql))
        return resultados

async def get_graphql_context(request: Request):
    return {"request": request}

schema = strawberry.Schema(query=Query, extensions=[LimiteComplejidadExtension])
graphql_app = GraphQLRouter(schema, context_getter=get_graphql_context)
app.include_router(graphql_app, prefix="/graphql")