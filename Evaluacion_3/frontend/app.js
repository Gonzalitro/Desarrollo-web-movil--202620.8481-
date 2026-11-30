const API_BASE = "http://127.0.0.1:8000";
let carrito = JSON.parse(localStorage.getItem("mr_sandwich_carrito") || "[]");
let sesion = JSON.parse(localStorage.getItem("mr_sandwich_sesion") || "null");
let claveIdempotenciaActual = localStorage.getItem("mr_sandwich_idemp_key") || generarClaveIdempotencia();

function generarClaveIdempotencia() {
    const key = "IDEMP-" + Date.now() + "-" + Math.random().toString(36).substring(2, 7).toUpperCase();
    localStorage.setItem("mr_sandwich_idemp_key", key);
    claveIdempotenciaActual = key;
    return key;
}
function guardarCarrito() { localStorage.setItem("mr_sandwich_carrito", JSON.stringify(carrito)); }

document.addEventListener("DOMContentLoaded", function () {
    actualizarNavbarSesion();
    actualizarCarrito();
    configurarFormulariosAuth();
    if (document.getElementById("grid-sandwiches")) cargarCatalogoReal();
});

async function cargarCatalogoReal(filtroTexto = "") {
    const estadoBox = document.getElementById("estado-catalogo");
    const contenedores = {
        sandwiches: document.getElementById("grid-sandwiches"),
        wraps: document.getElementById("grid-wraps"),
        extras: document.getElementById("grid-extras"),
        bebestibles: document.getElementById("grid-bebestibles"),
    };
    if (estadoBox) {
        estadoBox.innerHTML = `<div class="alert alert-dark border-secondary d-flex align-items-center gap-3"><div class="spinner-border spinner-border-sm text-danger"></div><span>Consultando catálogo desde API Gateway (/api/inventory/productos)...</span></div>`;
    }
    try {
        const url = filtroTexto ? `${API_BASE}/api/inventory/productos?q=${encodeURIComponent(filtroTexto)}` : `${API_BASE}/api/inventory/productos`;
        const respuesta = await fetch(url);
        const corrId = respuesta.headers.get("X-Correlation-ID") || "N/A";
        if (!respuesta.ok) throw new Error(`Error HTTP ${respuesta.status}`);
        const data = await respuesta.json();
        const productos = data.catalogo || [];
        Object.values(contenedores).forEach(el => { if (el) el.innerHTML = ""; });
        if (productos.length === 0) {
            if (estadoBox) estadoBox.innerHTML = `<div class="alert alert-warning bg-dark text-warning border-warning d-flex justify-content-between align-items-center"><span>Sin resultados para "${filtroTexto}". (Trace: ${corrId})</span><button class="btn btn-sm btn-outline-warning" onclick="document.getElementById('buscador-catalogo').value=''; cargarCatalogoReal();">Ver todos</button></div>`;
            return;
        }
        productos.forEach(prod => {
            const contenedor = contenedores[prod.categoria];
            if (!contenedor) return;
            const col = document.createElement("div");
            col.className = "col-12 col-md-6 col-lg-4";
            col.innerHTML = `<div class="producto-card"><div class="producto-info"><h5>${prod.nombre}: ${prod.precio.toLocaleString("es-CL")}</h5><p>${prod.descripcion}</p><small style="color:#888;font-size:11px;margin-top:auto;">Stock disponible: ${prod.stock} unid.</small></div><div class="producto-imagen"><img src="${prod.imagen}" alt="${prod.nombre}"><div class="producto-acciones"><button type="button" class="btn btn-primary producto-carrito-btn" onclick="agregarProductoAlCarrito('${prod.nombre.replace(/'/g, "\\'")}', ${prod.precio})">+</button></div></div></div>`;
            contenedor.appendChild(col);
        });
        if (estadoBox) estadoBox.innerHTML = `<div class="d-flex justify-content-between align-items-center px-3 py-2 mb-3 rounded" style="background:#181818;border:1px solid #2a2a2a;font-size:12px;color:#9e9e9e;"><span><i class="bi bi-check-circle-fill text-success me-1"></i> Catálogo sincronizado con MongoDB (${productos.length} productos)</span><span>ID Correlación: <code>${corrId}</code></span></div>`;
    } catch (error) {
        if (estadoBox) estadoBox.innerHTML = `<div class="alert alert-danger bg-dark text-danger border-danger d-flex flex-wrap justify-content-between align-items-center gap-2"><div><strong>Error de comunicación:</strong> No se pudo conectar al backend (${error.message}).</div><button type="button" class="btn btn-sm btn-danger rounded-pill px-3" onclick="cargarCatalogoReal()"><i class="bi bi-arrow-clockwise"></i> Reintentar conexión</button></div>`;
    }
}

function agregarProductoAlCarrito(nombreProducto, precioProducto) {
    const existente = carrito.find(item => item.nombre === nombreProducto);
    if (existente) existente.cantidad++;
    else carrito.push({ nombre: nombreProducto, precio: precioProducto, cantidad: 1 });
    generarClaveIdempotencia(); guardarCarrito(); actualizarCarrito();
}
function cambiarCantidadCarrito(index, delta) {
    carrito[index].cantidad += delta;
    if (carrito[index].cantidad <= 0) carrito.splice(index, 1);
    generarClaveIdempotencia(); guardarCarrito(); actualizarCarrito();
}
function actualizarCarrito() {
    const btnNav = document.getElementById("btn-carrito-nav");
    const lista = document.getElementById("carrito-lista");
    const totalEl = document.getElementById("carrito-total");
    let totalItems = 0, totalPagar = 0;
    carrito.forEach(item => { totalItems += item.cantidad; totalPagar += item.precio * item.cantidad; });
    if (btnNav) btnNav.innerHTML = `<i class="bi bi-cart3" style="font-size:1.2rem;"></i> Carrito (${totalItems})`;
    if (totalEl) totalEl.innerText = "$" + totalPagar.toLocaleString("es-CL");
    if (lista) {
        if (carrito.length === 0) { lista.innerHTML = `<div class="text-center p-3"><p style="color:#b0b0b0;">Tu carrito está vacío.</p></div>`; return; }
        lista.innerHTML = carrito.map((item, idx) => `<div class="d-flex justify-content-between align-items-center mb-3" style="background:#2a2a2a;padding:10px;border-radius:8px;"><div><strong style="color:#fff;">${item.nombre}</strong><br><small style="color:#b0b0b0;">$${item.precio.toLocaleString("es-CL")} c/u</small></div><div class="d-flex align-items-center gap-2"><button class="btn btn-sm btn-outline-light py-0 px-2" onclick="cambiarCantidadCarrito(${idx},-1)">-</button><span style="color:#fff;">${item.cantidad}</span><button class="btn btn-sm btn-outline-light py-0 px-2" onclick="cambiarCantidadCarrito(${idx},1)">+</button><strong style="color:#fff;min-width:75px;text-align:right;">$${(item.precio*item.cantidad).toLocaleString("es-CL")}</strong></div></div>`).join("");
    }
}
async function procesarCompraReal() {
    const feedback = document.getElementById("carrito-feedback");
    if (!feedback) return;
    if (!sesion || !sesion.access_token) { feedback.innerHTML = `<div class="alert alert-warning bg-dark text-warning border-warning mt-3">Debes <strong>iniciar sesión</strong> en "Mi Cuenta" antes de confirmar.</div>`; return; }
    if (carrito.length === 0) { feedback.innerHTML = `<div class="alert alert-warning bg-dark text-warning border-warning mt-3">Agrega productos al carrito.</div>`; return; }
    const total = carrito.reduce((acc, item) => acc + item.precio * item.cantidad, 0);
    feedback.innerHTML = `<div class="alert alert-dark border-secondary mt-3"><div class="spinner-border spinner-border-sm text-danger me-2"></div>Procesando orden con clave <code>${claveIdempotenciaActual}</code>...</div>`;
    try {
        const resOrden = await fetch(`${API_BASE}/api/orders/crear`, {
            method: "POST",
            headers: { "Content-Type": "application/json", "Authorization": `Bearer ${sesion.access_token}`, "X-Idempotency-Key": claveIdempotenciaActual },
            body: JSON.stringify({ items: carrito, total }),
        });
        const corrOrden = resOrden.headers.get("X-Correlation-ID") || "N/A";
        const dataOrden = await resOrden.json();
        if (!resOrden.ok) throw new Error(dataOrden.detail || `Error ${resOrden.status}`);

        const resPago = await fetch(`${API_BASE}/api/payments/procesar`, {
            method: "POST",
            headers: { "Content-Type": "application/json", "Authorization": `Bearer ${sesion.access_token}` },
            body: JSON.stringify({ pedido_id: dataOrden.pedido_id, monto_total: dataOrden.total }),
        });
        const dataPago = await resPago.json();
        if (!resPago.ok) throw new Error(dataPago.detail || "Error en pago");

        const badge = dataOrden.idempotente ? `<span class="badge bg-info text-dark">REINTENTO IDEMPOTENTE (NO DUPLICADO)</span>` : `<span class="badge bg-success">NUEVO PEDIDO REGISTRADO</span>`;
        feedback.innerHTML = `<div class="alert alert-success bg-dark text-light border-success mt-3" style="font-size:13px;"><div class="mb-2">${badge}</div><strong>Pedido ID:</strong> <code>${dataOrden.pedido_id}</code><br><strong>Pago ID:</strong> <code>${dataPago.pago_id}</code> (${dataPago.estado})<br><strong>Total:</strong> $${dataOrden.total.toLocaleString("es-CL")}<br><strong>Trace ID:</strong> <code>${corrOrden}</code> | <strong>Clave:</strong> <code>${claveIdempotenciaActual}</code><div class="mt-2 pt-2 border-top border-secondary d-flex gap-2"><button type="button" class="btn btn-sm btn-outline-info" onclick="procesarCompraReal()">Probar Reintento (Misma Clave)</button><button type="button" class="btn btn-sm btn-outline-light" onclick="limpiarDespuesDeCompra()">Limpiar Carrito</button></div></div>`;
        if (document.getElementById("grid-sandwiches")) cargarCatalogoReal();
    } catch (err) {
        feedback.innerHTML = `<div class="alert alert-danger bg-dark text-danger border-danger mt-3"><strong>Operación rechazada:</strong> ${err.message}</div>`;
    }
}
function limpiarDespuesDeCompra() { carrito = []; guardarCarrito(); generarClaveIdempotencia(); actualizarCarrito(); const f = document.getElementById("carrito-feedback"); if (f) f.innerHTML = ""; }

function configurarFormulariosAuth() {
    const fLogin = document.getElementById("form-login"), fReg = document.getElementById("form-registro");
    if (fLogin) fLogin.addEventListener("submit", async e => {
        e.preventDefault();
        const msg = document.getElementById("auth-feedback");
        try {
            const res = await fetch(`${API_BASE}/api/clients/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: document.getElementById("login-email").value, password: document.getElementById("login-password").value }) });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || "Credenciales inválidas");
            sesion = data; localStorage.setItem("mr_sandwich_sesion", JSON.stringify(sesion)); actualizarNavbarSesion();
            if (msg) msg.innerHTML = `<div class="alert alert-success bg-dark text-success border-success py-2">Bienvenido, ${data.usuario}</div>`;
            setTimeout(() => { const m = bootstrap.Modal.getInstance(document.getElementById("loginModal")); if (m) m.hide(); if (msg) msg.innerHTML = ""; }, 600);
        } catch (err) { if (msg) msg.innerHTML = `<div class="alert alert-danger bg-dark text-danger border-danger py-2">${err.message}</div>`; }
    });
    if (fReg) fReg.addEventListener("submit", async e => {
        e.preventDefault();
        const msg = document.getElementById("auth-feedback");
        try {
            const res = await fetch(`${API_BASE}/api/clients/register`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ nombre_usuario: document.getElementById("reg-nombre").value, email: document.getElementById("reg-email").value, password: document.getElementById("reg-password").value }) });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || "Error al registrar");
            sesion = data; localStorage.setItem("mr_sandwich_sesion", JSON.stringify(sesion)); actualizarNavbarSesion();
            if (msg) msg.innerHTML = `<div class="alert alert-success bg-dark text-success border-success py-2">Cuenta creada: ${data.usuario}</div>`;
            setTimeout(() => { const m = bootstrap.Modal.getInstance(document.getElementById("loginModal")); if (m) m.hide(); if (msg) msg.innerHTML = ""; }, 600);
        } catch (err) { if (msg) msg.innerHTML = `<div class="alert alert-danger bg-dark text-danger border-danger py-2">${err.message}</div>`; }
    });
}
function actualizarNavbarSesion() {
    const btnCuenta = document.getElementById("btn-cuenta-nav"), btnPedidos = document.getElementById("btn-pedidos-nav");
    if (!btnCuenta) return;
    if (sesion && sesion.usuario) {
        btnCuenta.innerHTML = `<i class="bi bi-person-check-fill"></i> ${sesion.usuario} (Salir)`;
        btnCuenta.removeAttribute("data-bs-toggle"); btnCuenta.removeAttribute("data-bs-target");
        btnCuenta.onclick = e => { e.preventDefault(); sesion = null; localStorage.removeItem("mr_sandwich_sesion"); actualizarNavbarSesion(); };
        if (btnPedidos) btnPedidos.classList.remove("d-none");
    } else {
        btnCuenta.innerHTML = "Mi Cuenta"; btnCuenta.setAttribute("data-bs-toggle", "modal"); btnCuenta.setAttribute("data-bs-target", "#loginModal"); btnCuenta.onclick = null;
        if (btnPedidos) btnPedidos.classList.add("d-none");
    }
}

async function cargarPedidosGraphQL(simularFalloInv = false, excederLimite = false) {
    const contenedor = document.getElementById("gql-resultados");
    if (!contenedor) return;
    if (!sesion || !sesion.access_token) { contenedor.innerHTML = `<div class="alert alert-danger bg-dark text-danger border-danger">401 Unauthorized: Inicia sesión.</div>`; return; }
    contenedor.innerHTML = `<div class="text-secondary"><div class="spinner-border spinner-border-sm text-danger me-2"></div>Consultando GraphQL Gateway...</div>`;
    const queryNormal = `query { misPedidosAgregados(simularFalloInventario: ${simularFalloInv}) { id total estado correlationId clienteInfo { nombreUsuario email } itemsEnriquecidos { nombre cantidad precio stockActualInventario estadoInventario } } }`;
    const queryExcesiva = `query { misPedidosAgregados { id clienteInfo { nombreUsuario n3 { n4 { n5 { campo } } } } } }`;
    try {
        const res = await fetch(`${API_BASE}/graphql`, { method: "POST", headers: { "Content-Type": "application/json", "Authorization": `Bearer ${sesion.access_token}` }, body: JSON.stringify({ query: excederLimite ? queryExcesiva : queryNormal }) });
        const corrId = res.headers.get("X-Correlation-ID") || "N/A";
        const body = await res.json();
        if (body.errors && body.errors.length > 0) { contenedor.innerHTML = `<div class="alert alert-danger bg-dark text-danger border-danger" style="font-size:13px;"><strong>GraphQL rechazó la consulta (Trace: ${corrId}):</strong><br>${body.errors[0].message}</div>`; return; }
        const pedidos = body.data.misPedidosAgregados || [];
        if (pedidos.length === 0) { contenedor.innerHTML = `<div class="alert alert-secondary bg-dark text-light border-secondary">No tienes pedidos registrados aún.</div>`; return; }
        contenedor.innerHTML = pedidos.map(p => `<div class="p-3 mb-3 rounded" style="background:#242424;border:1px solid #3a3a3a;font-size:13px;"><div class="d-flex justify-content-between"><strong>Pedido #${p.id}</strong><span class="badge ${p.estado==='pagado'?'bg-success':'bg-warning text-dark'}">${p.estado.toUpperCase()}</span></div><div class="text-secondary mb-2">Titular: ${p.clienteInfo.nombreUsuario} (${p.clienteInfo.email}) | Trace: <code>${p.correlationId}</code></div><ul class="mb-2 ps-3">${p.itemsEnriquecidos.map(it => `<li>${it.cantidad}x ${it.nombre} ($${it.precio.toLocaleString("es-CL")}) — ${it.stockActualInventario !== null ? `<span class="text-info">Stock actual en inventario: ${it.stockActualInventario}</span>` : `<span class="text-danger">${it.estadoInventario}</span>`}</li>`).join("")}</ul><div class="text-end"><strong>Total: $${p.total.toLocaleString("es-CL")}</strong></div></div>`).join("");
    } catch (err) { contenedor.innerHTML = `<div class="alert alert-danger bg-dark text-danger border-danger">Error GraphQL: ${err.message}</div>`; }
}

async function verificarPedidoPorId() {
    const id = document.getElementById("input-verificar-pedido-id")?.value.trim();
    const box = document.getElementById("resultado-verificar-pedido");
    if (!id || !box) return;
    const headers = sesion?.access_token ? { "Authorization": `Bearer ${sesion.access_token}` } : {};
    try {
        const res = await fetch(`${API_BASE}/api/orders/${encodeURIComponent(id)}`, { headers });
        const corrId = res.headers.get("X-Correlation-ID") || "N/A";
        const data = await res.json();
        if (!res.ok) { box.innerHTML = `<div class="alert alert-danger bg-dark text-danger border-danger mt-2 py-2" style="font-size:13px;"><strong>HTTP ${res.status} (Trace: ${corrId}):</strong> ${data.detail}</div>`; return; }
        box.innerHTML = `<div class="alert alert-success bg-dark text-success border-success mt-2 py-2" style="font-size:13px;"><strong>HTTP 200 Autorizado (Trace: ${corrId}):</strong> Pedido de <code>${data.email_cliente}</code> | Estado: <strong>${data.estado}</strong> | Total: $${data.total.toLocaleString("es-CL")}</div>`;
    } catch (err) { box.innerHTML = `<div class="alert alert-danger bg-dark text-danger border-danger mt-2 py-2">Error: ${err.message}</div>`; }
}