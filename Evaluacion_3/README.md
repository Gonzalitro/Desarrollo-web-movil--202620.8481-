# Evaluación 3 — Integración Full-Stack, Microservicios Distribuidos, Seguridad JWT e Idempotencia (Mr. Sandwich)

Proyecto de integración de extremo a extremo para la plataforma **Mr. Sandwich** (Equipo **S4-XP30**), conectando un frontend web responsivo (**HTML5, CSS3, Bootstrap 5 y JavaScript Vanilla**) con una arquitectura distribuida de **cinco servicios independientes** desarrollados en **FastAPI**, **MongoDB (Motor)**, **HTTPX** y **Strawberry GraphQL**.

## 1. Arquitectura y Estructura del Proyecto

Cada dominio de negocio se ejecuta en su propio proceso y puerto, persistiendo información en su propia base de datos lógica dentro de MongoDB y comunicándose internamente mediante HTTP protegido con `X-Internal-Key`:

| Servicio | Archivo Principal | Puerto | Base de Datos MongoDB | Función |
| :--- | :--- | :---: | :--- | :--- |
| **API Gateway & GraphQL** | `Backend/Main.py` | `8000` | — *(Orquestador)* | Punto único de entrada, CORS, validación JWT, `X-Correlation-ID` y agregación GraphQL. |
| **Clients Service** | `Backend/clients/main_clients.py` | `8001` | `mr_sandwich_clients` | Registro, hash adaptativo `bcrypt`, autenticación (`/login`) y perfil (`/me`). |
| **Inventory Service** | `Backend/inventory/main_inventory.py` | `8002` | `mr_sandwich_inventory` | Catálogo oficial (17 productos), precios oficiales y reserva/descuento de stock. |
| **Orders Service** | `Backend/orders/main_orders.py` | `8003` | `mr_sandwich_orders` | Creación idempotente de pedidos con precios verificados en Inventory y control de propiedad (`403`). |
| **Payments Service** | `Backend/payments/main_payments.py` | `8004` | `mr_sandwich_payments` | Validación de pedido y dueño en Orders, cobro por el monto oficial del servidor e idempotencia. |

```text
Evaluacion_3/
├── Backend/
│   ├── clients/
│   │   └── main_clients.py             # Microservicio Clients — Puerto 8001
│   ├── inventory/
│   │   ├── main_inventory.py           # Microservicio Inventory — Puerto 8002
│   │   └── rutas.py                    # Catálogo inicial de productos
│   ├── orders/
│   │   └── main_orders.py              # Microservicio Orders — Puerto 8003
│   ├── payments/
│   │   └── main_payments.py            # Microservicio Payments — Puerto 8004
│   ├── secrets_manager.py              # Carga segura de variables de entorno, JWT e Internal Key
│   ├── Main.py                         # API Gateway, CORS, middleware X-Correlation-ID y /graphql (Puerto 8000)
│   ├── iniciar_microservicios.ps1      # Script de arranque simultáneo de los 5 servicios (8000–8004)
│   ├── .env.example                    # Plantilla de variables de entorno y URLs internas (sin secretos reales)
│   └── .env                            # Secretos locales (excluido en .gitignore)
├── frontend/
│   ├── Carta.html                      # Interfaz dinámica conectada al API Gateway y GraphQL
│   ├── index.html                      # Página principal de presentación
│   ├── Estilo.css                      # Hoja de estilos responsiva
│   ├── app.js                          # Lógica de consumo REST/GraphQL, JWT e idempotencia
│   └── imagenes/                       # Recursos gráficos del catálogo
├── evidencias/                         # Capturas verificables E01 a E12 (RUN01 y RUN02)
├── Informe_Evaluacion_3.tex            # Código fuente del informe técnico final
└── README.md                           # Guía de despliegue y verificación reproducible