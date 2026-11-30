# Evaluación 3 — Integración Full-Stack, Seguridad JWT, Idempotencia y GraphQL (Mr. Sandwich)

Proyecto de integración de extremo a extremo para la plataforma **Mr. Sandwich**, conectando un frontend web responsivo (HTML5, CSS3, Bootstrap 5 y JavaScript Vanilla) con un backend modular desarrollado en **FastAPI**, **MongoDB (Motor)** y **Strawberry GraphQL**.

## 1. Arquitectura y Estructura del Proyecto

```text
Evaluacion_3/
├── Backend/
│   ├── clients/rutas.py        # Registro, autenticación JWT (/login) y perfil (/me)
│   ├── inventory/rutas.py      # Catálogo de productos y control de stock en MongoDB
│   ├── orders/rutas.py         # Creación idempotente de pedidos y control de pertenencia (403)
│   ├── payments/rutas.py       # Procesamiento de pagos simulados con idempotencia
│   ├── database.py             # Conexión asíncrona Motor a MongoDB y seed controlado
│   ├── secrets_manager.py      # Carga segura de variables de entorno y secretos JWT
│   ├── Main.py                 # API Gateway, CORS, middleware X-Correlation-ID y /graphql
│   ├── .env.example            # Plantilla de variables de entorno (sin secretos reales)
│   └── .env                    # Secretos locales (excluido en .gitignore)
├── frontend/
│   ├── Carta.html              # Interfaz dinámica conectada al API Gateway y GraphQL
│   ├── index.html              # Página principal de presentación
│   ├── Estilo.css              # Hoja de estilos responsiva
│   ├── app.js                  # Lógica de consumo REST/GraphQL, JWT e idempotencia
│   └── imagenes/               # Recursos gráficos del catálogo
├── evidencias/                 # Capturas verificables E01 a E12 (RUN01 y RUN02)
├── Informe_Evaluacion_3.tex    # Código fuente del informe técnico final
└── README.md                   # Guía de despliegue y verificación reproducible
```

## 2. Requisitos Previos e Instalación

1. **Python 3.11+** y **MongoDB** activo en `mongodb://localhost:27017` (o MongoDB Atlas).
2. Configurar las variables de entorno copiando la plantilla:
   ```powershell
   cd Evaluacion_3\Backend
   copy .env.example .env
   ```
3. Instalar dependencias del backend:
   ```powershell
   pip install fastapi uvicorn motor pydantic[email] pyjwt passlib[bcrypt] strawberry-graphql python-dotenv
   ```

## 3. Ejecución Reproducible

1. **Iniciar el servidor Backend (FastAPI + GraphQL):**
   ```powershell
   cd Evaluacion_3\Backend
   py -m uvicorn Main:app --reload
   ```
   * Documentación interactiva Swagger UI: `http://127.0.0.1:8000/docs`
   * Endpoint GraphQL: `http://127.0.0.1:8000/graphql`

2. **Restaurar entorno inicial de pruebas (`E01`):**
   * En Swagger (`/docs`), ejecutar `POST /api/system/reset-pruebas` para cargar los **17 productos**, las cuentas de prueba (`cliente1@mrsandwich.cl` y `cliente2@mrsandwich.cl`, clave `123456`) y un pedido ajeno de referencia.

3. **Ejecutar el Frontend:**
   * Abrir `Evaluacion_3/frontend/Carta.html` mediante **Live Server** (o directamente en el navegador).

## 4. Trazabilidad de Evidencias (`E01` – `E12`)

| ID | Flujo / Caso | Descripción Verificada | Archivo de Evidencia |
| :--- | :--- | :--- | :--- |
| **E01** | Setup | Restauración controlada de 17 productos y cuentas en MongoDB | `evidencias/E01_reset_entorno.png` |
| **E02** | F01 | Carga dinámica del catálogo desde MongoDB con `X-Correlation-ID` | `evidencias/E02_F01_catalogo_ok.png` |
| **E03a** | F01 | Manejo controlado de caída de red / backend apagado | `evidencias/E03a_F01_fallo_red.png` |
| **E03b** | F01 | Recuperación automática mediante botón *Reintentar conexión* | `evidencias/E03b_F01_recuperacion.png` |
| **E04** | F02 | Autenticación JWT y creación de pedido + pago (`201`/`200`) | `evidencias/E04_F02_compra_ok.png` |
| **E05** | F02 | Reintento con misma `Idempotency-Key` sin duplicar pedido | `evidencias/E05_F02_idempotencia.png` |
| **E06** | F03 | Bloqueo `HTTP 403` al consultar pedido de otro cliente | `evidencias/E06_F03_rechazo_ajeno_403.png` |
| **E07** | F04 | Consulta agregada GraphQL (`orders` + stock en `inventory`) | `evidencias/E07_F04_graphql_ok.png` |
| **E08** | F04 | Degradación parcial controlada ante fallo de `inventory` | `evidencias/E08_F04_graphql_parcial.png` |
| **E09** | F04 | Rechazo de consulta GraphQL excesiva / no permitida | `evidencias/E09_F04_graphql_limite.png` |
| **E10** | RUN02 | Catálogo responsivo en vista móvil (`375x812`) | `evidencias/E10_RUN02_movil_catalogo.png` |
| **E11** | RUN02 | Flujo completo de compra en vista móvil (`375x812`) | `evidencias/E11_RUN02_movil_compra.png` |
| **E12** | F03 | Rechazo ante token JWT adulterado/inválido en `Local Storage` | `evidencias/E12_F03_sesion_invalida_401.png` |