import os
from dotenv import load_dotenv

load_dotenv()

def obtener_secreto(nombre: str, valor_por_defecto: str | None = None) -> str:
    valor = os.getenv(nombre, valor_por_defecto)
    if not valor:
        raise RuntimeError(f"Secreto requerido no configurado: {nombre}")
    return valor
