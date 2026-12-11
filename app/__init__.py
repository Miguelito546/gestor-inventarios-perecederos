"""Gestor Inteligente de Inventarios y Trazabilidad de Productos Perecederos — prototipo v2."""
import hashlib
import logging
import secrets
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from markupsafe import Markup, escape

import configuracion as cfg
from . import permisos
from .iconos import ICONOS
from .bd import bd, cerrar_bd
from .seguridad import sucursal_actual

ESTADO_CLASE = {"Fresco": "verde", "Próximo a vencer": "amarillo", "Vencido": "rojo", "Retenido": "morado"}
SEVERIDAD_CLASE = {"Critica": "rojo", "Alta": "naranja", "Media": "amarillo"}
NOMBRES = {
    "Cadena_de_frio": "Cadena de frío", "Sin_senal": "Sin señal", "Prediccion_frio": "Riesgo de falla de frío", "En_atencion": "En atención",
    "Critica": "Crítica", "Ajuste_Descuento": "Descuento", "Donacion": "Donación",
    "refrigeracion": "Refrigeración", "congelacion": "Congelación", "Cancelacion": "Cancelación",
    "alerta_temperatura": "Alerta de temperatura", "fuera_de_servicio": "Fuera de servicio", "normal": "Normal",
}


def iniciales(nombre):
    partes = [p for p in (nombre or "").split() if p]
    return ((partes[0][0] + (partes[1][0] if len(partes) > 1 else "")) if partes else "?").upper()


def limpiar_sesion():
    """Cierra la sesión pero recuerda si es la ventana del .exe (para la bitácora)."""
    origen = session.get("origen")
    session.clear()
    if origen:
        session["origen"] = origen


def crear_app():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=cfg.CLAVE_SECRETA,
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=cfg.MINUTOS_INACTIVIDAD),
        JSON_AS_ASCII=False,
        # Clave interna de «Validar permisos»: cambia en cada arranque y nunca sale del programa.
        TOKEN_PRUEBA=secrets.token_hex(16),
    )
    app.teardown_appcontext(cerrar_bd)

    # --- Archivos estáticos: cada versión de un .css o .js lleva su propia huella (?v=...) ---
    # Así el navegador o la ventana del .exe nunca usan una copia vieja guardada en caché.
    huellas = {}

    @app.url_defaults
    def huella_estatica(endpoint, valores):
        if endpoint == "static" and "filename" in valores:
            nombre = valores["filename"]
            if nombre not in huellas:
                ruta = Path(app.static_folder) / nombre
                try:
                    huellas[nombre] = hashlib.md5(ruta.read_bytes(), usedforsecurity=False).hexdigest()[:10]
                except OSError:
                    huellas[nombre] = None
            if huellas[nombre]:
                valores["v"] = huellas[nombre]

    @app.after_request
    def sin_copias_viejas(respuesta):
        if request.endpoint == "static":
            respuesta.headers["Cache-Control"] = "no-cache"  # siempre pregunta si cambió (responde 304 si no)
        return respuesta

    # --- Formatos RNF-012: DD/MM/AAAA ---
    @app.template_filter("fecha")
    def fecha(v, hora=True):
        if not v:
            return "—"
        return v.strftime("%d/%m/%Y %H:%M" if hora and isinstance(v, datetime) else "%d/%m/%Y")

    @app.template_filter("fecha_iso")
    def fecha_iso(texto):
        """'2026-11-28' → '28/11/2026' (RNF-012)."""
        try:
            return datetime.fromisoformat(texto).strftime("%d/%m/%Y")
        except (TypeError, ValueError):
            return texto or "—"

    @app.template_filter("num")
    def num(v, dec=2):
        if v is None:
            return "—"
        v = Decimal(v)
        texto = f"{v:,.{dec}f}"
        return texto.rstrip("0").rstrip(".") if "." in texto else texto

    @app.template_filter("nombre")
    def nombre(v):
        return NOMBRES.get(v, v)

    @app.template_filter("clase_estado")
    def clase_estado(v):
        return ESTADO_CLASE.get(v, "gris")

    @app.template_filter("clase_sev")
    def clase_sev(v):
        return SEVERIDAD_CLASE.get(v, "gris")

    # --- Interruptor remoto: copia desactivada desde la base (app/licencia.py) ---
    @app.before_request
    def copia_desactivada():
        from . import licencia
        if licencia.estado["bloqueada"] and request.endpoint != "static":
            g.usuario = None
            return render_template("error.html", titulo=licencia.estado["mensaje"],
                                   mensaje="Esta copia de CeroMerma fue desactivada por el administrador. "
                                           "No se borró ningún dato de esta computadora."), 503

    # --- Sesión e inactividad (RF-001) ---
    @app.before_request
    def cargar_usuario():
        g.usuario = None
        g.prueba_permisos = request.headers.get("X-Prueba-Permisos") == app.config["TOKEN_PRUEBA"]
        g.prueba_clave = request.headers.get("X-Prueba-Clave") if g.prueba_permisos else None
        if request.endpoint in ("static",):
            return
        if request.args.get("origen") == "escritorio":  # la ventana del .exe se identifica al abrir
            session["origen"] = "escritorio"
        id_usuario = session.get("id_usuario")
        if not id_usuario:
            return
        ultimo = session.get("ultima_actividad")
        ahora = datetime.now().timestamp()
        if ultimo and ahora - ultimo > cfg.MINUTOS_INACTIVIDAD * 60:
            limpiar_sesion()
            flash(f"Tu sesión se cerró tras {cfg.MINUTOS_INACTIVIDAD} min sin actividad.", "info")
            return redirect(url_for("auth.login"))
        u = bd().q1(
            "SELECT u.*, s.nombre AS sucursal FROM usuarios u LEFT JOIN sucursales s ON s.id_sucursal = u.id_sucursal "
            "WHERE u.id_usuario = %s",
            (id_usuario,),
        )
        if not u or not u["activo"]:
            limpiar_sesion()
            return redirect(url_for("auth.login"))
        g.usuario = u
        # Las actualizaciones automáticas de pantalla (/api/...) no cuentan como actividad.
        if not request.path.startswith("/api/"):
            session["ultima_actividad"] = ahora
        if not g.prueba_permisos:  # primera vez: aceptar Términos y Aviso de privacidad
            from .modulos.legal import revisar_aceptacion
            return revisar_aceptacion()

    @app.context_processor
    def contexto():
        u = g.get("usuario")
        datos = {"u": u, "ahora": datetime.now()}
        if u:
            datos["ahora"] = bd().ahora()  # hora de la base (Villahermosa, RNF-012)
            datos["id_sucursal_actual"] = sucursal_actual()
            datos["alertas_pendientes"] = bd().q1(
                "SELECT COUNT(*) AS n FROM alertas WHERE estado_alerta <> 'Cerrada' AND id_sucursal = %s",
                (datos["id_sucursal_actual"],),
            )["n"]
            datos["avatar"] = iniciales(u["nombre_completo"])
            if u["rol"] == "Administrador":
                # Solo las sucursales activas (y la que esté elegida, aunque se haya desactivado)
                datos["sucursales_menu"] = bd().q(
                    "SELECT id_sucursal, nombre FROM sucursales WHERE activa = 1 OR id_sucursal = %s ORDER BY id_sucursal",
                    (datos["id_sucursal_actual"],),
                )
        return datos

    app.add_template_global(permisos.puede, "puede")
    app.add_template_global(iniciales, "iniciales")
    app.add_template_global(ICONOS, "iconos")

    # --- Estado vacío reutilizable (RF de consulta sin resultados) ---
    @app.template_global()
    def huella_actual():
        """Huella de los datos al dibujar la pantalla (punto de partida para detectar cambios)."""
        from .modulos.panel import huella_datos
        try:
            return huella_datos(bd(), sucursal_actual())
        except Exception:  # noqa: BLE001  sin huella, la primera consulta la toma como punto de partida
            return ""

    @app.template_global()
    def vacio(texto, url=None, accion=None, icono="∅", tipo=""):
        boton = f'<a class="btn chico claro" href="{escape(url)}">{escape(accion)}</a>' if url and accion else ""
        return Markup(f'<div class="vacio {escape(tipo)}"><span class="vacio-icono" aria-hidden="true">{escape(icono)}</span>'
                      f'<p>{escape(texto)}</p>{boton}</div>')

    # --- Pantallas de error con opción de reintentar ---
    @app.errorhandler(404)
    def no_encontrado(_e):
        return render_template("error.html", titulo="No encontramos esta página",
                               mensaje="Puede que el enlace sea incorrecto o que el registro ya no exista."), 404

    @app.errorhandler(500)
    def error_interno(_e):
        g.usuario = None  # no vuelve a consultar la base, que pudo ser la causa del error
        return render_template("error.html", titulo="Algo salió mal",
                               mensaje="No se pudo completar la operación. Revisa la conexión con la base de datos "
                                       "y vuelve a intentarlo."), 500

    app.register_error_handler(permisos.PermisoDenegado, permisos.respuesta_denegado)
    app.register_error_handler(permisos.PruebaSuperada, lambda _e: ("", 204))

    @app.errorhandler(403)
    def prohibido(_e):
        if g.get("prueba_permisos"):
            return "", 403
        flash("No tienes acceso a datos de otra sucursal (RNF-004).", "error")
        return redirect(url_for("panel.inicio"))

    from .modulos import (auth, panel, inventario, movimientos, monitoreo, alertas, trazabilidad,
                          aprovechamiento, reportes, administracion, legal, prediccion)
    for modulo in (auth, panel, inventario, movimientos, monitoreo, alertas, trazabilidad,
                   aprovechamiento, reportes, administracion, legal, prediccion):
        app.register_blueprint(modulo.bp)
    return app
