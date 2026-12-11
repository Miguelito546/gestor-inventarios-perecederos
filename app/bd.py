"""Acceso a la base de datos MariaDB (RI-005)."""
import logging
import ssl
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import pymysql
from pymysql.constants import CLIENT
from flask import g, has_request_context

import configuracion as cfg

# Dentro del .exe los archivos de datos están en la carpeta temporal de PyInstaller
_RAIZ = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
CARPETA_SQL = _RAIZ / "sql"
log = logging.getLogger("bd")


def _opciones_ssl():
    """Conexión cifrada para la base en la nube (Aiven la exige)."""
    if not cfg.DB_SSL:
        return None
    if cfg.DB_CERTIFICADO:
        return {"ca": cfg.DB_CERTIFICADO}          # cifrado y verificando la identidad del servidor
    contexto = ssl.create_default_context()
    contexto.check_hostname = False
    contexto.verify_mode = ssl.CERT_NONE           # cifrado, sin verificar el certificado
    return contexto


def conectar(con_base=True, multi=False):
    return pymysql.connect(
        host=cfg.DB_HOST,
        port=cfg.DB_PORT,
        user=cfg.DB_USUARIO,
        password=cfg.DB_CONTRASENA,
        database=cfg.DB_NOMBRE if con_base else None,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        autocommit=True,
        init_command=f"SET time_zone = '{cfg.ZONA_HORARIA}'",
        client_flag=CLIENT.MULTI_STATEMENTS if multi else 0,
        ssl=_opciones_ssl(),
        connect_timeout=15,
    )


class BD:
    """Envoltura pequeña sobre una conexión: q() lista, q1() un registro, ex() escritura."""

    def __init__(self):
        try:
            self.cx = conectar()
        except pymysql.OperationalError as e:
            # Un corte breve de red con la base en la nube: se reintenta una vez antes de fallar
            log.warning("Reintentando la conexión con la base: %s", e)
            time.sleep(1)
            self.cx = conectar()

    def q(self, sql, args=None):
        with self.cx.cursor() as c:
            c.execute(sql, args)
            return c.fetchall()

    def q1(self, sql, args=None):
        with self.cx.cursor() as c:
            c.execute(sql, args)
            return c.fetchone()

    def ex(self, sql, args=None):
        """Ejecuta una escritura y devuelve el id insertado (o filas afectadas si no hay id)."""
        if has_request_context() and g.get("prueba_permisos"):
            from .permisos import EscrituraEnPrueba
            raise EscrituraEnPrueba(sql.split()[0])  # «Validar permisos» nunca cambia datos
        with self.cx.cursor() as c:
            filas = c.execute(sql, args)
            return c.lastrowid or filas

    def ahora(self):
        return self.q1("SELECT NOW() AS n")["n"]

    @contextmanager
    def transaccion(self):
        self.cx.begin()
        try:
            yield self
            self.cx.commit()
        except Exception:
            self.cx.rollback()
            raise

    def cerrar(self):
        try:
            self.cx.close()
        except Exception:
            pass


def bd():
    """Conexión de la petición web actual."""
    if "bd" not in g:
        g.bd = BD()
    return g.bd


def cerrar_bd(_exc=None):
    conexion = g.pop("bd", None)
    if conexion:
        conexion.cerrar()


def origen_actual():
    """Desde dónde se hizo la operación: la ventana del .exe o un navegador."""
    try:
        from flask import has_request_context, session
        if not has_request_context():
            return None
        return "Escritorio" if session.get("origen") == "escritorio" else "Navegador"
    except Exception:  # noqa: BLE001
        return None


def auditar(base, id_usuario, tabla, operacion, detalles):
    """RNF-011: cada alta, modificación o eliminación queda con usuario, fecha, hora y origen."""
    base.ex(
        "INSERT INTO bitacora_auditoria (id_usuario, tabla_afectada, operacion, detalles, origen) VALUES (%s,%s,%s,%s,%s)",
        (id_usuario, tabla, operacion, detalles, origen_actual()),
    )


def base_existe():
    if cfg.ERROR_CONEXION_INI:
        raise ConnectionError(cfg.ERROR_CONEXION_INI + " Cada línea debe verse así: servidor = valor")
    try:
        cx = conectar(con_base=False)
    except pymysql.err.OperationalError as e:
        raise ConnectionError(
            f"No se pudo conectar a MariaDB en {cfg.DB_HOST}:{cfg.DB_PORT} con el usuario '{cfg.DB_USUARIO}'. "
            f"Revisa los datos de conexion.ini (servidor, puerto, usuario, contraseña y ssl) "
            f"y que haya internet o que MariaDB esté encendido. Detalle: {e.args[-1]}"
        ) from e
    with cx.cursor() as c:
        c.execute("SHOW DATABASES LIKE %s", (cfg.DB_NOMBRE,))
        existe = c.fetchone() is not None
        if existe:
            c.execute(f"SELECT COUNT(*) AS n FROM information_schema.tables WHERE table_schema = %s", (cfg.DB_NOMBRE,))
            existe = c.fetchone()["n"] >= 17
        if existe:  # si una carga anterior se interrumpió, las tablas existen pero vacías
            c.execute(f"SELECT COUNT(*) AS n FROM `{cfg.DB_NOMBRE}`.`usuarios`")
            existe = c.fetchone()["n"] > 0
    cx.close()
    return existe


def ejecutar_script(nombre):
    """Ejecuta un archivo .sql completo de la carpeta sql/."""
    texto = (CARPETA_SQL / nombre).read_text(encoding="utf-8")
    texto = texto.replace("`kfc_inventory_db`", f"`{cfg.DB_NOMBRE}`")
    cx = conectar(con_base=False, multi=True)
    with cx.cursor() as c:
        c.execute(texto)
        while c.nextset():
            pass
    cx.close()


def reiniciar_base():
    """Crea la base desde cero con la estructura y los datos ficticios de prueba."""
    ejecutar_script("01_estructura.sql")
    ejecutar_script("02_datos_prueba.sql")


# ---------------------------------------------------------------- Actualización de la estructura
TABLAS_EXTRA = """
CREATE TABLE IF NOT EXISTS `simulador_modos` (
    `id_equipo` INT PRIMARY KEY,
    `modo` VARCHAR(12) NOT NULL DEFAULT 'normal'
) ENGINE=InnoDB
"""

TABLA_PERMISOS = """
CREATE TABLE IF NOT EXISTS `permisos_rol` (
    `rol` ENUM('Empleado', 'Supervisor') NOT NULL,
    `permiso` VARCHAR(60) NOT NULL,
    `permitido` TINYINT(1) NOT NULL DEFAULT 0,
    `id_usuario_modifico` INT NULL,
    `fecha_modificacion` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`rol`, `permiso`)
) ENGINE=InnoDB
"""

TABLA_ACEPTACIONES = """
CREATE TABLE IF NOT EXISTS `aceptaciones_legales` (
    `id_aceptacion` INT AUTO_INCREMENT PRIMARY KEY,
    `id_usuario` INT NOT NULL,
    `version_terminos` VARCHAR(10) NOT NULL,
    `version_privacidad` VARCHAR(10) NOT NULL,
    `fecha_aceptacion` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    `origen` VARCHAR(20) NULL,
    UNIQUE KEY `uq_aceptacion` (`id_usuario`, `version_terminos`, `version_privacidad`),
    FOREIGN KEY (`id_usuario`) REFERENCES `usuarios`(`id_usuario`)
) ENGINE=InnoDB
"""

TIPOS_MOVIMIENTO = "ENUM('Consumo', 'Merma', 'Ajuste_Descuento', 'Donacion', 'Entrada', 'Ajuste', 'Cancelacion')"
TIPOS_ALERTA = "ENUM('Caducidad', 'Cadena_de_frio', 'Sin_senal', 'Prediccion_frio')"
OPERACIONES_BITACORA = "ENUM('INSERT', 'UPDATE', 'DELETE', 'LOGIN', 'LOGOUT', 'LOGIN_FALLIDO', 'BLOQUEO', 'DENEGADO')"


def _tipo_columna(c, tabla, columna):
    c.execute("SELECT COLUMN_TYPE AS t FROM information_schema.columns "
              "WHERE table_schema = DATABASE() AND table_name = %s AND column_name = %s", (tabla, columna))
    fila = c.fetchone()
    return fila["t"] if fila else None


def migrar_estructura():
    """Lleva una base creada con una versión anterior a la estructura actual (versión 4).

    Solo agrega lo que falta: no borra ni cambia datos existentes, y se puede ejecutar
    las veces que sea (cada copia de la aplicación lo revisa al arrancar). Funciona igual
    en MariaDB, MySQL 8 (Aiven) y TiDB, que no aceptan todos "ADD COLUMN IF NOT EXISTS".
    """
    cx = conectar()
    with cx.cursor() as c:
        c.execute(TABLAS_EXTRA)
        c.execute(TABLA_PERMISOS)
        c.execute(TABLA_ACEPTACIONES)
        from .licencia import crear_tablas as tablas_licencias  # [v6] interruptor remoto de copias
        tablas_licencias(c)
        if _tipo_columna(c, "usuarios", "intentos_fallidos") is None:
            c.execute("ALTER TABLE usuarios ADD COLUMN intentos_fallidos INT NOT NULL DEFAULT 0")
        if _tipo_columna(c, "usuarios", "bloqueado_hasta") is None:
            c.execute("ALTER TABLE usuarios ADD COLUMN bloqueado_hasta DATETIME NULL")
        tipo = _tipo_columna(c, "movimientos_inventario", "tipo_movimiento") or ""
        if "Cancelacion" not in tipo:
            c.execute(f"ALTER TABLE movimientos_inventario MODIFY tipo_movimiento {TIPOS_MOVIMIENTO} NOT NULL")
        if _tipo_columna(c, "movimientos_inventario", "id_movimiento_origen") is None:
            c.execute("ALTER TABLE movimientos_inventario ADD COLUMN id_movimiento_origen INT NULL")
        operacion = _tipo_columna(c, "bitacora_auditoria", "operacion") or ""
        if "DENEGADO" not in operacion:
            c.execute(f"ALTER TABLE bitacora_auditoria MODIFY operacion {OPERACIONES_BITACORA} NOT NULL")
        if _tipo_columna(c, "bitacora_auditoria", "origen") is None:
            c.execute("ALTER TABLE bitacora_auditoria ADD COLUMN origen VARCHAR(20) NULL")
        if _tipo_columna(c, "lotes", "id_usuario_registro") is None:
            c.execute("ALTER TABLE lotes ADD COLUMN id_usuario_registro INT NULL")
            # Lotes que ya existían: el responsable es quien aparece en su primer cambio de estado.
            c.execute("UPDATE lotes l SET id_usuario_registro = (SELECT h.id_usuario FROM historial_estados_lote h "
                      "WHERE h.id_lote = l.id_lote AND h.estado_anterior IS NULL AND h.id_usuario IS NOT NULL "
                      "ORDER BY h.id_historial_estado LIMIT 1)")
            # Cada lote anterior recibe su movimiento de Entrada para que aparezca en el historial de movimientos.
            c.execute("SELECT id_usuario FROM usuarios WHERE rol = 'Administrador' ORDER BY id_usuario LIMIT 1")
            admin = (c.fetchone() or {}).get("id_usuario")
            if admin:
                c.execute("INSERT INTO movimientos_inventario (id_lote, id_usuario, tipo_movimiento, cantidad, motivo_merma, "
                          "sugerido_por_fefo, fecha_movimiento) SELECT l.id_lote, COALESCE(l.id_usuario_registro, %s), "
                          "'Entrada', l.cantidad_inicial, IF(l.id_usuario_registro IS NULL, "
                          "'Recepción del lote (registrada antes de la v4: sin responsable guardado)', 'Recepción del lote'), "
                          "0, l.fecha_recepcion FROM lotes l "
                          "WHERE NOT EXISTS (SELECT 1 FROM movimientos_inventario m WHERE m.id_lote = l.id_lote "
                          "AND m.tipo_movimiento = 'Entrada')", (admin,))
            log.info("Estructura actualizada a la versión 4 (permisos por rol y responsable de cada movimiento)")
        # [v5] Aviso preventivo de falla de frío generado por la IA (app/ia.py)
        if "Prediccion_frio" not in (_tipo_columna(c, "alertas", "tipo_alerta") or ""):
            c.execute(f"ALTER TABLE alertas MODIFY tipo_alerta {TIPOS_ALERTA} NOT NULL")
        # [v5] "Universidad" se confundía con "Ciudad Industrial": la sucursal 8 pasa a ser
        # "Cárdenas". Se cambia solo el nombre y la dirección (mismo id), así que
        # usuarios, equipos, lotes y alertas que la usen siguen apuntando a ella.
        c.execute("UPDATE sucursales SET nombre = 'KFC Sucursal Cárdenas', "
                  "direccion = 'Cárdenas, Tabasco' "
                  "WHERE nombre IN ('KFC Sucursal Universidad', 'KFC Sucursal Las Américas') "
                  "AND NOT EXISTS (SELECT 1 FROM (SELECT nombre FROM sucursales) t "
                  "WHERE t.nombre = 'KFC Sucursal Cárdenas')")
    cx.close()


# Nombre anterior, por compatibilidad
asegurar_tablas_extra = migrar_estructura


def preparar_base(reiniciar=False):
    """Crea la base con los datos de prueba SOLO si todavía no existe (o si se pide reiniciar).

    Un candado en el servidor evita que dos computadoras la creen al mismo tiempo.
    Devuelve True si se crearon o recargaron los datos.
    """
    base_existe()  # lanza ConnectionError con un mensaje claro si no hay conexión
    cx = conectar(con_base=False)
    nombre = f"gestor_preparar_{cfg.DB_NOMBRE}"[:64]
    try:
        with cx.cursor() as c:
            c.execute("SELECT GET_LOCK(%s, 120) AS ok", (nombre,))
        creada = False
        if reiniciar or not base_existe():
            reiniciar_base()
            creada = True
        migrar_estructura()
        return creada
    finally:
        try:
            with cx.cursor() as c:
                c.execute("SELECT RELEASE_LOCK(%s)", (nombre,))
        finally:
            cx.close()


class Turno:
    """Candado con nombre en el servidor (GET_LOCK) para que una tarea corra en UNA sola copia.

    La copia que lo obtiene lo conserva mientras su conexión siga abierta. Si esa copia se
    cierra o pierde la conexión, el servidor libera el candado y otra copia toma el turno.
    """

    def __init__(self, tarea):
        self.nombre = f"gestor_{tarea}_{cfg.DB_NOMBRE}"[:64]
        self.cx = None
        self.sin_candados = False

    def tengo_turno(self):
        if self.sin_candados:
            return True
        try:
            if self.cx is None:
                self.cx = conectar(con_base=False)
        except Exception:
            self.soltar()
            return False  # sin conexión: se reintenta en la siguiente vuelta
        try:
            with self.cx.cursor() as c:
                c.execute("SELECT IS_USED_LOCK(%s) = CONNECTION_ID() AS mio", (self.nombre,))
                if (c.fetchone() or {}).get("mio") == 1:
                    return True
                c.execute("SELECT GET_LOCK(%s, 0) AS ok", (self.nombre,))
                return (c.fetchone() or {}).get("ok") == 1
        except pymysql.MySQLError as e:
            self.soltar()
            if e.args and isinstance(e.args[0], int) and not 2000 <= e.args[0] < 3000:
                # El servidor respondió, pero no admite GET_LOCK: esta copia lo ejecuta siempre
                log.warning("El servidor no admite candados (GET_LOCK): %s", e)
                self.sin_candados = True
                return True
            return False  # se perdió la conexión: se reintenta en la siguiente vuelta
        except Exception:
            self.soltar()
            return False

    def soltar(self):
        if self.cx is not None:
            try:
                self.cx.close()
            except Exception:
                pass
        self.cx = None

    @staticmethod
    def alguien_lo_tiene(base, tarea):
        nombre = f"gestor_{tarea}_{cfg.DB_NOMBRE}"[:64]
        try:
            return base.q1("SELECT IS_USED_LOCK(%s) AS id", (nombre,))["id"] is not None
        except pymysql.MySQLError:
            return True  # el servidor no admite candados; el simulador corre en cada copia
