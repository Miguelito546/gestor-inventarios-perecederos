"""RF-001 Iniciar sesión.

Cada intento queda en la bitácora (entrada, salida, fallo, bloqueo). Tras
INTENTOS_LOGIN fallos seguidos la cuenta se bloquea MINUTOS_BLOQUEO minutos.
"""
import math
from datetime import datetime, timedelta

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

import configuracion as cfg
from ..bd import auditar, bd
from ..seguridad import usuario

bp = Blueprint("auth", __name__)


def _minutos(hasta, ahora):
    return max(1, math.ceil((hasta - ahora).total_seconds() / 60))


def _pantalla(nombre="", codigo=200):
    return render_template("login.html", usuario=nombre, intentos=cfg.INTENTOS_LOGIN,
                           minutos_bloqueo=cfg.MINUTOS_BLOQUEO), codigo


@bp.route("/login", methods=["GET", "POST"])
def login():
    if usuario():
        return redirect(url_for("panel.inicio"))
    if request.method != "POST":
        return _pantalla()
    base = bd()
    ahora = base.ahora()
    nombre = request.form.get("usuario", "").strip()
    contrasena = request.form.get("contrasena", "")
    u = base.q1("SELECT * FROM usuarios WHERE username = %s", (nombre,))

    # Cuenta bloqueada por intentos fallidos (se revisa antes que la contraseña).
    bloqueo = u["bloqueado_hasta"] if u else None
    if not u:  # usuario que no existe: se cuenta en la sesión para no revelar si existe (RI-001)
        marca = session.get("bloqueo_login")
        bloqueo = datetime.fromtimestamp(marca) if marca else None
    if bloqueo and bloqueo > ahora:
        flash(f"Demasiados intentos fallidos. Espera {_minutos(bloqueo, ahora)} min y vuelve a intentarlo.", "error")
        return _pantalla(nombre, 429)

    if not u or not u["activo"] or not check_password_hash(u["password_hash"], contrasena):
        if u:
            intentos = (u["intentos_fallidos"] or 0) + 1
        else:
            intentos = session.get("intentos_login", 0) + 1
        if intentos >= cfg.INTENTOS_LOGIN:
            hasta = ahora + timedelta(minutes=cfg.MINUTOS_BLOQUEO)
            if u:
                base.ex("UPDATE usuarios SET intentos_fallidos = 0, bloqueado_hasta = %s WHERE id_usuario = %s",
                        (hasta, u["id_usuario"]))
                auditar(base, u["id_usuario"], "usuarios", "BLOQUEO",
                        f"Cuenta {nombre} bloqueada {cfg.MINUTOS_BLOQUEO} min tras {cfg.INTENTOS_LOGIN} intentos fallidos")
            else:
                session["intentos_login"] = 0
                session["bloqueo_login"] = hasta.timestamp()
                auditar(base, None, "usuarios", "BLOQUEO", f"Usuario inexistente «{nombre[:40]}»: {cfg.INTENTOS_LOGIN} intentos fallidos")
            flash(f"Usuario o contraseña incorrectos. Por seguridad, el acceso quedó bloqueado {cfg.MINUTOS_BLOQUEO} minutos.", "error")
            return _pantalla(nombre, 429)
        if u:
            base.ex("UPDATE usuarios SET intentos_fallidos = %s WHERE id_usuario = %s", (intentos, u["id_usuario"]))
        else:
            session["intentos_login"] = intentos
        auditar(base, u["id_usuario"] if u else None, "usuarios", "LOGIN_FALLIDO",
                f"Intento {intentos} de {cfg.INTENTOS_LOGIN} con el usuario «{nombre[:40]}»")
        restantes = cfg.INTENTOS_LOGIN - intentos
        # RI-001: el mensaje no revela cuál dato falló; un usuario desactivado tampoco entra.
        flash(f"Usuario o contraseña incorrectos, o la cuenta no está activa. "
              f"Te {'queda' if restantes == 1 else 'quedan'} {restantes} {'intento' if restantes == 1 else 'intentos'}.", "error")
        return _pantalla(nombre, 401)

    origen = session.get("origen")
    session.clear()
    if origen:
        session["origen"] = origen
    session.permanent = True
    session["id_usuario"] = u["id_usuario"]
    session["ultima_actividad"] = datetime.now().timestamp()
    base.ex("UPDATE usuarios SET intentos_fallidos = 0, bloqueado_hasta = NULL WHERE id_usuario = %s", (u["id_usuario"],))
    auditar(base, u["id_usuario"], "usuarios", "LOGIN", f"Inicio de sesión de {u['username']}")
    siguiente = request.args.get("siguiente", "")
    return redirect(siguiente if siguiente.startswith("/") and not siguiente.startswith("//") else url_for("panel.inicio"))


@bp.route("/logout", methods=["POST", "GET"])
def logout():
    u = usuario()
    if u:
        auditar(bd(), u["id_usuario"], "usuarios", "LOGOUT", f"Cierre de sesión de {u['username']}")
    origen = session.get("origen")
    session.clear()
    if origen:
        session["origen"] = origen
    flash("Sesión cerrada.", "info")
    return redirect(url_for("auth.login"))
