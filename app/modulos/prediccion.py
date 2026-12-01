"""Predicción con IA: consumo esperado, merma esperada por lote y pedido sugerido (ver app/ia.py)."""
from datetime import timedelta

from flask import Blueprint, render_template

from .. import ia
from ..bd import bd
from ..permisos import requiere_permiso
from ..seguridad import sucursal_actual

bp = Blueprint("prediccion", __name__)


@bp.route("/prediccion")
@requiere_permiso("ia.prediccion")
def ver():
    base = bd()
    suc = sucursal_actual()
    ahora = base.ahora()
    proy = ia.proyeccion(base, suc, ahora)
    lotes = base.q(
        "SELECT l.*, i.nombre AS insumo, i.unidad_medida, e.nombre_equipo FROM lotes l "
        "JOIN insumos i ON i.id_insumo = l.id_insumo JOIN equipos_almacenamiento e ON e.id_equipo = l.id_equipo "
        "WHERE l.id_sucursal = %s AND l.cantidad_actual > 0 ORDER BY l.fecha_caducidad", (suc,))
    for l in lotes:
        l.update(proy["lotes"].get(l["id_lote"], {"merma": None, "riesgo": "Sin datos", "se_acaba": None}))
    insumos = sorted(proy["insumos"].values(), key=lambda x: x["insumo"] or "")
    for x in insumos:
        x["dia_fuerte"], x["factor_fuerte"] = ia.dia_mas_fuerte(x["factores"])
    hoy = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    dias = [ia.DIAS_SEMANA[(hoy + timedelta(days=k)).weekday()][:3].capitalize() + (hoy + timedelta(days=k)).strftime(" %d")
            for k in range(1, 8)]
    equipos = base.q("SELECT * FROM equipos_almacenamiento WHERE id_sucursal = %s", (suc,))
    tendencias = []
    for e in equipos:
        lecturas = [(f["fecha_hora_lectura"], f["temperatura_registrada"]) for f in base.q(
            "SELECT fecha_hora_lectura, temperatura_registrada FROM lecturas_temperatura WHERE id_equipo = %s "
            "AND fecha_hora_lectura >= %s ORDER BY fecha_hora_lectura",
            (e["id_equipo"], ahora - timedelta(minutes=ia.VENTANA_TENDENCIA_MIN)))]
        t = ia.tendencia(lecturas)
        tendencias.append({"equipo": e, "pendiente": t[0] * 60 if t else None,
                           "riesgo": ia.riesgo_equipo(base, e, ahora),
                           "ultima": float(lecturas[-1][1]) if lecturas else None})
    return render_template("prediccion.html", insumos=insumos, lotes=lotes, dias=dias, tendencias=tendencias,
                           resumen=ia.resumen_dia(base, suc, ahora), ia=ia)
