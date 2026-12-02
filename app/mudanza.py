"""Mudanza de la base de datos: copia TODO de la base actual a una base nueva.

Se pensó para pasar de Aiven (MySQL de prueba, con créditos que se acaban) a TiDB Cloud
Starter (gratis y sin fecha de vencimiento), pero sirve entre cualquier par de bases
MySQL, MariaDB o TiDB.

Cómo se usa (los pasos completos están en el README, sección «Mudar la base a TiDB»):
1. En conexion.ini, la sección [base_datos] tiene la base actual (Aiven) y la sección
   [base_nueva] los datos de TiDB.
2. Se ejecuta «GestorInventarios.exe --mudar-base» (o mudar_base.bat), o bien
   «python -m app.mudanza» desde la carpeta del proyecto.
3. Al terminar sin errores, conexion.ini queda apuntando a TiDB; los datos de Aiven se
   guardan en [base_anterior] y se deja una copia del archivo en conexion.ini.respaldo.

La base actual NUNCA se modifica: solo se lee.
"""
import shutil
import ssl
from pathlib import Path

import pymysql
from pymysql.constants import CLIENT

import configuracion as cfg

CLAVES = ("servidor", "puerto", "usuario", "contrasena", "nombre_base", "ssl", "certificado_ca")
POR_LOTE = 1000  # filas por inserción


class ErrorMudanza(Exception):
    """Error con un mensaje claro para la persona que hace la mudanza."""


def _leer(seccion):
    if not cfg._ini.has_section(seccion):
        return None
    datos = {k: cfg._ini.get(seccion, k, fallback="").strip() for k in CLAVES}
    return datos if datos["servidor"] else None


def _ssl(datos):
    if not cfg._si(datos.get("ssl", "no")):
        return None
    if datos.get("certificado_ca"):
        return {"ca": str((cfg.CARPETA_BASE / datos["certificado_ca"]).resolve())}
    contexto = ssl.create_default_context()
    contexto.check_hostname = False
    contexto.verify_mode = ssl.CERT_NONE
    return contexto


def _conectar(datos, con_base=True, lectura_continua=False):
    return pymysql.connect(
        host=datos["servidor"], port=int(datos["puerto"] or 3306), user=datos["usuario"],
        password=datos["contrasena"], database=datos["nombre_base"] if con_base else None,
        charset="utf8mb4", autocommit=True, connect_timeout=20, ssl=_ssl(datos),
        init_command=f"SET time_zone = '{cfg.ZONA_HORARIA}'",  # mismas horas en las dos bases
        cursorclass=pymysql.cursors.SSCursor if lectura_continua else pymysql.cursors.Cursor,
        client_flag=CLIENT.MULTI_STATEMENTS,
    )


def _probar(nombre, datos, con_base):
    try:
        cx = _conectar(datos, con_base=con_base)
    except pymysql.MySQLError as e:
        raise ErrorMudanza(
            f"No se pudo conectar con la {nombre} ({datos['servidor']}:{datos['puerto']}, usuario "
            f"'{datos['usuario']}'). Revisa servidor, puerto, usuario, contraseña y ssl. Detalle: {e.args[-1]}") from e
    return cx


def _columnas(c, base, tabla):
    """Columnas normales (sin las calculadas, que la base llena sola)."""
    c.execute("SELECT column_name, extra FROM information_schema.columns WHERE table_schema = %s AND table_name = %s "
              "ORDER BY ordinal_position", (base, tabla))
    # Ojo: MySQL 8 y TiDB marcan con DEFAULT_GENERATED las fechas con valor por defecto; esas sí se copian.
    return [f[0] for f in c.fetchall() if not any(x in (f[1] or "").upper() for x in ("VIRTUAL GENERATED", "STORED GENERATED"))]


def _tablas(c, base):
    c.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = %s AND table_type = 'BASE TABLE'",
              (base,))
    return {f[0] for f in c.fetchall()}


def _crear_estructura(destino):
    """Crea en la base nueva las tablas de la versión actual de la aplicación (vacías al final)."""
    from .bd import ejecutar_script, migrar_estructura
    guardado = {k: getattr(cfg, k) for k in ("DB_HOST", "DB_PORT", "DB_USUARIO", "DB_CONTRASENA", "DB_NOMBRE",
                                              "DB_SSL", "DB_CERTIFICADO")}
    try:
        cfg.DB_HOST, cfg.DB_PORT = destino["servidor"], int(destino["puerto"] or 3306)
        cfg.DB_USUARIO, cfg.DB_CONTRASENA, cfg.DB_NOMBRE = destino["usuario"], destino["contrasena"], destino["nombre_base"]
        cfg.DB_SSL = cfg._si(destino["ssl"])
        cfg.DB_CERTIFICADO = str((cfg.CARPETA_BASE / destino["certificado_ca"]).resolve()) if destino["certificado_ca"] else ""
        ejecutar_script("01_estructura.sql")
        migrar_estructura()
    finally:
        for k, v in guardado.items():
            setattr(cfg, k, v)


def _actualizar_conexion_ini(origen, destino):
    """[base_datos] pasa a tener la base nueva y la anterior queda guardada en [base_anterior]."""
    archivo = cfg.ARCHIVO_CONEXION
    respaldo = archivo.with_name("conexion.ini.respaldo")
    shutil.copyfile(archivo, respaldo)
    salida, seccion, vistas = [], None, {"base_datos": set(), "base_anterior": set()}
    for linea in archivo.read_text(encoding="utf-8-sig").splitlines():
        limpia = linea.strip()
        if limpia.startswith("[") and limpia.endswith("]"):
            seccion = limpia[1:-1].strip().lower()
            if seccion in ("base_nueva", "base_anterior"):
                seccion = "base_anterior"
                linea = "[base_anterior]"
        elif seccion in ("base_datos", "base_anterior") and "=" in limpia and not limpia.startswith((";", "#")):
            clave = limpia.split("=", 1)[0].strip().lower()
            if clave in CLAVES:
                valores = destino if seccion == "base_datos" else origen
                linea = f"{clave:<11} = {valores[clave]}"
                vistas[seccion].add(clave)
        salida.append(linea)
    texto = "\n".join(salida) + "\n"
    # Si [base_nueva] no traía todas las claves, se completan al final de [base_anterior]
    faltan = [k for k in CLAVES if k not in vistas["base_anterior"]]
    if faltan and "[base_anterior]" in texto:
        texto = texto.replace("[base_anterior]", "[base_anterior]\n" + "\n".join(
            f"{k:<11} = {origen[k]}" for k in faltan), 1)
    archivo.write_text(texto, encoding="utf-8")
    return respaldo


def mudar(informar=print):
    """Hace la mudanza completa. `informar(texto)` recibe los avances. Devuelve un resumen."""
    if cfg.ERROR_CONEXION_INI:
        raise ErrorMudanza(cfg.ERROR_CONEXION_INI)
    if not Path(cfg.ARCHIVO_CONEXION).exists():
        raise ErrorMudanza(f"No se encontró {cfg.ARCHIVO_CONEXION}.")
    origen, destino = _leer("base_datos"), _leer("base_nueva")
    if not origen:
        raise ErrorMudanza("conexion.ini no tiene la sección [base_datos] con la base actual.")
    if not destino:
        raise ErrorMudanza("Falta la sección [base_nueva] en conexion.ini con los datos de TiDB "
                           "(servidor, puerto, usuario, contrasena, nombre_base y ssl = si).")
    if (origen["servidor"], origen["puerto"], origen["nombre_base"]) == \
            (destino["servidor"], destino["puerto"], destino["nombre_base"]):
        raise ErrorMudanza("La base nueva es la misma que la actual. Revisa [base_nueva] en conexion.ini.")

    informar(f"Conectando con la base actual ({origen['servidor']})…")
    cx_o = _probar("base actual", origen, con_base=True)
    with cx_o.cursor() as c:
        tablas_o = _tablas(c, origen["nombre_base"])
    if "usuarios" not in tablas_o:
        raise ErrorMudanza(f"La base actual «{origen['nombre_base']}» no tiene las tablas del sistema.")

    informar(f"Conectando con la base nueva ({destino['servidor']})…")
    _probar("base nueva", destino, con_base=False).close()

    informar("Creando las tablas en la base nueva…")
    _crear_estructura(destino)

    cx_d = _conectar(destino)
    resumen = []
    with cx_d.cursor() as d:
        d.execute("SET FOREIGN_KEY_CHECKS = 0")
        tablas_d = _tablas(d, destino["nombre_base"])
        for tabla in sorted(tablas_d):
            d.execute(f"DELETE FROM `{tabla}`")  # la estructura nueva puede traer filas iniciales
        for tabla in sorted(tablas_o & tablas_d):
            with cx_o.cursor() as c:
                cols_o = set(_columnas(c, origen["nombre_base"], tabla))
            cols = [x for x in _columnas(d, destino["nombre_base"], tabla) if x in cols_o]
            lista = ", ".join(f"`{x}`" for x in cols)
            insertar = f"INSERT INTO `{tabla}` ({lista}) VALUES ({', '.join(['%s'] * len(cols))})"
            lector = _conectar(origen, lectura_continua=True)
            copiadas = 0
            try:
                with lector.cursor() as c:
                    c.execute(f"SELECT {lista} FROM `{tabla}`")
                    while True:
                        filas = c.fetchmany(POR_LOTE)
                        if not filas:
                            break
                        d.executemany(insertar, filas)
                        copiadas += len(filas)
                        if copiadas % (POR_LOTE * 5) == 0:
                            informar(f"Copiando {tabla}: {copiadas:,} filas…")
            finally:
                lector.close()
            with cx_o.cursor() as c:
                c.execute(f"SELECT COUNT(*) FROM `{tabla}`")
                en_origen = c.fetchone()[0]
            d.execute(f"SELECT COUNT(*) FROM `{tabla}`")
            en_destino = d.fetchone()[0]
            if en_destino != en_origen:
                raise ErrorMudanza(f"La tabla {tabla} quedó incompleta ({en_destino} de {en_origen} filas). "
                                   "Vuelve a intentarlo: la base actual no se modificó.")
            # El siguiente número automático debe quedar después del último copiado
            d.execute("SELECT column_name FROM information_schema.columns WHERE table_schema = %s AND "
                      "table_name = %s AND extra LIKE '%%auto_increment%%'", (destino["nombre_base"], tabla))
            auto = d.fetchone()
            if auto and en_destino:
                d.execute(f"SELECT MAX(`{auto[0]}`) FROM `{tabla}`")
                d.execute(f"ALTER TABLE `{tabla}` AUTO_INCREMENT = {int(d.fetchone()[0]) + 1}")
            resumen.append((tabla, en_destino))
            informar(f"✓ {tabla}: {en_destino:,} filas")
        d.execute("SET FOREIGN_KEY_CHECKS = 1")
    cx_d.close()
    cx_o.close()

    respaldo = _actualizar_conexion_ini(origen, destino)
    total = sum(n for _t, n in resumen)
    informar(f"Listo: {len(resumen)} tablas y {total:,} filas copiadas. conexion.ini ya apunta a la base nueva "
             f"(copia del archivo anterior en {respaldo.name}).")
    return resumen


if __name__ == "__main__":  # python -m app.mudanza
    import sys
    try:
        mudar()
    except ErrorMudanza as e:
        print("ERROR:", e)
        sys.exit(1)
