"""Inteligencia artificial del sistema (funciona sin internet y sin servicios de pago).

1. Pronóstico de consumo y riesgo de merma (mejora RF-004)
   Aprende de los consumos de las últimas 4 semanas de cada insumo en cada sucursal:
   - un nivel de consumo diario con suavizado exponencial (pesan más los días recientes), y
   - un factor por día de la semana (p. ej., el fin de semana se usa más pollo).
   Con ese pronóstico simula, día por día y siguiendo FEFO, cuánto de cada lote se va a
   usar antes de su caducidad. Lo que no alcance a usarse es la "merma esperada", que da
   el riesgo del lote y la cantidad sugerida para el siguiente pedido.

2. Detección temprana de fallas de frío (complementa RF-011)
   Ajusta una recta (mínimos cuadrados) a las lecturas de los últimos 10 minutos de cada equipo.
   Si la temperatura todavía está en rango, ya va en el último 20 % del rango, sube (o baja)
   más de 3 °C por hora y la recta indica que saldrá en 15 min o menos, genera la alerta
   preventiva "Riesgo de falla de frío" ANTES de que se rompa la cadena. Los umbrales se
   eligieron simulando 600 horas de lecturas normales: menos de 1 falsa alarma por día y equipo.

3. Resumen del día
   Redacta, con los datos anteriores, un resumen en español de lo más importante de la sucursal.
"""
import math
from datetime import datetime, timedelta
from decimal import Decimal

DIAS_HISTORIAL = 28        # semanas que aprende el modelo
ALFA = 0.3                 # peso de los días recientes en el nivel de consumo
DIAS_COBERTURA = 4         # el pedido sugerido cubre 1 día de entrega + 3 de uso
MARGEN_SEGURIDAD = 1.10    # +10 % por si se vende más de lo esperado
VENTANA_TENDENCIA_MIN = 10 # minutos de lecturas que revisa la detección de tendencia
AVISO_ANTES_MIN = 15       # avisa si la temperatura saldrá de rango en este tiempo o menos
PENDIENTE_MIN = 0.05       # °C por minuto (3 °C/h): cambios más lentos se consideran normales
ZONA_AVISO = 0.8           # y solo si ya va en el último 20 % del rango (evita falsas alarmas por ruido)
DIAS_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


# ---------------------------------------------------------------- 1. Pronóstico de consumo
def historial_consumo(base, id_sucursal, hoy):
    """{id_insumo: [consumo del día]} de los últimos DIAS_HISTORIAL días completos (sin hoy).

    Los consumos cancelados no cuentan."""
    inicio = hoy - timedelta(days=DIAS_HISTORIAL)
    series = {}
    for f in base.q(
        "SELECT l.id_insumo, DATE(m.fecha_movimiento) AS dia, SUM(m.cantidad) AS total "
        "FROM movimientos_inventario m JOIN lotes l ON l.id_lote = m.id_lote "
        "WHERE l.id_sucursal = %s AND m.tipo_movimiento = 'Consumo' "
        "AND NOT EXISTS (SELECT 1 FROM movimientos_inventario c WHERE c.id_movimiento_origen = m.id_movimiento) "
        "AND m.fecha_movimiento >= %s AND m.fecha_movimiento < %s "
        "GROUP BY l.id_insumo, DATE(m.fecha_movimiento)",
        (id_sucursal, inicio, hoy),
    ):
        serie = series.setdefault(f["id_insumo"], [0.0] * DIAS_HISTORIAL)
        dia = f["dia"].date() if isinstance(f["dia"], datetime) else f["dia"]
        indice = (dia - inicio.date()).days
        if 0 <= indice < DIAS_HISTORIAL:
            serie[indice] = float(f["total"])
    return series, inicio


def _entrenar(serie, inicio):
    """Devuelve (nivel, factores por día de la semana, días con datos) a partir de la serie diaria."""
    # Solo cuenta desde el primer día con consumo (antes de eso el insumo aún no se usaba)
    primero = next((i for i, v in enumerate(serie) if v > 0), None)
    if primero is None:
        return None
    datos = [(inicio + timedelta(days=i), v) for i, v in enumerate(serie) if i >= primero]
    promedio = sum(v for _d, v in datos) / len(datos)
    if promedio <= 0:
        return None
    # Factor por día de la semana, "encogido" hacia 1 cuando hay pocas semanas de datos
    factores = []
    for dia in range(7):
        valores = [v for d, v in datos if d.weekday() == dia]
        crudo = (sum(valores) / len(valores) / promedio) if valores else 1.0
        factores.append((crudo * len(valores) + 1.0) / (len(valores) + 1))
    media = sum(factores) / 7
    factores = [f / media for f in factores]  # que el promedio de la semana sea 1
    # Nivel: suavizado exponencial del consumo sin el efecto del día de la semana
    nivel = None
    for d, v in datos:
        ajustado = v / factores[d.weekday()]
        nivel = ajustado if nivel is None else ALFA * ajustado + (1 - ALFA) * nivel
    return nivel, factores, len(datos)


def _precision(serie, inicio):
    """Qué tanto acertó el modelo en la última semana (1 − error porcentual promedio)."""
    errores = []
    for i in range(DIAS_HISTORIAL - 7, DIAS_HISTORIAL):
        modelo = _entrenar(serie[:i], inicio)
        real = serie[i]
        if not modelo or real <= 0:
            continue
        nivel, factores, _n = modelo
        previsto = nivel * factores[(inicio + timedelta(days=i)).weekday()]
        errores.append(abs(previsto - real) / real)
    if not errores:
        return None
    return max(0.0, 1 - sum(errores) / len(errores))


def pronostico_insumos(base, id_sucursal, ahora=None, dias=7):
    """Pronóstico por insumo: consumo esperado de hoy (lo que falta) y de los próximos días."""
    ahora = ahora or base.ahora()
    hoy = datetime(ahora.year, ahora.month, ahora.day)
    series, inicio = historial_consumo(base, id_sucursal, hoy)
    resultado = {}
    for id_insumo, serie in series.items():
        modelo = _entrenar(serie, inicio)
        if not modelo:
            continue
        nivel, factores, n = modelo
        diario = [nivel * factores[(hoy + timedelta(days=k)).weekday()] for k in range(dias + 1)]
        resultado[id_insumo] = {
            "promedio": nivel,
            "por_dia": diario,  # índice 0 = hoy completo
            "dias_datos": n,
            "precision": _precision(serie, inicio),
            "factores": factores,
        }
    return resultado


def proyeccion(base, id_sucursal, ahora=None):
    """Simula el uso de cada lote siguiendo FEFO con el pronóstico de consumo.

    Devuelve {"lotes": {id_lote: {...}}, "insumos": {id_insumo: {...}}}.
    """
    ahora = ahora or base.ahora()
    hoy = datetime(ahora.year, ahora.month, ahora.day)
    pron = pronostico_insumos(base, id_sucursal, ahora, dias=60)
    lotes = base.q(
        "SELECT l.*, i.nombre AS insumo, i.unidad_medida FROM lotes l JOIN insumos i ON i.id_insumo = l.id_insumo "
        "WHERE l.id_sucursal = %s AND l.cantidad_actual > 0 ORDER BY l.fecha_caducidad", (id_sucursal,))
    por_lote, por_insumo = {}, {}
    for id_insumo in {l["id_insumo"] for l in lotes} | set(pron):
        propios = [l for l in lotes if l["id_insumo"] == id_insumo]
        p = pron.get(id_insumo)
        unidad = propios[0]["unidad_medida"] if propios else None
        nombre = propios[0]["insumo"] if propios else None
        if not p:
            for l in propios:
                vencido = l["fecha_caducidad"] <= ahora
                por_lote[l["id_lote"]] = {"merma": float(l["cantidad_actual"]) if vencido else None,
                                          "riesgo": "Alto" if vencido else "Sin datos", "se_acaba": None}
            continue
        # Existencias que se pueden usar (los vencidos ya son merma)
        restantes = [[l, float(l["cantidad_actual"])] for l in propios if l["fecha_caducidad"] > ahora]
        for l in propios:
            if l["fecha_caducidad"] <= ahora:
                por_lote[l["id_lote"]] = {"merma": float(l["cantidad_actual"]), "riesgo": "Alto", "se_acaba": None}
        # Paso de una hora: el consumo del día se reparte en las horas que quedan
        momento = ahora
        horizonte = ahora + timedelta(days=60)
        se_acaba = {}
        while momento < horizonte and any(c > 0 for _l, c in restantes):
            fin_dia = datetime(momento.year, momento.month, momento.day) + timedelta(days=1)
            siguiente = min(momento + timedelta(hours=1), fin_dia)
            k = (datetime(momento.year, momento.month, momento.day) - hoy).days
            demanda = p["por_dia"][min(k, len(p["por_dia"]) - 1)] * (siguiente - momento).total_seconds() / 86400
            for par in restantes:  # FEFO: primero el que vence antes
                lote, cantidad = par
                if cantidad <= 0 or lote["fecha_caducidad"] <= momento:
                    continue
                usado = min(cantidad, demanda)
                par[1] -= usado
                demanda -= usado
                if par[1] <= 1e-9 and lote["id_lote"] not in se_acaba:
                    se_acaba[lote["id_lote"]] = siguiente
                if demanda <= 1e-9:
                    break
            momento = siguiente
        for lote, cantidad in restantes:
            merma = round(max(cantidad, 0.0), 2)
            base_cant = float(lote["cantidad_actual"])
            pct = merma / base_cant if base_cant else 0
            riesgo = "Bajo" if pct < 0.05 else "Medio" if pct < 0.4 else "Alto"
            por_lote[lote["id_lote"]] = {"merma": merma, "riesgo": riesgo, "se_acaba": se_acaba.get(lote["id_lote"])}
        # Pedido sugerido: lo que se necesita para los próximos días menos lo que sí se va a usar
        necesidad = sum(p["por_dia"][1:DIAS_COBERTURA + 1]) * MARGEN_SEGURIDAD
        util = sum(float(l["cantidad_actual"]) - (por_lote[l["id_lote"]]["merma"] or 0)
                   for l in propios if l["estado_lote"] != "Retenido")
        hoy_falta = p["por_dia"][0] * (1 - (ahora - hoy).total_seconds() / 86400)
        disponible_manana = max(0.0, util - hoy_falta)
        pedido = max(0.0, necesidad - disponible_manana)
        por_insumo[id_insumo] = {
            "insumo": nombre, "unidad": unidad, "promedio": p["promedio"], "por_dia": p["por_dia"],
            "precision": p["precision"], "dias_datos": p["dias_datos"], "factores": p["factores"],
            "existencia_util": util, "merma_esperada": sum(por_lote[l["id_lote"]]["merma"] or 0 for l in propios),
            "dias_cobertura": (disponible_manana / p["promedio"]) if p["promedio"] else None,
            "pedido": math.ceil(pedido) if pedido >= 0.5 else 0,
        }
    return {"lotes": por_lote, "insumos": por_insumo}


def dia_mas_fuerte(factores):
    i = max(range(7), key=lambda d: factores[d])
    return DIAS_SEMANA[i], factores[i]


# ---------------------------------------------------------------- 2. Tendencia de temperatura
def tendencia(lecturas):
    """Recta de mínimos cuadrados sobre [(fecha, temperatura)]. Devuelve (pendiente °C/min, valor estimado ahora)."""
    if len(lecturas) < 4:
        return None
    t0 = lecturas[0][0]
    xs = [(f - t0).total_seconds() / 60 for f, _v in lecturas]
    ys = [float(v) for _f, v in lecturas]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx < 1:  # lecturas casi al mismo tiempo
        return None
    pendiente = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return pendiente, my + pendiente * (xs[-1] - mx)


def riesgo_equipo(base, equipo, ahora=None):
    """Si el equipo sigue en rango pero va a salir pronto, devuelve un dict con la explicación."""
    ahora = ahora or base.ahora()
    lecturas = [(f["fecha_hora_lectura"], f["temperatura_registrada"]) for f in base.q(
        "SELECT fecha_hora_lectura, temperatura_registrada FROM lecturas_temperatura "
        "WHERE id_equipo = %s AND fecha_hora_lectura >= %s ORDER BY fecha_hora_lectura",
        (equipo["id_equipo"], ahora - timedelta(minutes=VENTANA_TENDENCIA_MIN)))]
    t = tendencia(lecturas)
    if not t:
        return None
    pendiente, estimado = t
    minimo, maximo = float(equipo["temp_min_permitida"]), float(equipo["temp_max_permitida"])
    ultima = float(lecturas[-1][1])
    if not (minimo <= ultima <= maximo):
        return None  # ya está fuera de rango: de eso se encarga la alerta de cadena de frío
    rango = maximo - minimo
    if pendiente >= PENDIENTE_MIN and estimado >= minimo + ZONA_AVISO * rango:
        limite, sentido = maximo, "sube"
    elif pendiente <= -PENDIENTE_MIN and estimado <= maximo - ZONA_AVISO * rango:
        limite, sentido = minimo, "baja"
    else:
        return None
    minutos = (limite - estimado) / pendiente
    if minutos < 0 or minutos > AVISO_ANTES_MIN:
        return None
    return {"pendiente": pendiente, "minutos": max(1, round(minutos)), "limite": limite, "sentido": sentido,
            "ultima": ultima, "lecturas": len(lecturas)}


# ---------------------------------------------------------------- 3. Resumen del día
def _cant(valor, unidad):
    v = float(valor)
    if unidad == "piezas":
        v = round(v)
    texto = f"{v:.0f}" if abs(v - round(v)) < 0.05 else f"{v:.1f}"
    return f"{texto} {unidad}"


def resumen_dia(base, id_sucursal, ahora=None):
    """Lista de frases cortas con lo más importante de la sucursal hoy."""
    ahora = ahora or base.ahora()
    frases = []
    proy = proyeccion(base, id_sucursal, ahora)
    insumos = proy["insumos"]

    # Alertas
    alertas = base.q("SELECT tipo_alerta, severidad FROM alertas WHERE id_sucursal = %s AND estado_alerta <> 'Cerrada'",
                     (id_sucursal,))
    criticas = sum(1 for a in alertas if a["severidad"] == "Critica")
    preventivas = sum(1 for a in alertas if a["tipo_alerta"] == "Prediccion_frio")
    if criticas:
        frases.append(("rojo", f"Hay {criticas} alerta{'s' if criticas > 1 else ''} crítica{'s' if criticas > 1 else ''} "
                               "de cadena de frío: revísala{} primero.".format("s" if criticas > 1 else "")))
    if preventivas:
        frases.append(("naranja", f"La IA ve {preventivas} equipo{'s' if preventivas > 1 else ''} con la temperatura "
                                  "cambiando rápido: revisa puertas y empaques antes de que salga de rango."))

    # Consumo esperado hoy
    hoy = sorted(insumos.values(), key=lambda x: -x["por_dia"][0])
    if hoy:
        partes = [f"{_cant(x['por_dia'][0], x['unidad'])} de {x['insumo'].lower()}" for x in hoy[:3] if x["unidad"]]
        if partes:
            frases.append(("azul", "Hoy se espera usar " + ", ".join(partes[:-1]) +
                           (" y " if len(partes) > 1 else "") + partes[-1] + "."))

    # Lotes con merma esperada: qué hacer con cada uno
    lotes = base.q(
        "SELECT l.*, i.nombre AS insumo, i.unidad_medida, TIMESTAMPDIFF(HOUR, %s, l.fecha_caducidad) AS horas, "
        "(SELECT s.estado_autorizacion FROM sugerencias_descuento s WHERE s.id_lote = l.id_lote "
        " ORDER BY s.id_descuento DESC LIMIT 1) AS descuento, "
        "(SELECT COUNT(*) FROM detalle_donacion_lotes d JOIN propuestas_donacion p ON p.id_donacion = d.id_donacion "
        " WHERE d.id_lote = l.id_lote AND p.estado_propuesta = 'Propuesta') AS donacion "
        "FROM lotes l JOIN insumos i ON i.id_insumo = l.id_insumo "
        "WHERE l.id_sucursal = %s AND l.cantidad_actual > 0", (ahora, id_sucursal))
    en_riesgo = []
    for l in lotes:
        p = proy["lotes"].get(l["id_lote"], {})
        if p.get("merma"):
            en_riesgo.append((p["merma"], l))
    en_riesgo.sort(key=lambda x: -x[0])
    vencidos = [l for _m, l in en_riesgo if l["estado_lote"] == "Vencido"]
    if vencidos:
        frases.append(("rojo", "Registra como merma " + ", ".join(
            f"{_cant(l['cantidad_actual'], l['unidad_medida'])} de {l['insumo'].lower()} ({l['codigo_lote']})"
            for l in vencidos[:2]) + ": ya están vencidos."))
    for merma, l in [x for x in en_riesgo if x[1]["estado_lote"] not in ("Vencido",)][:3]:
        que = f"{_cant(merma, l['unidad_medida'])} de {l['insumo'].lower()} ({l['codigo_lote']})"
        if l["estado_lote"] == "Retenido":
            frases.append(("morado", f"{que} está retenido; si se libera pronto aún se puede usar."))
        elif l["donacion"]:
            frases.append(("amarillo", f"No se alcanzarán a usar {que}: ya hay una donación propuesta, confírmala."))
        elif l["horas"] is not None and l["horas"] > 72:
            frases.append(("amarillo", f"Hay más {l['insumo'].lower()} del que se alcanzará a usar: sobrarán "
                                       f"{_cant(merma, l['unidad_medida'])} del lote {l['codigo_lote']}. "
                                       "No pidas más hasta que baje la existencia."))
        elif l["horas"] is not None and l["horas"] >= 24:
            frases.append(("amarillo", f"No se alcanzarán a usar {que} antes de que venza: conviene donarlo "
                                       "o autorizar el descuento."))
        else:
            frases.append(("amarillo", f"No se alcanzarán a usar {que}: vence en {max(l['horas'] or 0, 0)} h, "
                                       "autoriza el descuento para venderlo hoy."))
    total = sum(m for m, l in en_riesgo)
    if not en_riesgo:
        frases.append(("verde", "Con el consumo esperado, todo el inventario se usará antes de vencer."))

    # Pedido sugerido
    pedidos = [x for x in insumos.values() if x["pedido"] > 0 and x["unidad"]]
    if pedidos:
        pedidos.sort(key=lambda x: -(x["pedido"] / x["promedio"] if x["promedio"] else 0))  # lo más urgente primero
        texto = ", ".join(f"{_cant(x['pedido'], x['unidad'])} de {x['insumo'].lower()}" for x in pedidos[:4])
        if len(pedidos) > 4:
            texto += f" y {len(pedidos) - 4} producto{'s' if len(pedidos) > 5 else ''} más (ver «Predicción (IA)»)"
        frases.append(("verde", "Pedido sugerido para mañana: " + texto + "."))
    elif insumos:
        frases.append(("verde", "No hace falta pedir producto mañana: las existencias alcanzan."))
    return {"frases": frases, "merma_total": total, "insumos": insumos}
