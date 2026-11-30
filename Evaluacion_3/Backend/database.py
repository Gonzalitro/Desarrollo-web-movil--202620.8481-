from motor.motor_asyncio import AsyncIOMotorClient
from secrets_manager import obtener_secreto

MONGO_URI = obtener_secreto("MONGO_URI", "mongodb://localhost:27017")
client = AsyncIOMotorClient(MONGO_URI)
db = client["mr_sandwich_db"]