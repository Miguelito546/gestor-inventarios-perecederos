"""Términos y condiciones, Aviso de privacidad y Manual de usuario.

Cada persona acepta los Términos y el Aviso la primera vez que inicia sesión (y otra vez
si cambia la versión). Se guarda quién aceptó, qué versión, cuándo y desde dónde.
"""
from pathlib import Path

from flask import (Blueprint, current_app, flash, g, redirect, render_template, request, send_file, session,
                   url_for)

from ..bd import auditar, bd, origen_actual
from ..seguridad import requiere_sesion, usuario

bp = Blueprint("legal", __name__)

# Al cambiar el texto, sube la versión: todos tendrán que aceptarla otra vez al entrar.
# Los PDF están en static/docs y el texto completo en legal_terminos.html y legal_privacidad.html.
TERMINOS = {"version": "1.1", "fecha": "29/11/2026"}
PRIVACIDAD = {"version": "1.1", "fecha": "29/11/2026"}
VERSION = f"T{TERMINOS['version']}-P{PRIVACIDAD['version']}"

# Pantallas que se pueden abrir aunque todavía no se acepten los términos
LIBRES = {"static", "auth.login", "auth.logout", "legal.aceptar", "legal.terminos", "legal.privacidad",
          "legal.documento"}

DOCUMENTOS = {
    "manual": ("Manual_de_Usuario.pdf", "Manual de usuario"),
    "terminos": ("Terminos_y_Condiciones.pdf", "Términos y condiciones"),
    "privacidad": ("Aviso_de_Privacidad.pdf", "Aviso de privacidad"),
}


def aceptacion(base, id_usuario):
    """La aceptación de la versión vigente, o None si falta."""
    return base.q1("SELECT * FROM aceptaciones_legales WHERE id_usuario = %s AND version_terminos = %s "
                   "AND version_privacidad = %s", (id_usuario, TERMINOS["version"], PRIVACIDAD["version"]))


def revisar_aceptacion():
    """Se llama en cada petición con sesión: si falta aceptar, manda a la pantalla de aceptación."""
    if session.get("legal") == VERSION or request.endpoint in LIBRES or request.path.startswith("/api/"):
        return None
    if aceptacion(bd(), g.usuario["id_usuario"]):
        session["legal"] = VERSION
        return None
    siguiente = request.full_path if request.method == "GET" else None
    return redirect(url_for("legal.aceptar", siguiente=siguiente.rstrip("?") if siguiente else None))


def ya_acepto():
    return session.get("legal") == VERSION


@bp.app_context_processor
def contexto_legal():
    return {"legal_aceptado": ya_acepto(), "version_terminos": TERMINOS, "version_privacidad": PRIVACIDAD,
            "en_escritorio": session.get("origen") == "escritorio"}


@bp.route("/aceptar", methods=["GET", "POST"])
@requiere_sesion
def aceptar():
    base = bd()
    u = usuario()
    siguiente = request.values.get("siguiente", "")
    if not (siguiente.startswith("/") and not siguiente.startswith("//")):
        siguiente = url_for("panel.inicio")
    if ya_acepto():
        return redirect(siguiente)
    if request.method == "POST":
        if not request.form.get("acepto"):
            flash("Para continuar marca la casilla «He leído y acepto».", "error")
        else:
            if not aceptacion(base, u["id_usuario"]):
                base.ex("INSERT INTO aceptaciones_legales (id_usuario, version_terminos, version_privacidad, origen) "
                        "VALUES (%s,%s,%s,%s)", (u["id_usuario"], TERMINOS["version"], PRIVACIDAD["version"],
                                                 origen_actual()))
                auditar(base, u["id_usuario"], "aceptaciones_legales", "INSERT",
                        f"{u['username']} aceptó los Términos y condiciones v{TERMINOS['version']} "
                        f"y el Aviso de privacidad v{PRIVACIDAD['version']}")
            session["legal"] = VERSION
            flash("Gracias. Puedes volver a leer los términos y el aviso en «Ayuda».", "ok")
            return redirect(siguiente)
    return render_template("aceptar.html", siguiente=siguiente, sin_menu=True)


@bp.route("/terminos")
def terminos():
    return render_template("legal_terminos.html", sin_menu=bool(usuario()) and not ya_acepto())


@bp.route("/privacidad")
def privacidad():
    return render_template("legal_privacidad.html", sin_menu=bool(usuario()) and not ya_acepto())


@bp.route("/documentos/<nombre>")
def documento(nombre):
    """PDF original. ?formato=pdf lo descarga (en el .exe abre «Guardar como»); sin él, se ve en pantalla."""
    if nombre not in DOCUMENTOS:
        return redirect(url_for("legal.ayuda"))
    if nombre == "manual" and not usuario():
        return redirect(url_for("auth.login", siguiente=request.path))
    archivo, _titulo = DOCUMENTOS[nombre]
    ruta = Path(current_app.static_folder) / "docs" / archivo
    return send_file(ruta, mimetype="application/pdf", as_attachment=request.args.get("formato") == "pdf",
                     download_name=archivo)


@bp.route("/ayuda")
@requiere_sesion
def ayuda():
    return render_template("ayuda.html", aceptado=aceptacion(bd(), usuario()["id_usuario"]))
