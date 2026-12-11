"""Administración.

RF-017 Gestionar usuarios y roles
RF-018 Gestionar sucursales y umbrales
RNF-011 Consulta de la bitácora
"""
import time
from datetime import timedelta

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, session, url_for
from werkzeug.security import generate_password_hash

from .. import permisos
from ..bd import auditar, bd, reiniciar_base
from ..motor import candado
from ..permisos import requiere_permiso
from ..seguridad import ROLES, usuario
from .inventario import a_decimal
from .legal import PRIVACIDAD, TERMINOS
from .reportes import respuesta_csv

bp = Blueprint("admin", __name__, url_prefix="/admin")


# ---------------------------------------------------------------- RF-017
@bp.route("/usuarios", methods=["GET", "POST"])
@requiere_permiso("admin.usuarios")
def usuarios():
    base = bd()
    sucursales = base.q("SELECT * FROM sucursales ORDER BY id_sucursal")
    editar = None
    if request.args.get("editar"):
        editar = base.q1("SELECT * FROM usuarios WHERE id_usuario = %s", (request.args["editar"],))
    if request.method == "POST":
        d = {k: request.form.get(k, "").strip() for k in ("id_usuario", "nombre_completo", "username", "contrasena", "rol", "id_sucursal")}
        activo = 1 if request.form.get("activo") else 0
        errores = []
        if not d["nombre_completo"] or not d["username"]:
            errores.append("Nombre y usuario son obligatorios.")
        if d["rol"] not in ROLES:
            errores.append("Elige un rol válido.")
        if d["rol"] in ("Empleado", "Supervisor") and not d["id_sucursal"]:
            errores.append("Los empleados y supervisores necesitan una sucursal.")
        if not d["id_usuario"] and len(d["contrasena"]) < 6:
            errores.append("La contraseña inicial debe tener al menos 6 caracteres.")
        if d["contrasena"] and len(d["contrasena"]) < 6:
            errores.append("La contraseña debe tener al menos 6 caracteres.")
        repetido = base.q1("SELECT id_usuario FROM usuarios WHERE username = %s AND id_usuario <> %s",
                           (d["username"], d["id_usuario"] or 0))
        if repetido:
            errores.append(f"El usuario «{d['username']}» ya existe.")
        if d["id_usuario"] and int(d["id_usuario"]) == usuario()["id_usuario"] and (not activo or d["rol"] != "Administrador"):
            errores.append("No puedes desactivarte ni quitarte el rol de administrador a ti mismo.")
        sucursal = int(d["id_sucursal"]) if d["id_sucursal"] and d["rol"] != "Administrador" else None
        if errores:
            for e in errores:
                flash(e, "error")
            return redirect(url_for("admin.usuarios", editar=d["id_usuario"] or None))
        yo = usuario()["id_usuario"]
        if d["id_usuario"]:
            base.ex("UPDATE usuarios SET nombre_completo=%s, username=%s, rol=%s, id_sucursal=%s, activo=%s WHERE id_usuario=%s",
                    (d["nombre_completo"], d["username"], d["rol"], sucursal, activo, d["id_usuario"]))
            if d["contrasena"]:
                base.ex("UPDATE usuarios SET password_hash=%s WHERE id_usuario=%s",
                        (generate_password_hash(d["contrasena"]), d["id_usuario"]))
            auditar(base, yo, "usuarios", "UPDATE",
                    f"Usuario {d['username']}: rol {d['rol']}, sucursal {sucursal}, {'activo' if activo else 'inactivo'}"
                    + (", contraseña cambiada" if d["contrasena"] else ""))
            flash(f"Usuario {d['username']} actualizado. Los permisos se aplican en su siguiente acción.", "ok")
        else:
            nuevo = base.ex("INSERT INTO usuarios (id_sucursal, nombre_completo, username, password_hash, rol, activo) "
                            "VALUES (%s,%s,%s,%s,%s,%s)",
                            (sucursal, d["nombre_completo"], d["username"], generate_password_hash(d["contrasena"]), d["rol"], activo))
            auditar(base, yo, "usuarios", "INSERT", f"Usuario {nuevo} {d['username']} ({d['rol']})")
            flash(f"Usuario {d['username']} creado.", "ok")
        return redirect(url_for("admin.usuarios"))
    lista = base.q("SELECT u.*, s.nombre AS sucursal, a.fecha_aceptacion FROM usuarios u "
                   "LEFT JOIN sucursales s ON s.id_sucursal = u.id_sucursal "
                   "LEFT JOIN aceptaciones_legales a ON a.id_usuario = u.id_usuario "
                   "AND a.version_terminos = %s AND a.version_privacidad = %s "
                   "ORDER BY u.activo DESC, u.rol, u.nombre_completo", (TERMINOS["version"], PRIVACIDAD["version"]))
    return render_template("usuarios.html", usuarios=lista, sucursales=sucursales, roles=ROLES, editar=editar)


# ---------------------------------------------------------------- RF-018
@bp.route("/sucursales", methods=["GET", "POST"])
@requiere_permiso("admin.usuarios")
def sucursales():
    base = bd()
    yo = usuario()["id_usuario"]
    if request.method == "POST":
        tipo = request.form.get("tipo")
        if tipo == "sucursal":
            id_s = request.form.get("id_sucursal")
            nombre, direccion = request.form.get("nombre", "").strip(), request.form.get("direccion", "").strip()
            activa = 1 if request.form.get("activa") else 0
            if not nombre or not direccion:
                flash("Nombre y dirección son obligatorios.", "error")
            elif base.q1("SELECT 1 FROM sucursales WHERE nombre = %s AND id_sucursal <> %s", (nombre, id_s or 0)):
                flash("Ya existe una sucursal con ese nombre.", "error")
            elif id_s:
                base.ex("UPDATE sucursales SET nombre=%s, direccion=%s, telefono=%s, activa=%s WHERE id_sucursal=%s",
                        (nombre, direccion, request.form.get("telefono") or None, activa, id_s))
                auditar(base, yo, "sucursales", "UPDATE", f"Sucursal {id_s}: {nombre}")
                flash("Sucursal actualizada.", "ok")
            else:
                with base.transaccion():
                    nuevo = base.ex("INSERT INTO sucursales (nombre, direccion, telefono) VALUES (%s,%s,%s)",
                                    (nombre, direccion, request.form.get("telefono") or None))
                    base.ex("INSERT INTO configuracion_umbrales (id_sucursal) VALUES (%s)", (nuevo,))
                    auditar(base, yo, "sucursales", "INSERT", f"Sucursal {nuevo}: {nombre}")
                flash(f"Sucursal registrada con los umbrales por defecto. Agrega sus equipos.", "ok")
                return redirect(url_for("admin.sucursales", ver=nuevo))
            return redirect(url_for("admin.sucursales", ver=id_s))
        if tipo == "equipo":
            guardar_equipo(base, yo)
            return redirect(url_for("admin.sucursales", ver=request.form.get("id_sucursal")))
        if tipo == "umbrales":
            guardar_umbrales(base, yo)
            return redirect(url_for("admin.sucursales", ver=request.form.get("id_sucursal")))
    lista = base.q("SELECT s.*, (SELECT COUNT(*) FROM equipos_almacenamiento e WHERE e.id_sucursal = s.id_sucursal) AS equipos "
                   "FROM sucursales s ORDER BY s.id_sucursal")
    ver = request.args.get("ver", type=int) or (lista[0]["id_sucursal"] if lista else None)
    actual = next((s for s in lista if s["id_sucursal"] == ver), None)
    equipos = base.q("SELECT * FROM equipos_almacenamiento WHERE id_sucursal = %s ORDER BY id_equipo", (ver,)) if actual else []
    umbrales = base.q1("SELECT * FROM configuracion_umbrales WHERE id_sucursal = %s", (ver,)) if actual else None
    editar_equipo = request.args.get("equipo", type=int)
    return render_template("sucursales.html", sucursales=lista, actual=actual, equipos=equipos, umbrales=umbrales,
                           editar_equipo=editar_equipo, nueva=request.args.get("nueva"))


def guardar_equipo(base, yo):
    f = request.form
    tipo_eq = f.get("tipo_equipo")
    tmin, tmax = a_decimal(f.get("temp_min")), a_decimal(f.get("temp_max"))
    if not f.get("nombre_equipo", "").strip() or tipo_eq not in ("refrigeracion", "congelacion"):
        flash("Nombre y tipo del equipo son obligatorios.", "error")
        return
    if tmin is None or tmax is None:
        flash("Las temperaturas deben ser números.", "error")
        return
    if tmin > tmax:
        flash("La temperatura mínima no puede ser mayor que la máxima.", "error")
        return
    estado = f.get("estado_operativo", "normal")
    if estado not in ("normal", "alerta_temperatura", "fuera_de_servicio"):
        estado = "normal"
    if f.get("id_equipo"):
        base.ex("UPDATE equipos_almacenamiento SET nombre_equipo=%s, tipo_equipo=%s, temp_min_permitida=%s, temp_max_permitida=%s, "
                "estado_operativo=%s WHERE id_equipo=%s AND id_sucursal=%s",
                (f["nombre_equipo"].strip(), tipo_eq, tmin, tmax, estado, f["id_equipo"], f["id_sucursal"]))
        auditar(base, yo, "equipos_almacenamiento", "UPDATE", f"Equipo {f['id_equipo']}: rango {tmin} a {tmax} °C, {estado}")
        flash("Equipo actualizado.", "ok")
    else:
        nuevo = base.ex("INSERT INTO equipos_almacenamiento (id_sucursal, nombre_equipo, tipo_equipo, temp_min_permitida, "
                        "temp_max_permitida) VALUES (%s,%s,%s,%s,%s)", (f["id_sucursal"], f["nombre_equipo"].strip(), tipo_eq, tmin, tmax))
        auditar(base, yo, "equipos_almacenamiento", "INSERT", f"Equipo {nuevo} en sucursal {f['id_sucursal']}")
        flash("Equipo registrado; el simulador empezará a enviar sus lecturas.", "ok")


def guardar_umbrales(base, yo):
    f = request.form
    campos = ("dias_anticipacion_caducidad", "tiempo_tolerado_temp_min", "pct_descuento_nivel_1",
              "pct_descuento_nivel_2", "horas_min_donacion", "minutos_sin_senal")
    valores = {c: a_decimal(f.get(c)) for c in campos}
    if any(v is None or v < 0 for v in valores.values()):
        flash("Todos los parámetros deben ser números positivos.", "error")
        return
    if valores["pct_descuento_nivel_1"] > 100 or valores["pct_descuento_nivel_2"] > 100:
        flash("Los porcentajes no pueden pasar de 100.", "error")
        return
    if valores["tiempo_tolerado_temp_min"] < 1 or valores["minutos_sin_senal"] < 1:
        flash("El tiempo tolerado y el de sin señal deben ser de al menos 1 minuto.", "error")
        return
    for c in ("dias_anticipacion_caducidad", "tiempo_tolerado_temp_min", "horas_min_donacion", "minutos_sin_senal"):
        valores[c] = int(valores[c])
    base.ex("UPDATE configuracion_umbrales SET " + ", ".join(f"{c} = %s" for c in campos) + " WHERE id_sucursal = %s",
            [valores[c] for c in campos] + [f["id_sucursal"]])
    auditar(base, yo, "configuracion_umbrales", "UPDATE",
            f"Sucursal {f['id_sucursal']}: " + ", ".join(f"{c}={valores[c]}" for c in campos))
    flash("Parámetros guardados; se aplican en las siguientes evaluaciones de alertas.", "ok")


# ---------------------------------------------------------------- RNF-011 Bitácora
EVENTOS = {
    "sesion": ("Inicio y cierre de sesión", "b.operacion IN ('LOGIN', 'LOGOUT')"),
    "fallos": ("Intentos fallidos y bloqueos", "b.operacion IN ('LOGIN_FALLIDO', 'BLOQUEO')"),
    "denegado": ("Accesos denegados", "b.operacion = 'DENEGADO'"),
    "inventario": ("Entradas, salidas y ajustes", "b.tabla_afectada IN ('lotes', 'movimientos_inventario')"),
    "permisos": ("Cambios de permisos", "b.tabla_afectada = 'permisos_rol'"),
    "legal": ("Términos y aviso aceptados", "b.tabla_afectada = 'aceptaciones_legales'"),
    "otros": ("Otros cambios", "b.operacion IN ('INSERT', 'UPDATE', 'DELETE') "
                              "AND b.tabla_afectada NOT IN ('lotes', 'movimientos_inventario', 'permisos_rol', "
                              "'aceptaciones_legales')"),
}
TABLAS = {
    "lotes": "Lote", "movimientos_inventario": "Movimiento", "usuarios": "Usuario", "sucursales": "Sucursal",
    "alertas": "Alerta", "insumos": "Insumo", "proveedores": "Proveedor", "bancos_alimentos": "Banco de alimentos",
    "sugerencias_descuento": "Descuento", "propuestas_donacion": "Donación", "equipos_almacenamiento": "Equipo",
    "configuracion_sucursal": "Umbrales", "permisos_rol": "Permisos", "aceptaciones_legales": "Términos aceptados",
    "todas": "Datos de prueba",
}


def evento(b):
    """Nombre corto y color del evento, como lo leería una persona."""
    op, tabla, detalle = b["operacion"], b["tabla_afectada"], b["detalles"] or ""
    fijos = {"LOGIN": ("Inicio de sesión", "azul"), "LOGOUT": ("Cierre de sesión", "gris"),
             "LOGIN_FALLIDO": ("Intento fallido", "rojo"), "BLOQUEO": ("Cuenta bloqueada", "rojo"),
             "DENEGADO": ("Acceso denegado", "rojo")}
    if op in fijos:
        return fijos[op]
    if tabla == "permisos_rol":
        return "Permiso cambiado", "verde"
    if tabla == "aceptaciones_legales":
        return "Aceptó términos", "verde"
    if tabla == "movimientos_inventario":
        for inicio, texto, clase in (("Consumo", "Consumo", "azul"), ("Merma", "Merma", "naranja"),
                                     ("Ajuste", "Ajuste", "morado"), ("Cancelación", "Cancelación", "gris")):
            if detalle.startswith(inicio):
                return texto, clase
    if tabla == "lotes" and op == "INSERT":
        return "Entrada", "verde"
    accion = {"INSERT": "Alta", "UPDATE": "Cambio", "DELETE": "Baja"}.get(op, op)
    return f"{accion}: {TABLAS.get(tabla, tabla)}", "gris"


@bp.route("/bitacora")
@requiere_permiso("admin.bitacora")
def bitacora():
    base = bd()
    hoy = base.ahora().date()
    f = {k: request.args.get(k, "") for k in ("persona", "evento", "desde", "hasta", "texto")}
    if not request.args:
        f["desde"] = (hoy - timedelta(days=7)).isoformat()
    sql = ("SELECT b.*, u.nombre_completo, u.rol, u.username FROM bitacora_auditoria b "
           "LEFT JOIN usuarios u ON u.id_usuario = b.id_usuario WHERE 1 = 1")
    args = []
    if f["persona"]:
        sql += " AND b.id_usuario = %s"
        args.append(f["persona"])
    if f["evento"] in EVENTOS:
        sql += " AND " + EVENTOS[f["evento"]][1]
    if f["desde"]:
        sql += " AND DATE(b.fecha_registro) >= %s"
        args.append(f["desde"])
    if f["hasta"]:
        sql += " AND DATE(b.fecha_registro) <= %s"
        args.append(f["hasta"])
    if f["texto"]:
        sql += " AND b.detalles LIKE %s"
        args.append(f"%{f['texto']}%")
    registros = base.q(sql + " ORDER BY b.id_bitacora DESC LIMIT 500", args)
    for b in registros:
        b["evento"], b["clase"] = evento(b)
    if request.args.get("formato") == "csv":
        return respuesta_csv("bitacora.csv", ["Fecha", "Persona", "Rol", "Evento", "Detalle", "Desde"],
                             [[b["fecha_registro"].strftime("%d/%m/%Y %H:%M:%S"), b["nombre_completo"] or "Sistema",
                               b["rol"] or "", b["evento"], b["detalles"] or "", b["origen"] or ""] for b in registros])
    personas = base.q("SELECT id_usuario, nombre_completo, rol FROM usuarios ORDER BY nombre_completo")
    return render_template("bitacora.html", registros=registros, f=f, eventos=EVENTOS, personas=personas)


# ---------------------------------------------------------------- Permisos por rol (RF-017, RNF-003)
@bp.route("/permisos", methods=["GET", "POST"])
@requiere_permiso("admin.permisos")
def permisos_rol():
    base = bd()
    if request.method == "POST":
        if request.form.get("accion") == "restaurar":
            valores = {(rol, c[0]): c[4][rol] for c in permisos.CATALOGO for rol in permisos.ROLES_CONFIGURABLES}
        else:
            valores = {(rol, c[0]): f"{rol}|{c[0]}" in request.form
                       for c in permisos.CATALOGO for rol in permisos.ROLES_CONFIGURABLES}
        yo = usuario()["id_usuario"]
        with base.transaccion():
            cambios = permisos.guardar(base, valores, yo)
            if cambios:
                auditar(base, yo, "permisos_rol", "UPDATE", "; ".join(cambios))
        if cambios:
            flash(f"Permisos guardados ({len(cambios)} {'cambio' if len(cambios) == 1 else 'cambios'}). "
                  "Se aplican de inmediato. Puedes comprobarlos en «Validar permisos».", "ok")
        else:
            flash("No había cambios que guardar.", "info")
        return redirect(url_for("admin.permisos_rol"))
    tabla = permisos.tabla_permisos(base)
    grupos = {}
    for clave, grupo, texto, ayuda, defecto in permisos.CATALOGO:
        grupos.setdefault(grupo, []).append({
            "clave": clave, "texto": texto, "ayuda": ayuda,
            "valores": {rol: tabla[(rol, clave)] for rol in permisos.ROLES_CONFIGURABLES},
            "defecto": defecto})
    ultimo = base.q1("SELECT b.fecha_registro, u.nombre_completo FROM bitacora_auditoria b "
                     "LEFT JOIN usuarios u ON u.id_usuario = b.id_usuario WHERE b.tabla_afectada = 'permisos_rol' "
                     "ORDER BY b.id_bitacora DESC LIMIT 1")
    return render_template("permisos.html", grupos=grupos, solo_admin=permisos.SOLO_ADMIN,
                           roles=permisos.ROLES_CONFIGURABLES, ultimo=ultimo)


# ---------------------------------------------------------------- Validar permisos (pruebas de seguridad)
# (texto, método, endpoint, argumentos, datos, permisos que exige; el último es el que se prueba)
PRUEBAS = [
    ("Consultar inventario", "GET", "inventario.consultar", {}, None, ["inventario.ver"]),
    ("Registrar entrada de producto (lote)", "POST", "inventario.registrar_lote", {}, {}, ["lote.registrar"]),
    ("Registrar salida (consumo)", "POST", "inventario.registrar_movimiento", {}, {"tipo": "Consumo"},
     ["inventario.ver", "movimiento.consumo"]),
    ("Registrar merma con motivo", "POST", "inventario.registrar_movimiento", {}, {"tipo": "Merma"},
     ["inventario.ver", "movimiento.merma"]),
    ("Ver movimientos de otras personas", "GET", "movimientos.kardex", {"alcance": "todos"}, None,
     ["inventario.ver", "movimientos.ver_todos"]),
    ("Ajuste por conteo físico", "POST", "movimientos.ajuste", {}, {}, ["movimiento.ajuste"]),
    ("Cancelar un movimiento", "POST", "movimientos.cancelar", {"id_movimiento": 0}, {}, ["movimiento.cancelar"]),
    ("Atender o cerrar una alerta", "POST", "alertas.detalle", {"id_alerta": 0}, {}, ["inventario.ver", "alertas.gestionar"]),
    ("Autorizar un descuento", "GET", "aprovechamiento.descuentos", {}, None, ["aprovechamiento.autorizar"]),
    ("Proponer una donación", "GET", "aprovechamiento.donaciones", {}, None, ["aprovechamiento.autorizar"]),
    ("Consultar trazabilidad", "GET", "trazabilidad.buscar", {}, None, ["trazabilidad.ver"]),
    ("Ver predicción de consumo", "GET", "prediccion.ver", {}, None, ["ia.prediccion"]),
    ("Generar reportes", "GET", "reportes.generar_reporte", {}, None, ["reportes.generar"]),
    ("Editar catálogos", "GET", "inventario.catalogos", {}, None, ["catalogos.editar"]),
    ("Usar el simulador IoT", "GET", "monitoreo.control_simulador", {}, None, ["simulador.usar"]),
    ("Crear o editar usuarios", "GET", "admin.usuarios", {}, None, ["admin.usuarios"]),
    ("Cambiar permisos por rol", "POST", "admin.permisos_rol", {}, {}, ["admin.permisos"]),
    ("Ver la bitácora completa", "GET", "admin.bitacora", {}, None, ["admin.bitacora"]),
]


def ejecutar_pruebas(base):
    """Intenta cada acción con una cuenta real de cada rol y compara con lo configurado.

    Las peticiones llevan una clave interna que hace que el sistema se detenga justo en la
    revisión del permiso: no se ejecuta ni se guarda nada (y la base rechaza escrituras).
    """
    cuentas = {}
    for rol in permisos.ROLES_CONFIGURABLES:
        cuentas[rol] = base.q1("SELECT id_usuario, nombre_completo, username FROM usuarios WHERE rol = %s AND activo = 1 "
                               "ORDER BY id_usuario LIMIT 1", (rol,))
    yo = usuario()
    cuentas["Administrador"] = {"id_usuario": yo["id_usuario"], "nombre_completo": yo["nombre_completo"],
                                "username": yo["username"]}
    app = current_app._get_current_object()
    cabeceras = {"X-Prueba-Permisos": app.config["TOKEN_PRUEBA"]}
    filas = []
    with app.app_context():  # contexto aparte: no mezcla la sesión del administrador con las pruebas
        clientes = {}
        for rol, cuenta in cuentas.items():
            if not cuenta:
                continue
            cliente = app.test_client()
            with cliente.session_transaction() as s:
                s["id_usuario"] = cuenta["id_usuario"]
                s["ultima_actividad"] = time.time()
            clientes[rol] = cliente
        for texto, metodo, endpoint, argumentos, datos, claves in PRUEBAS:
            ruta = url_for(endpoint, **argumentos)
            fila = {"texto": texto, "ruta": ruta, "metodo": metodo, "roles": {}, "coinciden": 0, "total": 0}
            for rol in ("Empleado", "Supervisor", "Administrador"):
                if rol not in clientes:
                    fila["roles"][rol] = {"resultado": "Sin cuenta", "esperado": None, "ok": None}
                    continue
                esperado = all(permisos.puede(c, rol) for c in claves)
                r = clientes[rol].open(ruta, method=metodo, data=datos,
                                       headers=dict(cabeceras, **{"X-Prueba-Clave": claves[-1]}))
                obtenido = {204: True, 403: False}.get(r.status_code)
                ok = obtenido is not None and obtenido == esperado
                fila["roles"][rol] = {
                    "resultado": "Permitido" if obtenido else "Bloqueado" if obtenido is False else f"Error {r.status_code}",
                    "esperado": "Permitido" if esperado else "Bloqueado", "ok": ok}
                fila["total"] += 1
                fila["coinciden"] += int(ok)
            filas.append(fila)
    return filas, cuentas


@bp.route("/validar", methods=["GET", "POST"])
@requiere_permiso("admin.permisos")
def validar():
    base = bd()
    filas = cuentas = None
    if request.method == "POST":
        filas, cuentas = ejecutar_pruebas(base)
        total = sum(f["total"] for f in filas)
        bien = sum(f["coinciden"] for f in filas)
        if bien == total:
            flash(f"{bien} de {total} resultados coinciden con los permisos configurados.", "ok")
        else:
            flash(f"{total - bien} de {total} resultados NO coinciden con lo configurado. Revisa las filas en rojo.", "error")
    return render_template("validar.html", filas=filas, cuentas=cuentas, hora=base.ahora())


@bp.route("/reiniciar-demo", methods=["POST"])
@requiere_permiso("admin.usuarios")
def reiniciar_demo():
    if request.form.get("confirmacion") != "REINICIAR":
        flash("Escribe REINICIAR para confirmar.", "error")
        return redirect(url_for("admin.bitacora"))
    with candado:
        reiniciar_base()  # también limpia los modos del simulador (tabla simulador_modos)
    session.clear()
    flash("Datos de demostración recargados. Inicia sesión de nuevo.", "ok")
    return redirect(url_for("auth.login"))


# ---------------------------------------------------------------- Interruptor remoto de copias (app/licencia.py)
MINUTOS_ABIERTA = 3  # si se reportó hace menos de esto, la copia está abierta ahora


@bp.route("/copias", methods=["GET", "POST"])
@requiere_permiso("admin.usuarios")
def copias():
    from .. import licencia

    base = bd()
    yo = usuario()["id_usuario"]
    esta = licencia.id_copia()
    if request.method == "POST":
        accion = request.form.get("accion")
        id_copia = request.form.get("id_copia", "")
        if accion in ("desactivar", "activar") and id_copia:
            if accion == "desactivar" and id_copia == esta:
                flash("No puedes desactivar la copia que estás usando ahora.", "error")
            else:
                fila = base.q1("SELECT equipo FROM licencias WHERE id_copia = %s", (id_copia,))
                if fila:
                    base.ex("UPDATE licencias SET activa = %s, fecha_cambio = NOW() WHERE id_copia = %s",
                            (1 if accion == "activar" else 0, id_copia))
                    texto = "activó" if accion == "activar" else "desactivó"
                    auditar(base, yo, "licencias", "UPDATE", f"Se {texto} la copia {id_copia} ({fila['equipo']})")
                    flash(f"Copia de {fila['equipo']} {'activada' if accion == 'activar' else 'desactivada'}. "
                          + ("Se cerrará en menos de un minuto si está abierta." if accion == "desactivar" else
                             "Ya se puede abrir de nuevo."), "ok")
        elif accion == "nota" and id_copia:
            base.ex("UPDATE licencias SET nota = %s WHERE id_copia = %s",
                    ((request.form.get("nota") or "").strip()[:200] or None, id_copia))
            flash("Nota guardada.", "ok")
        elif accion == "desactivar_todas":
            if request.form.get("confirmacion", "").strip().upper() != "DESACTIVAR":
                flash("Escribe DESACTIVAR para confirmar.", "error")
            else:
                n = base.ex("UPDATE licencias SET activa = 0, fecha_cambio = NOW() WHERE activa = 1 AND id_copia <> %s",
                            (esta,))
                base.ex("UPDATE licencias_ajustes SET valor = '0' WHERE clave = 'nuevas_activas'")
                auditar(base, yo, "licencias", "UPDATE",
                        f"Se desactivaron todas las copias menos la de este equipo ({n or 0}); las nuevas entran desactivadas")
                flash("Todas las demás copias quedaron desactivadas y las computadoras nuevas no podrán entrar. "
                      "Las que estén abiertas se cerrarán en menos de un minuto.", "ok")
        elif accion == "activar_todas":
            n = base.ex("UPDATE licencias SET activa = 1, fecha_cambio = NOW() WHERE activa = 0")
            base.ex("UPDATE licencias_ajustes SET valor = '1' WHERE clave = 'nuevas_activas'")
            auditar(base, yo, "licencias", "UPDATE", f"Se activaron todas las copias ({n or 0}); las nuevas entran activas")
            flash("Todas las copias quedaron activas, y las computadoras nuevas también podrán entrar.", "ok")
        elif accion == "ajustes":
            nuevas = "1" if request.form.get("nuevas_activas") == "1" else "0"
            mensaje = (request.form.get("mensaje") or "").strip()[:255] or licencia.MENSAJE_POR_DEFECTO
            base.ex("REPLACE INTO licencias_ajustes (clave, valor) VALUES ('nuevas_activas', %s), ('mensaje', %s)",
                    (nuevas, mensaje))
            auditar(base, yo, "licencias_ajustes", "UPDATE",
                    f"Copias nuevas: {'activas' if nuevas == '1' else 'desactivadas'}; mensaje: «{mensaje}»")
            flash("Ajustes guardados.", "ok")
        return redirect(url_for("admin.copias"))

    lista = base.q("SELECT *, TIMESTAMPDIFF(MINUTE, ultima_vez, NOW()) AS minutos FROM licencias "
                   "ORDER BY activa DESC, ultima_vez DESC")
    for c in lista:
        c["abierta"] = c["minutos"] is not None and 0 <= c["minutos"] < MINUTOS_ABIERTA
    datos = {f["clave"]: f["valor"] for f in base.q("SELECT clave, valor FROM licencias_ajustes")}
    return render_template("copias.html", copias=lista, esta=esta, ajustes=datos,
                           mensaje_defecto=licencia.MENSAJE_POR_DEFECTO, minutos_abierta=MINUTOS_ABIERTA)
