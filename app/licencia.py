"""Interruptor remoto: permite apagar a distancia las copias de CeroMerma que ya se repartieron.

Cada computadora que abre la aplicación queda anotada en la tabla «licencias» de la base
compartida, con un identificador propio. Al abrir, y después cada minuto, la aplicación
revisa si su copia sigue activa. Si el Administrador la desactiva (en Administración ›
Copias de la aplicación, o con SQL en TiDB), la aplicación muestra
«Esta versión ya no está disponible» y se cierra.

No borra nada: ni archivos ni datos de la computadora. Basta con volver a activarla para
que funcione otra vez.

SQL útil en la consola de TiDB:
    -- Ver las copias
    SELECT id_copia, equipo, usuario_windows, activa, ultima_vez FROM licencias;
    -- Apagar una copia / encenderla
    UPDATE licencias SET activa = 0 WHERE id_copia = 'XXXX-XXXX-XXXX-XXXX';
    UPDATE licencias SET activa = 1 WHERE id_copia = 'XXXX-XXXX-XXXX-XXXX';
    -- Apagar todas / encender todas
    UPDATE licencias SET activa = 0;
    UPDATE licencias SET activa = 1;
    -- Que las computadoras que la abran por primera vez entren apagadas (1 = encendidas)
    UPDATE licencias_ajustes SET valor = '0' WHERE clave = 'nuevas_activas';
"""
import getpass
import hashlib
import logging
import os
import platform
import threading
import time
import uuid

log = logging.getLogger("licencia")

VERSION_APP = "1.1"
INTERVALO_SEG = 60                 # cada cuánto se revisa mientras la aplicación está abierta
SEGUNDOS_ANTES_DE_CERRAR = 15      # tiempo que se ve el aviso antes de cerrar
MENSAJE_POR_DEFECTO = "Esta versión ya no está disponible."

TABLA_LICENCIAS = """
CREATE TABLE IF NOT EXISTS `licencias` (
    `id_copia` VARCHAR(32) PRIMARY KEY,
    `equipo` VARCHAR(120) NULL,
    `usuario_windows` VARCHAR(120) NULL,
    `version_app` VARCHAR(20) NULL,
    `activa` TINYINT(1) NOT NULL DEFAULT 1,
    `nota` VARCHAR(200) NULL,
    `primera_vez` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    `ultima_vez` DATETIME NULL,
    `fecha_cambio` DATETIME NULL
) ENGINE=InnoDB
"""

TABLA_AJUSTES = """
CREATE TABLE IF NOT EXISTS `licencias_ajustes` (
    `clave` VARCHAR(40) PRIMARY KEY,
    `valor` VARCHAR(255) NOT NULL
) ENGINE=InnoDB
"""


class CopiaDesactivada(Exception):
    """Esta copia fue desactivada desde la base: la aplicación no debe abrirse."""


# Estado de esta copia mientras corre la aplicación
estado = {"bloqueada": False, "mensaje": MENSAJE_POR_DEFECTO}
_vigilando = threading.Event()


# ---------------------------------------------------------------- Identidad de la computadora
def _guid_windows():
    """MachineGuid: lo crea Windows al instalarse y no cambia aunque se reinstale CeroMerma."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                            winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)) as k:
            return winreg.QueryValueEx(k, "MachineGuid")[0]
    except Exception:  # noqa: BLE001  no es Windows o no se pudo leer
        return None


def _id_maquina_otros():
    for ruta in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        try:
            with open(ruta, encoding="ascii") as f:
                texto = f.read().strip()
                if texto:
                    return texto
        except OSError:
            continue
    return f"{uuid.getnode():x}"


def id_copia():
    """Identificador de esta computadora, por ejemplo «4F2A-9C1B-77D0-E3A5».

    Se calcula siempre igual en la misma computadora, así que borrar o volver a copiar
    CeroMerma.exe no da una copia «nueva» que escape del interruptor.
    """
    if os.environ.get("CEROMERMA_ID_COPIA"):  # solo para pruebas
        return os.environ["CEROMERMA_ID_COPIA"]
    base = _guid_windows() or _id_maquina_otros()
    huella = hashlib.sha256(f"ceromerma:{base}".encode()).hexdigest()[:16].upper()
    return "-".join(huella[i:i + 4] for i in range(0, 16, 4))


def nombre_equipo():
    return (os.environ.get("COMPUTERNAME") or platform.node() or "desconocido")[:120]


def usuario_windows():
    try:
        return getpass.getuser()[:120]
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- Consulta a la base
def crear_tablas(c):
    """Lo llama migrar_estructura(): agrega las tablas si faltan (no borra nada)."""
    c.execute(TABLA_LICENCIAS)
    c.execute(TABLA_AJUSTES)
    c.execute("INSERT IGNORE INTO licencias_ajustes (clave, valor) VALUES ('nuevas_activas', '1'), (%s, %s)",
              ("mensaje", MENSAJE_POR_DEFECTO))


def ajustes(c):
    c.execute("SELECT clave, valor FROM licencias_ajustes")
    return {f["clave"]: f["valor"] for f in c.fetchall()}


def consultar():
    """Anota que esta copia está abierta y devuelve (activa, mensaje).

    Una copia que nunca se había abierto se agrega activa o desactivada según el
    ajuste «nuevas_activas». Si no hay conexión, lanza la excepción de la base.
    """
    from .bd import conectar

    cx = conectar()
    try:
        with cx.cursor() as c:
            datos = ajustes(c)
            nuevas = 0 if datos.get("nuevas_activas", "1") == "0" else 1
            c.execute(
                "INSERT INTO licencias (id_copia, equipo, usuario_windows, version_app, activa, ultima_vez) "
                "VALUES (%s, %s, %s, %s, %s, NOW()) ON DUPLICATE KEY UPDATE equipo = VALUES(equipo), "
                "usuario_windows = VALUES(usuario_windows), version_app = VALUES(version_app), ultima_vez = NOW()",
                (id_copia(), nombre_equipo(), usuario_windows(), VERSION_APP, nuevas),
            )
            c.execute("SELECT activa FROM licencias WHERE id_copia = %s", (id_copia(),))
            fila = c.fetchone()
        activa = bool(fila and fila["activa"])
        return activa, (datos.get("mensaje") or MENSAJE_POR_DEFECTO)
    finally:
        cx.close()


def revisar_al_abrir():
    """Al arrancar: lanza CopiaDesactivada si esta copia está apagada."""
    try:
        activa, mensaje = consultar()
    except Exception as e:  # noqa: BLE001  si esta consulta falla, la conexión ya se probó antes
        log.warning("No se pudo revisar la licencia al abrir: %s", e)
        return
    estado["mensaje"] = mensaje
    if not activa:
        estado["bloqueada"] = True
        log.warning("Esta copia (%s) está desactivada", id_copia())
        raise CopiaDesactivada(mensaje)
    log.info("Copia %s activa", id_copia())


def _cerrar_programa():
    time.sleep(SEGUNDOS_ANTES_DE_CERRAR)
    os._exit(0)


def vigilar(al_desactivar=None):
    """Revisa cada minuto. Si la copia se desactiva, avisa (al_desactivar) y cierra el programa.

    Un corte de internet no la bloquea: solo cuenta la respuesta de la base.
    """
    if _vigilando.is_set():
        return
    _vigilando.set()

    def ciclo():
        while True:
            time.sleep(INTERVALO_SEG)
            try:
                activa, mensaje = consultar()
            except Exception as e:  # noqa: BLE001
                log.info("Revisión de licencia pendiente (sin conexión): %s", e)
                continue
            estado["mensaje"] = mensaje
            if not activa:
                estado["bloqueada"] = True
                log.warning("Esta copia (%s) fue desactivada a distancia; se cerrará", id_copia())
                if al_desactivar:
                    try:
                        al_desactivar(mensaje)
                    except Exception:  # noqa: BLE001
                        log.exception("No se pudo mostrar el aviso de copia desactivada")
                _cerrar_programa()
                return

    threading.Thread(target=ciclo, name="licencia", daemon=True).start()
