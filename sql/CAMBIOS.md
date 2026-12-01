# Cambios a los scripts de base de datos (versión 2)

Los scripts originales de Alfredo Peralta (`GestionAlimentosKFC 1.sql`, `RegistrosKFC.sql` y `ConsultasKFC.sql`) se conservaron como base. La estructura de las 17 tablas es la misma; abajo están **todos** los cambios para que el equipo los revise.

| Archivo nuevo | Viene de |
|---|---|
| `01_estructura.sql` | Parte de estructura de `GestionAlimentosKFC 1.sql` |
| `02_datos_prueba.sql` | Datos de `GestionAlimentosKFC 1.sql` + `RegistrosKFC.sql` |
| `03_consultas.sql` | `ConsultasKFC.sql` |

Los cambios están marcados con `[v2]` dentro de los archivos.

## 01_estructura.sql

1. **`configuracion_umbrales`**: nueva columna `minutos_sin_senal` (por defecto 10), necesaria para la alerta "Sin señal" de RF-011.
2. **`configuracion_umbrales`**: `UNIQUE (id_sucursal)`, para que cada sucursal tenga una sola configuración (RF-018).
3. **`usuarios`**: la llave hacia `sucursales` pasa de `ON DELETE SET NULL` a `ON DELETE RESTRICT`. En este diseño, un usuario con sucursal vacía es un administrador global, así que al borrar una sucursal sus empleados habrían quedado con acceso a todo (RNF-004). En la aplicación, las sucursales se desactivan en vez de borrarse.
4. **`historial_estados_lote`**: nueva columna `id_usuario`, para registrar qué supervisor liberó o dio de baja un lote retenido (RF-012, RNF-011). Si el cambio lo hizo el sistema, queda vacía.
5. Se agregó `SET NAMES utf8mb4` para que los acentos se guarden bien desde cualquier cliente.

## 02_datos_prueba.sql

1. **Fechas relativas**: todas las fechas se calculan con `NOW()` y `CURDATE()`. El día de la presentación siempre habrá lotes frescos, próximos a vencer, vencidos y retenidos, y la gráfica tendrá 24 h de lecturas.
2. **Contraseñas**: el hash anterior era inventado y nadie podía iniciar sesión. Ahora es un hash real; la contraseña de todos los usuarios de prueba es `Demo2026`.
3. **Usuarios ficticios (RNF-013)**: se reemplazaron los nombres reales del equipo por nombres inventados. Los usuarios son `admin`, `supervisor`, `empleado`, `supervisor2` y `empleado2`, más `empleado_baja` (desactivado, para probar RF-001).
4. **Equipos por sucursal**: las sucursales 2 y 3 no tenían refrigeradores y sus lotes estaban guardados en equipos de Centro. Ahora cada sucursal tiene un refrigerador y un congelador, y cada lote está en un equipo de su propia sucursal.
5. **8 sucursales (RNF-010)**: se agregaron Ciudad Industrial (el caso simulado de la Propuesta), Tabasco 2000, Deportiva, Altabrisa y Universidad.
6. **Estados coherentes (RF-003, RN-002)**:
   - El lote vencido ya no aparece como "Fresco".
   - La alerta de cadena de frío del refrigerador de pollo quedó **cerrada**, con su historial completo y los lotes liberados.
   - El lote retenido de Plaza Galerías ahora sí tiene su alerta de cadena de frío abierta y lecturas fuera de rango que la justifican.
7. **Existencias que cuadran**: `cantidad_actual = cantidad_inicial − movimientos`. Antes, el lote 1 tenía un consumo de 10 kg y seguía con 50 kg.
8. **Consumo de la última semana**: un lote de pollo ya consumido (60 kg en 7 días) da el consumo promedio con el que se calcula el riesgo de merma (RF-004).
9. **Insumos**: "Lácteos" se renombró a "Leche entera", porque "Lácteos" es la categoría. Se agregaron "Papas a la francesa congeladas" y "Puré de papa". Las ensaladas ahora vienen de un proveedor de hortalizas.
10. Se agregaron un segundo banco de alimentos, el historial de estados de los lotes y un registro inicial en la bitácora.

## 03_consultas.sql

1. **Consulta 2 (FEFO)**: se agregó `fecha_caducidad > NOW()`. Antes sugería usar un lote ya caducado porque su estado guardado seguía siendo "Fresco".
2. **Consulta 5 (mermas)**: el periodo ahora es "últimos 30 días" en lugar de fechas fijas de octubre.
3. **Consultas 6b y 6c (nuevas)**: los movimientos y las alertas del lote, que RF-013 pide en la ficha de trazabilidad.
4. Se agregó `SET time_zone = '-06:00'` (hora de Villahermosa, RNF-012).

## Versión 3: base de datos compartida (noviembre 2026)

1. **Tabla nueva `simulador_modos`** (al final de `01_estructura.sql`): guarda si cada equipo del simulador está en "normal", "falla" o "sin señal". Antes vivía en la memoria de una sola computadora; con la base compartida, cualquier computadora puede simular una falla. No forma parte del modelo de la SRS; es solo de apoyo para la demostración.
2. Los scripts se probaron en **MySQL 8.0** (el que ofrece Aiven, con conexión cifrada obligatoria y llave primaria obligatoria en cada tabla) y en **MariaDB 11.4**. No hubo que cambiar nada más.
3. La aplicación ya **no recarga los datos** al arrancar si la base existe. Solo los crea la primera vez que se conecta a una base vacía, o cuando el `admin` lo pide desde *Bitácora*.
4. Para que también funcione en **TiDB Cloud** (opción gratuita compatible con MySQL): en `02_datos_prueba.sql`, `@ahora - INTERVAL (p.n * 10) MINUTE` se escribió como `DATE_SUB(@ahora, INTERVAL p.n * 10 MINUTE)`, que da el mismo resultado en los tres motores.


## Versión 4: control del inventario, permisos por rol y responsable de cada registro (noviembre 2026)

Pedido de la docente: mejor control del inventario, definir qué tipo de usuario puede ingresar y retirar datos, y que cada registro guarde a la persona que tenía la sesión iniciada. Los cambios están marcados con `[v4]` en `01_estructura.sql`.

**Las bases que ya existen se actualizan solas** al abrir la aplicación (`migrar_estructura()` en `app/bd.py`): no hay que borrar ni recargar nada. Funciona igual en MariaDB, MySQL 8 (Aiven) y TiDB.

### 01_estructura.sql

1. **Tabla nueva `permisos_rol`**: qué puede hacer el Empleado y el Supervisor (consultar, registrar entrada, consumo, merma, ajuste, cancelar, alertas, descuentos, reportes, etc.). El Administrador siempre tiene todo y las funciones de administración no se delegan. Si una acción no tiene fila, se usa el valor por defecto de `app/permisos.py`.
2. **`lotes.id_usuario_registro`**: quién dio de alta el lote (llave hacia `usuarios`).
3. **`movimientos_inventario`**: tipos nuevos `Entrada`, `Ajuste` (conteo físico) y `Cancelacion`, y columna `id_movimiento_origen` (qué movimiento anula una cancelación). En `Ajuste` y `Cancelacion` la cantidad lleva signo. **Nada se borra**: un error se corrige cancelando, lo que crea el movimiento inverso con su motivo y su responsable.
4. **`usuarios.intentos_fallidos` y `usuarios.bloqueado_hasta`**: tras 3 intentos fallidos la cuenta se bloquea 5 minutos.
5. **`bitacora_auditoria`**: eventos nuevos `LOGIN`, `LOGOUT`, `LOGIN_FALLIDO`, `BLOQUEO` y `DENEGADO` (intento de hacer algo que el rol no permite), y columna `origen` (Escritorio o Navegador).
6. **Tabla nueva `aceptaciones_legales`**: quién aceptó los Términos y condiciones y el Aviso de privacidad, qué versión, cuándo y desde dónde (Escritorio o Navegador). Una fila por persona y versión.

### 02_datos_prueba.sql

1. Cada lote tiene su responsable y su movimiento de `Entrada`.
2. Ejemplos de los movimientos nuevos: un consumo capturado en el lote equivocado y su cancelación, y un ajuste por conteo físico de −2 kg en las papas congeladas.
3. Las existencias siguen cuadrando: `cantidad_actual = entradas − consumos − mermas ± ajustes ± cancelaciones`.

### 03_consultas.sql

1. La consulta 5 (mermas) ya no cuenta las mermas que se cancelaron.

### Lo que hace la aplicación con esto

- El responsable de cada entrada, salida, merma, ajuste y cancelación **siempre** es el usuario con sesión iniciada; el formulario lo muestra y no se puede cambiar.
- *Movimientos* (kardex): todo lo que entra y sale, con saldo por lote, filtros y CSV. Sin el permiso «Ver movimientos de otras personas», cada quien ve solo lo suyo.
- *Permisos por rol* y *Validar permisos* (solo Administrador): la matriz de permisos y una prueba automática que intenta cada acción con una cuenta de cada rol y compara con lo configurado, sin cambiar datos.
- Los consumos y mermas cancelados ya no cuentan en el riesgo de merma (RF-004) ni en el reporte de mermas (RF-016).
- *Términos y aviso de privacidad*: la primera vez que cada persona inicia sesión (y otra vez si cambia la versión) debe marcar «He leído y acepto» para continuar; si no acepta, cierra sesión. La aceptación queda en la bitácora y en *Usuarios* se ve quién falta. Los documentos completos y el *Manual de usuario* están en *Ayuda → Manual y avisos*, en pantalla y en PDF.


## Versión 5: demostración en dos sucursales (diciembre 2026)

1. **Dos sucursales completas**: Centro Villahermosa y Plaza Galerías tienen 3 equipos cada una y lotes en todos los estados (fresco, próximo a vencer con más y menos de 24 h, vencido, agotado, congelado y, en Galerías, retenido). También tienen lecturas de 24 h, alertas abiertas, reconocidas, en atención y cerradas (caducidad, cadena de frío y sin señal), descuentos autorizados y rechazados, donaciones propuestas y confirmadas, y movimientos de entrada, consumo, merma, ajuste y cancelación. Las existencias cuadran con los movimientos.
2. **Sucursales 3 a 8 inactivas**: siguen registradas (RNF-010 pide al menos 8) pero sin lotes; no generan lecturas ni alertas. El administrador puede activarlas.
3. **"Universidad" → "Cárdenas"**: la sucursal 8 se confundía con Ciudad Industrial. Se cambió el nombre y la dirección sin cambiar su id, así que nada se rompe. En las bases que ya existen el cambio se hace solo al abrir la aplicación (`migrar_estructura()` en `app/bd.py`).
4. Los equipos se renumeraron (1-3 Centro, 4-6 Galerías, 7-18 las demás). Para ver los datos nuevos en una base que ya existe: *Bitácora → Reiniciar datos de demostración*.
5. **Inteligencia artificial**: `alertas.tipo_alerta` agrega el valor `Prediccion_frio` (aviso preventivo de la IA; las bases existentes se actualizan solas). Los datos de prueba traen 4 semanas de consumos (lotes de historial ya agotados, código `-H1`/`-H2`) para que el pronóstico aprenda, y un aviso preventivo de ejemplo en cada sucursal.
6. **Más productos**: 12 insumos nuevos (alitas, tiras empanizadas, queso, crema, mantequilla, lechuga, jitomate, salsa gravy, pan bisquet, helado, elote y tortillas) y un proveedor más. Cada sucursal queda con 23 lotes con existencia en todos los estados, y la IA tiene 4 semanas de historial de cada producto.
