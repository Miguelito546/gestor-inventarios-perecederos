"""Movimientos del inventario (kardex): qué entró, qué salió y quién lo hizo.

Tipos: Entrada (al registrar un lote), Consumo, Merma, Ajuste por conteo físico,
Cancelación, Descuento y Donación. Nada se borra: un error se corrige cancelando el
movimiento, lo que crea el movimiento inverso con su motivo y su responsable.
El responsable siempre es la persona con la sesión iniciada.
"""
from datetime import timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..bd import auditar, bd
from ..motor import candado, ciclo
from ..permisos import exigir, puede, requiere_permiso
from ..seguridad import sucursal_actual, usuario, verificar_sucursal
from .inventario import a_decimal
from .reportes import respuesta_csv

bp = Blueprint("movimientos", __name__)

TIPOS = ("Entrada", "Consumo", "Merma", "Ajuste", "Cancelacion", "Ajuste_Descuento", "Donacion")
CANCELABLES = ("Consumo", "Merma", "Ajuste")

# Efecto de cada movimiento en la existencia del lote. Ajuste y Cancelación guardan la
# cantidad con signo; Descuento no mueve existencia (cantidad 0).
DELTA = ("CASE m.tipo_movimiento WHEN 'Entrada' THEN m.cantidad WHEN 'Ajuste' THEN m.cantidad "
         "WHEN 'Cancelacion' THEN m.cantidad ELSE -m.cantidad END")

KARDEX = (
    "SELECT * FROM ("
    " SELECT m.*, l.codigo_lote, l.id_sucursal, l.id_insumo, l.cantidad_actual, i.nombre AS insumo, i.unidad_medida,"
    " u.nombre_completo AS responsable, " + DELTA + " AS delta,"
    " SUM(" + DELTA + ") OVER (PARTITION BY m.id_lote ORDER BY m.fecha_movimiento, m.id_movimiento) AS saldo,"
    " c.id_movimiento AS id_cancelacion, uc.nombre_completo AS cancelado_por,"
    " o.tipo_movimiento AS tipo_origen, o.fecha_movimiento AS fecha_origen"
    " FROM movimientos_inventario m JOIN lotes l ON l.id_lote = m.id_lote JOIN insumos i ON i.id_insumo = l.id_insumo"
    " LEFT JOIN usuarios u ON u.id_usuario = m.id_usuario"
    " LEFT JOIN movimientos_inventario c ON c.id_movimiento_origen = m.id_movimiento"
    " LEFT JOIN usuarios uc ON uc.id_usuario = c.id_usuario"
    " LEFT JOIN movimientos_inventario o ON o.id_movimiento = m.id_movimiento_origen"
    " WHERE l.id_sucursal = %s"
    ") k WHERE 1 = 1"
)


def _filtros(base):
    hoy = base.ahora().date()
    f = {
        "desde": request.args.get("desde") or (hoy - timedelta(days=6)).isoformat(),
        "hasta": request.args.get("hasta") or hoy.isoformat(),
        "tipo": request.args.get("tipo", ""),
        "insumo": request.args.get("insumo", ""),
        "persona": request.args.get("persona", ""),
        "lote": request.args.get("lote", "").strip(),
        "alcance": request.args.get("alcance", ""),
    }
    if f["desde"] > f["hasta"]:
        f["desde"], f["hasta"] = f["hasta"], f["desde"]
    return f


@bp.route("/movimientos")
@requiere_permiso("inventario.ver")
def kardex():
    base = bd()
    suc = sucursal_actual()
    yo = usuario()["id_usuario"]
    f = _filtros(base)
    if f["alcance"] == "todos" or f["persona"] not in ("", str(yo)):
        exigir("movimientos.ver_todos")
    todos = puede("movimientos.ver_todos")

    sql, args = KARDEX + " AND DATE(k.fecha_movimiento) BETWEEN %s AND %s", [suc, f["desde"], f["hasta"]]
    if f["tipo"] in TIPOS:
        sql += " AND k.tipo_movimiento = %s"
        args.append(f["tipo"])
    if f["insumo"]:
        sql += " AND k.id_insumo = %s"
        args.append(f["insumo"])
    if f["lote"]:
        sql += " AND k.codigo_lote LIKE %s"
        args.append(f"%{f['lote']}%")
    if not todos:
        sql += " AND k.id_usuario = %s"  # sin el permiso, cada quien ve solo lo que registró
        args.append(yo)
    elif f["persona"]:
        sql += " AND k.id_usuario = %s"
        args.append(f["persona"])
    filas = base.q(sql + " ORDER BY k.fecha_movimiento DESC, k.id_movimiento DESC LIMIT 500", args)

    if request.args.get("formato") == "csv":
        return respuesta_csv(
            f"movimientos_{f['desde']}_a_{f['hasta']}.csv",
            ["Fecha", "Tipo", "Lote", "Insumo", "Cantidad", "Unidad", "Saldo del lote", "Responsable", "Motivo", "Estado"],
            [[r["fecha_movimiento"].strftime("%d/%m/%Y %H:%M"), NOMBRE_TIPO.get(r["tipo_movimiento"], r["tipo_movimiento"]),
              r["codigo_lote"], r["insumo"], r["delta"], r["unidad_medida"], r["saldo"], r["responsable"] or "",
              r["motivo_merma"] or "", f"Cancelado por {r['cancelado_por']}" if r["id_cancelacion"] else ""]
             for r in filas])

    totales = {}
    for r in filas:
        if r["tipo_movimiento"] in ("Entrada", "Consumo", "Merma", "Ajuste"):
            clave = (r["tipo_movimiento"], r["unidad_medida"])
            if not r["id_cancelacion"]:  # lo cancelado no cuenta
                totales[clave] = totales.get(clave, 0) + r["delta"]
    resumen = []
    for tipo, texto in (("Entrada", "Entradas"), ("Consumo", "Consumos"), ("Merma", "Mermas"), ("Ajuste", "Ajustes por conteo")):
        partes = [(v, unidad) for (t, unidad), v in totales.items() if t == tipo]
        resumen.append({"tipo": tipo, "texto": texto, "partes": partes})

    personas = base.q("SELECT id_usuario, nombre_completo FROM usuarios WHERE id_sucursal = %s OR rol = 'Administrador' "
                      "ORDER BY nombre_completo", (suc,)) if todos else []
    lotes_ajuste = base.q(
        "SELECT l.id_lote, l.codigo_lote, l.cantidad_actual, i.nombre AS insumo, i.unidad_medida FROM lotes l "
        "JOIN insumos i ON i.id_insumo = l.id_insumo WHERE l.id_sucursal = %s AND l.cantidad_actual > 0 "
        "ORDER BY i.nombre, l.fecha_caducidad", (suc,)) if puede("movimiento.ajuste") else []
    return render_template(
        "movimientos.html", filas=filas, f=f, tipos=TIPOS, resumen=resumen, todos=todos, personas=personas,
        insumos=base.q("SELECT id_insumo, nombre FROM insumos ORDER BY nombre"), lotes_ajuste=lotes_ajuste,
        cancelables=CANCELABLES, id_lote_ajuste=request.args.get("ajustar", ""))


NOMBRE_TIPO = {"Cancelacion": "Cancelación", "Ajuste_Descuento": "Descuento", "Donacion": "Donación"}


def _volver():
    destino = request.form.get("volver", "")
    return redirect(destino if destino.startswith("/") and not destino.startswith("//") else url_for("movimientos.kardex"))


@bp.route("/movimientos/ajuste", methods=["POST"])
@requiere_permiso("movimiento.ajuste")
def ajuste():
    """Corrige la existencia de un lote con lo que se contó físicamente."""
    base = bd()
    yo = usuario()["id_usuario"]
    contado = a_decimal(request.form.get("contado"))
    motivo = request.form.get("motivo", "").strip()
    lote = base.q1("SELECT l.*, i.unidad_medida FROM lotes l JOIN insumos i ON i.id_insumo = l.id_insumo "
                   "WHERE l.id_lote = %s", (request.form.get("id_lote"),))
    if not lote:
        flash("Selecciona un lote.", "error")
        return _volver()
    verificar_sucursal(lote["id_sucursal"])
    if contado is None or contado < 0:
        flash("Escribe la cantidad que contaste (0 o más).", "error")
    elif not motivo:
        flash("El ajuste requiere un motivo (por ejemplo: «Conteo semanal del refrigerador»).", "error")
    else:
        with candado, base.transaccion():
            actual = base.q1("SELECT cantidad_actual FROM lotes WHERE id_lote = %s FOR UPDATE", (lote["id_lote"],))["cantidad_actual"]
            diferencia = contado - actual
            if diferencia == 0:
                flash(f"El conteo coincide con el sistema ({actual} {lote['unidad_medida']}); no hubo que ajustar.", "info")
                return _volver()
            base.ex("UPDATE lotes SET cantidad_actual = %s WHERE id_lote = %s", (contado, lote["id_lote"]))
            base.ex("INSERT INTO movimientos_inventario (id_lote, id_usuario, tipo_movimiento, cantidad, motivo_merma, "
                    "sugerido_por_fefo) VALUES (%s,%s,'Ajuste',%s,%s,0)", (lote["id_lote"], yo, diferencia, motivo))
            auditar(base, yo, "movimientos_inventario", "INSERT",
                    f"Ajuste por conteo en {lote['codigo_lote']}: sistema {actual}, contado {contado} "
                    f"({diferencia:+} {lote['unidad_medida']}). {motivo}")
        ciclo(base)
        flash(f"Ajuste guardado: {lote['codigo_lote']} queda en {contado} {lote['unidad_medida']} ({diferencia:+}).", "ok")
    return _volver()


@bp.route("/movimientos/<int:id_movimiento>/cancelar", methods=["POST"])
@requiere_permiso("movimiento.cancelar")
def cancelar(id_movimiento):
    """Anula un consumo, merma o ajuste creando el movimiento inverso (nunca se borra)."""
    base = bd()
    yo = usuario()["id_usuario"]
    m = base.q1("SELECT m.*, l.codigo_lote, l.id_sucursal, i.unidad_medida FROM movimientos_inventario m "
                "JOIN lotes l ON l.id_lote = m.id_lote JOIN insumos i ON i.id_insumo = l.id_insumo "
                "WHERE m.id_movimiento = %s", (id_movimiento,))
    if not m:
        abort(404)
    verificar_sucursal(m["id_sucursal"])
    motivo = request.form.get("motivo", "").strip()
    if m["tipo_movimiento"] not in CANCELABLES:
        flash("Solo se pueden cancelar consumos, mermas y ajustes.", "error")
        return _volver()
    if not motivo:
        flash("Para cancelar un movimiento escribe el motivo.", "error")
        return _volver()
    inverso = -m["cantidad"] if m["tipo_movimiento"] == "Ajuste" else m["cantidad"]
    with candado, base.transaccion():
        if base.q1("SELECT 1 FROM movimientos_inventario WHERE id_movimiento_origen = %s FOR UPDATE", (id_movimiento,)):
            flash("Ese movimiento ya estaba cancelado.", "error")
            return _volver()
        actual = base.q1("SELECT cantidad_actual FROM lotes WHERE id_lote = %s FOR UPDATE", (m["id_lote"],))["cantidad_actual"]
        if actual + inverso < 0:
            flash(f"No se puede cancelar: el lote solo tiene {actual} {m['unidad_medida']} y quedaría en negativo.", "error")
            return _volver()
        base.ex("UPDATE lotes SET cantidad_actual = cantidad_actual + %s WHERE id_lote = %s", (inverso, m["id_lote"]))
        base.ex("INSERT INTO movimientos_inventario (id_lote, id_usuario, tipo_movimiento, cantidad, motivo_merma, "
                "sugerido_por_fefo, id_movimiento_origen) VALUES (%s,%s,'Cancelacion',%s,%s,0,%s)",
                (m["id_lote"], yo, inverso, motivo, id_movimiento))
        auditar(base, yo, "movimientos_inventario", "INSERT",
                f"Cancelación del movimiento {id_movimiento} ({m['tipo_movimiento']} de {m['cantidad']} en "
                f"{m['codigo_lote']}): {motivo}")
    ciclo(base)
    flash(f"{NOMBRE_TIPO.get(m['tipo_movimiento'], m['tipo_movimiento'])} cancelado. Se devolvieron {inverso:+} "
          f"{m['unidad_medida']} al lote {m['codigo_lote']}.", "ok")
    return _volver()
