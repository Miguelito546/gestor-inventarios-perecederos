"""Permisos por rol: qué puede hacer cada tipo de usuario (RF-017, RNF-003).

El Administrador siempre tiene todos los permisos. Para Empleado y Supervisor, cada
acción tiene un valor por defecto (abajo) que el Administrador puede cambiar en
Administración › Permisos por rol; los cambios se guardan en la tabla permisos_rol.

Uso en el código:
    @requiere_permiso("lote.registrar")        en una vista
    exigir("movimiento.merma")                 dentro de una vista
    {% if puede('movimiento.ajuste') %}        en una plantilla
"""
from functools import wraps

from flask import flash, g, redirect, request, url_for

from .bd import auditar, bd

ROLES_CONFIGURABLES = ("Empleado", "Supervisor")

# (clave, grupo, texto, ayuda, {rol: permitido por defecto})
CATALOGO = [
    ("inventario.ver", "Inventario", "Consultar inventario", "Ver lotes, existencias, caducidades y alertas",
     {"Empleado": True, "Supervisor": True}),
    ("lote.registrar", "Inventario", "Registrar entrada de producto", "Dar de alta un lote que acaba de llegar",
     {"Empleado": True, "Supervisor": True}),
    ("movimiento.consumo", "Inventario", "Registrar salida (consumo)", "Producto usado en cocina",
     {"Empleado": True, "Supervisor": True}),
    ("movimiento.merma", "Inventario", "Registrar merma", "Pérdida de producto, con motivo obligatorio",
     {"Empleado": True, "Supervisor": True}),
    ("movimientos.ver_todos", "Inventario", "Ver movimientos de otras personas",
     "Si está apagado, cada quien ve solo los movimientos que registró",
     {"Empleado": False, "Supervisor": True}),
    ("movimiento.ajuste", "Control", "Ajuste por conteo físico", "Corregir la existencia con lo que se contó",
     {"Empleado": False, "Supervisor": True}),
    ("movimiento.cancelar", "Control", "Cancelar un movimiento", "Crea el movimiento inverso con un motivo; nunca borra",
     {"Empleado": False, "Supervisor": True}),
    ("alertas.gestionar", "Control", "Reconocer, atender y cerrar alertas", "Incluye liberar o dar de baja lotes retenidos",
     {"Empleado": False, "Supervisor": True}),
    ("aprovechamiento.autorizar", "Supervisión", "Autorizar descuentos y donaciones", "RF-014 y RF-015",
     {"Empleado": False, "Supervisor": True}),
    ("trazabilidad.ver", "Supervisión", "Consultar trazabilidad", "Buscar lotes y productos afectados",
     {"Empleado": False, "Supervisor": True}),
    ("ia.prediccion", "Supervisión", "Ver predicción de consumo", "Consumo esperado, merma esperada y pedido sugerido",
     {"Empleado": False, "Supervisor": True}),
    ("reportes.generar", "Supervisión", "Generar reportes", "PDF y CSV",
     {"Empleado": False, "Supervisor": True}),
    ("catalogos.editar", "Supervisión", "Editar catálogos", "Insumos, proveedores y bancos de alimentos",
     {"Empleado": False, "Supervisor": True}),
    ("simulador.usar", "Supervisión", "Usar el simulador IoT", "Simular fallas y cortes de señal",
     {"Empleado": False, "Supervisor": True}),
]
# Acciones que solo puede hacer el Administrador (no se pueden delegar, para que nadie
# se dé permisos a sí mismo).
SOLO_ADMIN = [
    ("admin.usuarios", "Administración", "Usuarios y sucursales", "Altas, bajas, contraseñas, equipos y umbrales"),
    ("admin.permisos", "Administración", "Cambiar permisos por rol", "Esta configuración"),
    ("admin.bitacora", "Administración", "Ver la bitácora completa", "Quién hizo qué, cuándo y desde dónde"),
]
POR_CLAVE = {c[0]: c for c in CATALOGO}
TEXTO = {c[0]: c[2] for c in CATALOGO + SOLO_ADMIN}


class PermisoDenegado(Exception):
    def __init__(self, clave):
        super().__init__(clave)
        self.clave = clave


class PruebaSuperada(Exception):
    """En «Validar permisos»: la acción sí estaba permitida (no se ejecuta nada)."""


class EscrituraEnPrueba(Exception):
    """Red de seguridad: en «Validar permisos» nunca se escribe en la base."""


def tabla_permisos(base=None):
    """{(rol, clave): permitido} con lo guardado en la base y los valores por defecto."""
    valores = {}
    for clave, *_resto, defecto in CATALOGO:
        for rol in ROLES_CONFIGURABLES:
            valores[(rol, clave)] = defecto[rol]
    try:
        for fila in (base or bd()).q("SELECT rol, permiso, permitido FROM permisos_rol"):
            if (fila["rol"], fila["permiso"]) in valores:
                valores[(fila["rol"], fila["permiso"])] = bool(fila["permitido"])
    except Exception:  # noqa: BLE001  base anterior sin la tabla: se usan los valores por defecto
        pass
    return valores


def puede(clave, rol=None):
    """¿El rol (por defecto, el del usuario con sesión) puede hacer esta acción?"""
    if rol is None:
        u = g.get("usuario")
        if not u:
            return False
        rol = u["rol"]
    if rol == "Administrador":
        return True
    if clave.startswith("admin."):
        return False
    if "permisos" not in g:
        g.permisos = tabla_permisos()
    return g.permisos.get((rol, clave), False)


def exigir(clave):
    """Detiene la operación si el rol no tiene el permiso.

    En «Validar permisos» (modo prueba) también la detiene cuando sí lo tiene, justo al
    llegar al permiso que se está probando, para no ejecutar nada.
    """
    if not puede(clave):
        raise PermisoDenegado(clave)
    if g.get("prueba_permisos") and g.get("prueba_clave") == clave:
        raise PruebaSuperada()


def requiere_permiso(clave):
    def decorador(vista):
        @wraps(vista)
        def envoltura(*a, **k):
            if not g.get("usuario"):
                return redirect(url_for("auth.login", siguiente=request.path))
            exigir(clave)
            return vista(*a, **k)

        return envoltura

    return decorador


def respuesta_denegado(error):
    """Aviso claro y registro en la bitácora cuando alguien intenta algo que su rol no permite."""
    if g.get("prueba_permisos"):
        return "", 403
    u = g.get("usuario")
    texto = TEXTO.get(error.clave, error.clave)
    if u:
        try:
            auditar(bd(), u["id_usuario"], "permisos", "DENEGADO", f"Intentó: {texto} ({request.path})")
        except Exception:  # noqa: BLE001  la bitácora no debe impedir mostrar el aviso
            pass
    flash(f"Tu rol ({u['rol'] if u else 'sin sesión'}) no tiene permiso para «{texto}». "
          "Si lo necesitas, pídeselo al administrador.", "error")
    destino = request.referrer if request.referrer and request.referrer.startswith(request.host_url) else None
    if not destino or destino.split("?")[0] == request.url.split("?")[0]:
        destino = url_for("panel.inicio")
    return redirect(destino)


def guardar(base, valores, id_usuario):
    """Guarda la matriz {(rol, clave): bool}. Devuelve la lista de cambios en texto."""
    actuales = tabla_permisos(base)
    cambios = []
    for (rol, clave), permitido in valores.items():
        if rol not in ROLES_CONFIGURABLES or clave not in POR_CLAVE:
            continue
        base.ex("INSERT INTO permisos_rol (rol, permiso, permitido, id_usuario_modifico) VALUES (%s,%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE permitido = VALUES(permitido), id_usuario_modifico = VALUES(id_usuario_modifico)",
                (rol, clave, int(permitido), id_usuario))
        if actuales.get((rol, clave)) != permitido:
            cambios.append(f"{rol}: «{TEXTO[clave]}» {'permitido' if permitido else 'bloqueado'}")
    return cambios
