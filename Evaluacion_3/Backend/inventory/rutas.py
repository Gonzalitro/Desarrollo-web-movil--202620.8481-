from fastapi import APIRouter, HTTPException
from database import db

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])

CATALOGO_INICIAL = [
    {"codigo": "SW-01", "categoria": "sandwiches", "nombre": "Sandwich Umami", "descripcion": "Sandwich tocino, queso, teriyaki, cebolla caramelizada, mayo de sesamo.", "precio": 6500, "stock": 25, "imagen": "imagenes/BURGER-1.png"},
    {"codigo": "SW-02", "categoria": "sandwiches", "nombre": "Sandwich Tropical", "descripcion": "Sandwich de Piña a la parilla, cebolla morada encurtida, queso cheddar, salsa de mango picante.", "precio": 6500, "stock": 20, "imagen": "imagenes/BURGER-2.png"},
    {"codigo": "SW-03", "categoria": "sandwiches", "nombre": "Sandwich Mexicana", "descripcion": "Sandwich de Guacamole con jalapeños, queso cheddar, tortilla crujiente y salsa picante.", "precio": 6500, "stock": 20, "imagen": "imagenes/BURGER-3.png"},
    {"codigo": "SW-04", "categoria": "sandwiches", "nombre": "Sandwich Caribeña", "descripcion": "Sandwich de piña a la parrilla, tocino, queso suizo, salsa de coco y cilantro fresco.", "precio": 6500, "stock": 15, "imagen": "imagenes/BURGER-4.png"},
    {"codigo": "SW-05", "categoria": "sandwiches", "nombre": "Sandwich mediterranea", "descripcion": "Sandwich de queso feta, pimientos asados, recula, salsa de aceitunas y oregano.", "precio": 6500, "stock": 15, "imagen": "imagenes/BURGER-5.png"},
    {"codigo": "WR-01", "categoria": "wraps", "nombre": "Wrap Carne asada", "descripcion": "Fajita rellena de salsa ranch con carne de res asada, tomate y cebolleta.", "precio": 7500, "stock": 20, "imagen": "imagenes/SHAW-1.png"},
    {"codigo": "WR-02", "categoria": "wraps", "nombre": "Wrap Pollo a la parrilla", "descripcion": "Fajita rellena de pollo a la parrilla, salsa ranch, tomate y cebolleta.", "precio": 7500, "stock": 20, "imagen": "imagenes/SHAW-2.png"},
    {"codigo": "WR-03", "categoria": "wraps", "nombre": "Wrap Vegetariano", "descripcion": "Fajita rellena de Not meat con salsa rach, queso ranco, tomate y cebolleta.", "precio": 7900, "stock": 18, "imagen": "imagenes/SHAW-3.png"},
    {"codigo": "WR-04", "categoria": "wraps", "nombre": "Wrap Vegetales asados", "descripcion": "Fajita rellena con palta, tomate seco rehidratado, pimiento rojo asado y salsa rach.", "precio": 7900, "stock": 18, "imagen": "imagenes/SHAW-4.png"},
    {"codigo": "WR-05", "categoria": "wraps", "nombre": "Wrap Mix", "descripcion": "Fajita rellena con palta, carne de res asada, pollo al curry y salsa ranch.", "precio": 10500, "stock": 12, "imagen": "imagenes/SHAW-5.png"},
    {"codigo": "EX-01", "categoria": "extras", "nombre": "Papas fritas", "descripcion": "Papas fritas con salsa picante.", "precio": 8500, "stock": 40, "imagen": "imagenes/EXTRA-1.png"},
    {"codigo": "EX-02", "categoria": "extras", "nombre": "Nuggets", "descripcion": "Nuggets de pollo crujientes.", "precio": 5500, "stock": 35, "imagen": "imagenes/EXTRA-2.png"},
    {"codigo": "EX-03", "categoria": "extras", "nombre": "Aros de cebolla", "descripcion": "10 aros de cebolla empanizados.", "precio": 4990, "stock": 30, "imagen": "imagenes/EXTRA-3.png"},
    {"codigo": "BE-01", "categoria": "bebestibles", "nombre": "Cocacola en lata", "descripcion": "Bebida Cocacola en lata 350ml.", "precio": 2500, "stock": 60, "imagen": "imagenes/BEBIDA-1.png"},
    {"codigo": "BE-02", "categoria": "bebestibles", "nombre": "Sprite en lata", "descripcion": "Sprite en lata 350ml.", "precio": 2500, "stock": 50, "imagen": "imagenes/BEBIDA-2.png"},
    {"codigo": "BE-03", "categoria": "bebestibles", "nombre": "Fanta en lata", "descripcion": "Fanta naranja en lata 350ml.", "precio": 2500, "stock": 50, "imagen": "imagenes/BEBIDA-3.png"},
    {"codigo": "BE-04", "categoria": "bebestibles", "nombre": "Cerveza blanca", "descripcion": "Cerveza de la casa artesanal.", "precio": 3500, "stock": 25, "imagen": "imagenes/BEBIDA-4.png"},
]

async def asegurar_catalogo():
    if await db.inventory.count_documents({}) == 0:
        await db.inventory.insert_many([dict(p) for p in CATALOGO_INICIAL])

@router.get("/productos")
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

@router.get("/productos/{nombre}")
async def obtener_producto(nombre: str):
    await asegurar_catalogo()
    prod = await db.inventory.find_one({"nombre": nombre}, {"_id": 0})
    if not prod:
        raise HTTPException(status_code=404, detail="Producto no encontrado en inventario")
    return prod