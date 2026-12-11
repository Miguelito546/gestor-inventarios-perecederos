"""Aplicación de escritorio: abre el prototipo en su propia ventana.

Es el programa que se convierte en CeroMerma.exe. También se puede probar con:
    python escritorio.py

Lee la conexión de conexion.ini (junto al .exe). Si no existe, lo crea a partir de la plantilla.
Mientras la ventana está abierta, la aplicación también se puede usar desde el navegador.
"""
import base64
import html
import logging
import os
import shutil
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

import configuracion as cfg

TITULO = "CeroMerma"
_RAIZ = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
log = logging.getLogger("escritorio")
estado = {"url": None, "ventana": None, "guardados": set()}
TIPOS_ARCHIVO = {".pdf": "Archivo PDF (*.pdf)", ".csv": "Archivo CSV para Excel (*.csv)"}


def configurar_registro():
    manejadores = [logging.StreamHandler()] if sys.stderr else []
    try:
        manejadores.append(logging.FileHandler(cfg.CARPETA_BASE / "gestor.log", encoding="utf-8"))
    except OSError:
        pass
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s", handlers=manejadores)


def asegurar_conexion_ini():
    """La primera vez crea conexion.ini con la plantilla para que solo haya que llenarlo."""
    if not cfg.ARCHIVO_CONEXION.exists():
        plantilla = _RAIZ / "conexion.ejemplo.ini"
        try:
            shutil.copyfile(plantilla, cfg.ARCHIVO_CONEXION)
            log.info("Se creó %s a partir de la plantilla", cfg.ARCHIVO_CONEXION)
        except OSError as e:
            log.warning("No se pudo crear conexion.ini: %s", e)


def abrir_archivo(ruta):
    ruta = str(ruta)
    if sys.platform.startswith("win"):
        os.startfile(ruta)  # noqa: S606 - abre con el programa predeterminado (Bloc de notas / Explorador)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", ruta])
    else:
        subprocess.Popen(["xdg-open", ruta])


def carpeta_descargas():
    for carpeta in (Path.home() / "Downloads", Path.home() / "Descargas", Path.home() / "Documents"):
        if carpeta.is_dir():
            return str(carpeta)
    return ""


class Api:
    """Funciones que las pantallas pueden llamar desde la ventana (pywebview.api.*)."""

    def abrir_conexion(self):
        asegurar_conexion_ini()
        abrir_archivo(cfg.ARCHIVO_CONEXION)

    def abrir_carpeta(self):
        abrir_archivo(cfg.CARPETA_BASE)

    def cerrar(self):
        """Botón «Cerrar» del aviso de copia desactivada."""
        os._exit(0)

    def guardar_archivo(self, nombre, datos_base64):
        """Guarda un reporte (PDF o CSV) con el cuadro "Guardar como" de Windows.

        Aunque la persona cambie el nombre y borre la extensión, el archivo siempre
        queda como .pdf o .csv. Devuelve la ruta guardada, o None si se canceló.
        """
        import webview

        nombre = Path(str(nombre)).name or "reporte.pdf"
        extension = Path(nombre).suffix.lower()
        if extension not in TIPOS_ARCHIVO:
            extension = ".pdf"
            nombre += extension
        ventana = estado["ventana"] or webview.windows[0]
        elegido = ventana.create_file_dialog(webview.FileDialog.SAVE, directory=carpeta_descargas(),
                                             save_filename=nombre, file_types=(TIPOS_ARCHIVO[extension],))
        if not elegido:
            return None
        ruta = Path(elegido[0] if isinstance(elegido, (list, tuple)) else elegido)
        if ruta.suffix.lower() != extension:
            ruta = ruta.with_name(ruta.name + extension)
        ruta.write_bytes(base64.b64decode(datos_base64))
        estado["guardados"].add(str(ruta))
        log.info("Reporte guardado en %s", ruta)
        return str(ruta)

    def abrir_guardado(self, ruta):
        """Abre un archivo que se acaba de guardar (solo los guardados en esta sesión)."""
        if ruta in estado["guardados"]:
            abrir_archivo(ruta)

    def mostrar_guardado(self, ruta):
        """Abre la carpeta del archivo guardado y lo deja seleccionado."""
        if ruta not in estado["guardados"]:
            return
        if sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", ruta])  # noqa: S603,S607
        else:
            abrir_archivo(Path(ruta).parent)


# ------------------------------------------------------------------ Pantallas internas
ESTILO = """
<style>
  :root { color-scheme: light dark; }
  body { font-family: "Segoe UI", system-ui, sans-serif; margin: 0; min-height: 100vh; display: grid;
         place-items: center; background: #f2f6f3; color: #101b15; }
  .caja { max-width: 640px; padding: 32px; background: #fff; border-radius: 12px;
          box-shadow: 0 4px 20px rgba(16,27,21,.10); }
  h1 { font-size: 20px; margin: 0 0 12px; }
  p, li { line-height: 1.5; }
  code { background: #e9f0ea; padding: 2px 6px; border-radius: 4px; word-break: break-all; }
  .detalle { font-size: 13px; color: #4a5d50; background: #f7faf8; padding: 10px; border-radius: 6px; }
  button { font: inherit; padding: 8px 16px; margin: 8px 8px 0 0; border-radius: 6px; border: 1px solid #2d5e40;
           background: #2d5e40; color: #fff; cursor: pointer; }
  button.claro { background: #fff; color: #2d5e40; }
  .giro { width: 36px; height: 36px; border: 4px solid #d6e2d9; border-top-color: #2d5e40; border-radius: 50%;
          animation: g 1s linear infinite; margin: 0 auto 16px; }
  @keyframes g { to { transform: rotate(360deg); } }
  @media (prefers-color-scheme: dark) {
    body { background: #101b15; color: #e6efe7; } .caja { background: #1b2b21; }
    code, .detalle { background: #284332; color: #c9dacb; } button.claro { background: #1b2b21; color: #a7c5a9; }
    button { background: #527d61; border-color: #527d61; } .giro { border-color: #284332; border-top-color: #a7c5a9; }
  }
</style>
"""

PANTALLA_CARGA = f"""<!doctype html><html lang="es"><head><meta charset="utf-8">{ESTILO}
<style>
  body {{ display: block; }}
  .marco {{ display: grid; grid-template-columns: 248px 1fr; min-height: 100vh; width: 100vw; }}
  .lat {{ border-right: 1px solid #1b2b21; padding: 20px 14px; background: #101b15; }}
  .lat .esq {{ background: #1b2b21; }}
  .area {{ padding: 24px; }}
  .esq {{ position: relative; overflow: hidden; background: #e2ebe4; border-radius: 6px; margin-bottom: 10px; }}
  .esq::after {{ content: ""; position: absolute; inset: 0; transform: translateX(-100%);
    background: linear-gradient(90deg, transparent, #f2f6f3, transparent); animation: b 1.3s infinite; }}
  @keyframes b {{ to {{ transform: translateX(100%); }} }}
  .fila {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 24px 0; }}
  .estado {{ position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%); background: #101b15; color: #e6efe7;
    padding: 8px 16px; border-radius: 999px; font-size: 13px; }}
  @media (prefers-color-scheme: dark) {{
    .lat {{ background: #0c1510; border-color: #1f3328; }} .esq, .lat .esq {{ background: #284332; }}
    .esq::after {{ background: linear-gradient(90deg, transparent, #33523f, transparent); }}
  }}
  @media (max-width: 800px) {{ .marco {{ grid-template-columns: 1fr; }} .lat {{ display: none; }} }}
</style></head>
<body aria-busy="true"><div class="marco" aria-hidden="true">
  <div class="lat"><div class="esq" style="height:34px;width:70%"></div><br>
    {"".join('<div class="esq" style="height:14px;width:%d%%"></div>' % w for w in (60, 75, 55, 80, 50, 65, 70, 45))}</div>
  <div class="area"><div class="esq" style="height:26px;width:30%"></div><div class="esq" style="height:14px;width:45%"></div>
    <div class="fila">{"".join('<div class="esq" style="height:86px"></div>' for _ in range(4))}</div>
    <div class="fila" style="grid-template-columns: 1fr 1fr">{"".join('<div class="esq" style="height:220px"></div>' for _ in range(2))}</div></div>
</div>
<p class="estado" role="status">Conectando con la base de datos ({html.escape(cfg.DB_HOST)})…</p></body></html>"""


def pantalla_error(mensaje):
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8">{ESTILO}</head>
<body><div class="caja"><h1>No se pudo conectar con la base de datos</h1>
<p>Revisa que haya internet y que los datos de <b>conexion.ini</b> sean correctos
(servidor, puerto, usuario, contraseña y <code>ssl = si</code> si la base está en la nube).</p>
<p>Archivo: <code>{html.escape(str(cfg.ARCHIVO_CONEXION))}</code></p>
<p class="detalle">{html.escape(mensaje)}</p>
<p>Después de guardar los cambios, <b>cierra esta ventana y vuelve a abrir el programa</b>.</p>
<button onclick="pywebview.api.abrir_conexion()">Abrir conexion.ini</button>
<button class="claro" onclick="pywebview.api.abrir_carpeta()">Abrir la carpeta del programa</button>
</div></body></html>"""


def pantalla_desactivada(mensaje):
    """Aviso cuando esta copia se apagó desde la base (app/licencia.py). No borra nada."""
    from app.licencia import SEGUNDOS_ANTES_DE_CERRAR, id_copia

    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8">{ESTILO}</head>
<body><div class="caja" role="alert"><h1>{html.escape(mensaje)}</h1>
<p>Esta copia de {TITULO} fue desactivada por el administrador y ya no se puede usar.
No se borró ningún archivo ni dato de esta computadora.</p>
<p>Si crees que es un error, comunícate con el administrador y dale este código:</p>
<p><code>{html.escape(id_copia())}</code></p>
<p>El programa se cerrará en <b id="seg">{SEGUNDOS_ANTES_DE_CERRAR}</b> segundos.</p>
<button onclick="pywebview.api.cerrar()">Cerrar ahora</button>
</div>
<script>
  let s = {SEGUNDOS_ANTES_DE_CERRAR};
  setInterval(() => {{ if (s > 0) document.getElementById("seg").textContent = --s; }}, 1000);
</script></body></html>"""


def cerrar_en_segundos():
    from app.licencia import SEGUNDOS_ANTES_DE_CERRAR

    threading.Timer(SEGUNDOS_ANTES_DE_CERRAR, lambda: os._exit(0)).start()


# ------------------------------------------------------------------ Arranque
def arrancar_aplicacion(al_desactivar=None):
    """Conecta con la base, arranca el servidor interno y devuelve la dirección local."""
    from app.arranque import iniciar_servidor_en_segundo_plano, preparar, puerto_libre

    preparar(al_desactivar=al_desactivar)
    puerto = puerto_libre(cfg.PUERTO_APP)
    iniciar_servidor_en_segundo_plano(puerto)
    estado["url"] = f"http://127.0.0.1:{puerto}"
    log.info("Aplicación lista en %s", estado["url"])
    return estado["url"]


def modo_ventana(webview):
    from webview.menu import Menu, MenuAction, MenuSeparator

    webview.settings["ALLOW_DOWNLOADS"] = True          # reportes PDF y CSV
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True

    def abrir_en_navegador():
        if estado["url"]:
            webbrowser.open(estado["url"].replace("127.0.0.1", "localhost"))

    menu = [
        Menu("Opciones", [
            MenuAction("Abrir también en el navegador", abrir_en_navegador),
            MenuSeparator(),
            MenuAction("Editar conexion.ini", Api().abrir_conexion),
            MenuAction("Abrir la carpeta del programa", Api().abrir_carpeta),
        ])
    ]
    ventana = webview.create_window(TITULO, html=PANTALLA_CARGA, js_api=Api(), width=1280, height=820,
                                    min_size=(900, 600), menu=menu, text_select=True)
    estado["ventana"] = ventana

    def desactivada(mensaje):
        ventana.load_html(pantalla_desactivada(mensaje))

    def al_iniciar():
        from app.licencia import CopiaDesactivada

        try:
            # «?origen=escritorio»: la bitácora anota que se usó la ventana del .exe
            ventana.load_url(arrancar_aplicacion(desactivada) + "/?origen=escritorio")
        except CopiaDesactivada as e:
            desactivada(str(e))
            cerrar_en_segundos()
        except Exception as e:  # sin conexión, contraseña incorrecta, etc.
            log.exception("No se pudo iniciar")
            ventana.load_html(pantalla_error(str(e)))

    webview.start(al_iniciar)


def modo_navegador_con_aviso():
    """Respaldo si la ventana integrada no está disponible: abre el navegador y muestra un aviso."""
    import tkinter as tk
    from tkinter import messagebox

    raiz = tk.Tk()
    raiz.title(TITULO)
    raiz.geometry("460x170")
    try:
        raiz.iconbitmap(str(_RAIZ / "recursos" / "icono.ico"))
    except Exception:  # noqa: BLE001  sin ícono no pasa nada
        pass
    from app.licencia import CopiaDesactivada, id_copia

    def desactivada(mensaje):
        raiz.after(0, lambda: messagebox.showerror(TITULO, f"{mensaje}\n\nEsta copia fue desactivada por el "
                                                           f"administrador. Código: {id_copia()}"))

    try:
        url = arrancar_aplicacion(desactivada).replace("127.0.0.1", "localhost")
    except CopiaDesactivada as e:
        messagebox.showerror(TITULO, f"{e}\n\nEsta copia fue desactivada por el administrador. "
                                     f"No se borró nada de esta computadora.\nCódigo: {id_copia()}")
        return
    except Exception as e:
        messagebox.showerror(TITULO, f"No se pudo conectar con la base de datos.\n\n{e}\n\n"
                                     f"Revisa {cfg.ARCHIVO_CONEXION} y vuelve a abrir el programa.")
        asegurar_conexion_ini()
        abrir_archivo(cfg.ARCHIVO_CONEXION)
        return
    webbrowser.open(url)
    tk.Label(raiz, text=f"La aplicación está abierta en tu navegador:\n{url}\n\n"
                        "Si cierras esta ventana, la aplicación se detiene.", justify="center").pack(expand=True)
    tk.Button(raiz, text="Abrir de nuevo en el navegador", command=lambda: webbrowser.open(url)).pack(pady=10)
    raiz.mainloop()


def verificar():
    """Prueba rápida del .exe (la usa GitHub al generarlo): revisa que todo venga empaquetado."""
    import app
    from app.bd import CARPETA_SQL

    faltan = [p for p in ("01_estructura.sql", "02_datos_prueba.sql") if not (CARPETA_SQL / p).exists()]
    aplicacion = app.crear_app()
    plantillas = aplicacion.jinja_env.list_templates()
    if "login.html" not in plantillas:
        faltan.append("plantillas")
    if not (Path(aplicacion.static_folder) / "js" / "chart.umd.js").exists():
        faltan.append("archivos estáticos")
    if not (_RAIZ / "conexion.ejemplo.ini").exists():
        faltan.append("conexion.ejemplo.ini")
    import webview  # noqa: F401  la ventana debe estar incluida
    if "--con-base" in sys.argv:  # además prueba la conexión real con conexion.ini
        from app.bd import preparar_base
        try:
            preparar_base()
        except Exception as e:  # noqa: BLE001
            faltan.append(f"conexión: {e}")
    resultado = "OK" if not faltan else "FALTAN: " + ", ".join(faltan)
    (cfg.CARPETA_BASE / "verificacion.txt").write_text(resultado, encoding="utf-8")
    return 0 if not faltan else 1


def mudar_base():
    """CeroMerma.exe --mudar-base: copia todo de la base actual a la de [base_nueva] (app/mudanza.py)."""
    import queue
    import tkinter as tk
    from tkinter import messagebox

    from app import mudanza

    raiz = tk.Tk()
    raiz.title(TITULO + " · Mudar la base de datos")
    raiz.geometry("620x320")
    try:
        raiz.iconbitmap(str(_RAIZ / "recursos" / "icono.ico"))
    except Exception:  # noqa: BLE001
        pass
    raiz.withdraw()
    nueva = mudanza._leer("base_nueva")
    if not nueva:
        messagebox.showerror(TITULO, "Primero agrega en conexion.ini la sección [base_nueva] con los datos de TiDB.\n\n"
                                     "Los pasos están en LEEME.txt (sección «Mudar la base a TiDB»).")
        raiz.destroy()
        return 1
    if not messagebox.askyesno(TITULO, f"Se copiarán TODOS los datos de la base actual ({cfg.DB_HOST}) a la base nueva "
                                       f"({nueva['servidor']}).\n\nLo que ya exista en la base nueva se reemplazará. "
                                       "La base actual no se modifica.\n\nCierra el programa en las demás computadoras "
                                       "antes de continuar. ¿Continuar?"):
        raiz.destroy()
        return 1
    raiz.deiconify()
    texto = tk.Text(raiz, height=14, wrap="word", font=("Segoe UI", 10))
    texto.pack(fill="both", expand=True, padx=12, pady=12)
    avances = queue.Queue()
    resultado = {}

    def trabajar():
        try:
            mudanza.mudar(avances.put)
            resultado["ok"] = True
        except Exception as e:  # noqa: BLE001
            log.exception("Falló la mudanza")
            resultado["error"] = str(e)

    hilo = threading.Thread(target=trabajar, daemon=True)
    hilo.start()

    def revisar():
        while not avances.empty():
            texto.insert("end", avances.get() + "\n")
            texto.see("end")
        if hilo.is_alive():
            raiz.after(300, revisar)
        elif "error" in resultado:
            messagebox.showerror(TITULO, "No se completó la mudanza:\n\n" + resultado["error"])
        else:
            messagebox.showinfo(TITULO, "¡Listo! Los datos ya están en la base nueva y conexion.ini ya apunta a ella.\n\n"
                                        "Copia este conexion.ini a las demás computadoras y abre el programa normalmente.")
            raiz.destroy()

    raiz.after(300, revisar)
    raiz.mainloop()
    return 0 if resultado.get("ok") else 1


def main():
    configurar_registro()
    if "--verificar" in sys.argv:
        sys.exit(verificar())
    if "--mudar-base" in sys.argv:
        sys.exit(mudar_base())
    asegurar_conexion_ini()
    try:
        import webview
    except Exception as e:  # noqa: BLE001
        log.warning("Ventana integrada no disponible (%s); se usará el navegador", e)
        modo_navegador_con_aviso()
    else:
        try:
            modo_ventana(webview)
        except Exception as e:  # por ejemplo, Windows sin el componente WebView2
            log.exception("Falló la ventana integrada: %s", e)
            if estado["url"] is None:
                modo_navegador_con_aviso()
    os._exit(0)  # cierra también el servidor interno y los procesos automáticos


if __name__ == "__main__":
    main()
