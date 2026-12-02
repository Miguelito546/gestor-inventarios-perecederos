-- ============================================================================
-- SCRIPT 2: DATOS FICTICIOS DE PRUEBA (VERSIÓN 2)
-- PROYECTO: Gestor Inteligente de Inventarios (KFC Villahermosa)
-- DOCUMENTO REF: SRS-001-Versión 0.2
-- BASE: GestionAlimentosKFC 1.sql y RegistrosKFC.sql (Alfredo Peralta & Equipo 1)
--
-- Cambios de la versión 2 (detalle en sql/CAMBIOS.md):
--   * Todas las fechas son RELATIVAS al momento de ejecutar el script (NOW()),
--     para que la demostración siempre tenga lotes frescos, próximos a vencer y vencidos.
--   * Contraseñas con hash real. Contraseña de todos los usuarios de prueba: Demo2026
--   * Cada lote está en un equipo de SU sucursal; existencias y estados cuadran.
--   * Usuarios con nombres ficticios (RNF-013) y 8 sucursales (RNF-010).
--   * [v5] La demostración se concentra en DOS sucursales: Centro Villahermosa y
--     Plaza Galerías (las que tienen usuarios). Las dos tienen productos, lotes en
--     todos los estados, lecturas, alertas, descuentos, donaciones y movimientos.
--     Las otras 6 quedan registradas pero inactivas (el admin puede activarlas).
--   * [v5] "Universidad" se reemplazó por "Cárdenas": se confundía con
--     Ciudad Industrial.
-- ============================================================================

USE `kfc_inventory_db`;
SET NAMES utf8mb4;
SET time_zone = '-06:00';          -- Hora de Villahermosa (RNF-012)
SET @ahora = NOW();
SET @hoy = CURDATE();

-- ----------------------------------------------------------------------------
-- 1. Sucursales (8, RNF-010). La demostración usa las dos primeras.
--    [v5] Las sucursales 3 a 8 quedan registradas pero INACTIVAS: no generan
--    lecturas ni alertas. El administrador las activa en "Sucursales y umbrales".
--    [v5] La 8 era "Universidad" y se confundía con Ciudad Industrial: ahora es
--    "Cárdenas" (mismo id, así no se rompe ninguna referencia).
-- ----------------------------------------------------------------------------
INSERT INTO `sucursales` (`id_sucursal`, `nombre`, `direccion`, `telefono`, `activa`) VALUES
(1, 'KFC Sucursal Centro Villahermosa', 'Av. 27 de Febrero #102, Centro, Villahermosa, Tabasco', '9933123456', 1),
(2, 'KFC Sucursal Plaza Galerías', 'Prolongación 27 de Febrero, Carrizal, Villahermosa, Tabasco', '9933654321', 1),
(3, 'KFC Sucursal Guayabal', 'Av. Adolfo Ruiz Cortines, Guayabal, Villahermosa, Tabasco', '9933987654', 0),
(4, 'KFC Sucursal Ciudad Industrial', 'Av. Industrial s/n, Ciudad Industrial, Villahermosa, Tabasco', '9933001122', 0),
(5, 'KFC Sucursal Tabasco 2000', 'Paseo Tabasco, Tabasco 2000, Villahermosa, Tabasco', '9933002233', 0),
(6, 'KFC Sucursal Deportiva', 'Av. Méndez, Col. Atasta, Villahermosa, Tabasco', '9933003344', 0),
(7, 'KFC Sucursal Altabrisa', 'Periférico Carlos Pellicer Cámara, Villahermosa, Tabasco', '9933004455', 0),
(8, 'KFC Sucursal Cárdenas', 'Cárdenas, Tabasco', '9373005566', 0);

-- Configuración de umbrales (valores confirmados por el equipo)
INSERT INTO `configuracion_umbrales` (`id_sucursal`, `dias_anticipacion_caducidad`, `tiempo_tolerado_temp_min`, `pct_descuento_nivel_1`, `pct_descuento_nivel_2`, `horas_min_donacion`, `minutos_sin_senal`)
SELECT `id_sucursal`, 2, 15, 10.00, 25.00, 24, 10 FROM `sucursales`;

-- ----------------------------------------------------------------------------
-- 2. Equipos de almacenamiento: cada sucursal tiene los suyos.
--    [v5] Centro y Plaza Galerías tienen 3 equipos cada una.
-- ----------------------------------------------------------------------------
INSERT INTO `equipos_almacenamiento` (`id_equipo`, `id_sucursal`, `nombre_equipo`, `tipo_equipo`, `temp_min_permitida`, `temp_max_permitida`, `estado_operativo`) VALUES
(1, 1, 'Refrigerador de Pollo Crudo 1', 'refrigeracion', 0.0, 4.0, 'normal'),
(2, 1, 'Congelador Principal', 'congelacion', -25.0, -18.0, 'normal'),
(3, 1, 'Refrigerador de Ensaladas y Lácteos', 'refrigeracion', 0.0, 4.0, 'normal'),
(4, 2, 'Refrigerador General', 'refrigeracion', 0.0, 4.0, 'alerta_temperatura'),
(5, 2, 'Congelador Principal', 'congelacion', -25.0, -18.0, 'normal'),
(6, 2, 'Refrigerador de Pollo y Complementos', 'refrigeracion', 0.0, 4.0, 'normal'),
(7, 3, 'Refrigerador General', 'refrigeracion', 0.0, 4.0, 'normal'),
(8, 3, 'Congelador Principal', 'congelacion', -25.0, -18.0, 'normal'),
(9, 4, 'Refrigerador General', 'refrigeracion', 0.0, 4.0, 'normal'),
(10, 4, 'Congelador Principal', 'congelacion', -25.0, -18.0, 'normal'),
(11, 5, 'Refrigerador General', 'refrigeracion', 0.0, 4.0, 'normal'),
(12, 5, 'Congelador Principal', 'congelacion', -25.0, -18.0, 'normal'),
(13, 6, 'Refrigerador General', 'refrigeracion', 0.0, 4.0, 'normal'),
(14, 6, 'Congelador Principal', 'congelacion', -25.0, -18.0, 'normal'),
(15, 7, 'Refrigerador General', 'refrigeracion', 0.0, 4.0, 'normal'),
(16, 7, 'Congelador Principal', 'congelacion', -25.0, -18.0, 'normal'),
(17, 8, 'Refrigerador General', 'refrigeracion', 0.0, 4.0, 'normal'),
(18, 8, 'Congelador Principal', 'congelacion', -25.0, -18.0, 'normal');

-- ----------------------------------------------------------------------------
-- 3. Usuarios (nombres ficticios, RNF-013). Contraseña de todos: Demo2026
-- ----------------------------------------------------------------------------
SET @hash_demo = 'pbkdf2:sha256:600000$o8ZZtpVzNwDuoSek$145f19936c98328cc1189b08fe7dc8b6fc012c655124a5b7b488fdf0dcbf10ae';
INSERT INTO `usuarios` (`id_usuario`, `id_sucursal`, `nombre_completo`, `username`, `password_hash`, `rol`, `activo`) VALUES
(1, NULL, 'Laura Méndez Ruiz', 'admin', @hash_demo, 'Administrador', 1),
(2, 1, 'Jorge Hernández Cruz', 'supervisor', @hash_demo, 'Supervisor', 1),
(3, 1, 'Ana Torres Díaz', 'empleado', @hash_demo, 'Empleado', 1),
(4, 2, 'Carlos Ramírez León', 'supervisor2', @hash_demo, 'Supervisor', 1),
(5, 2, 'Sofía Pérez Gómez', 'empleado2', @hash_demo, 'Empleado', 1),
(6, 1, 'Pedro Sánchez Ortiz', 'empleado_baja', @hash_demo, 'Empleado', 0);

-- ----------------------------------------------------------------------------
-- 4. Proveedores, insumos y bancos de alimentos
-- ----------------------------------------------------------------------------
INSERT INTO `proveedores` (`id_proveedor`, `nombre_empresa`, `contacto_nombre`, `telefono`) VALUES
(1, 'Avícola Tabasqueña S.A. de C.V.', 'Carlos Pérez', '9931112233'),
(2, 'Lácteos y Derivados del Sureste', 'Ana Gómez', '9932223344'),
(3, 'Hortalizas Frescas del Golfo', 'Luis Martínez', '9933334455'),
(4, 'Congelados del Sureste S.A.', 'Rosa Jiménez', '9934445566'),
(5, 'Panificadora y Salsas Grijalva', 'Mario Cruz', '9935556677');

INSERT INTO `insumos` (`id_insumo`, `nombre`, `categoria`, `unidad_medida`, `temp_min_conservacion`, `temp_max_conservacion`) VALUES
(1, 'Pollo crudo marinado', 'Carnes y Aves', 'kg', 0.0, 4.0),
(2, 'Leche entera', 'Lácteos', 'litros', 0.0, 4.0),
(3, 'Ensalada de col', 'Complementos', 'piezas', 0.0, 4.0),
(4, 'Papas a la francesa congeladas', 'Congelados', 'kg', -25.0, -18.0),
(5, 'Puré de papa', 'Complementos', 'kg', 0.0, 4.0),
-- [v5] Más productos para que el inventario de cada sucursal se vea completo
(6, 'Alitas de pollo marinadas', 'Carnes y Aves', 'kg', 0.0, 4.0),
(7, 'Tiras de pollo empanizadas congeladas', 'Congelados', 'kg', -25.0, -18.0),
(8, 'Queso amarillo rebanado', 'Lácteos', 'kg', 0.0, 4.0),
(9, 'Crema ácida', 'Lácteos', 'litros', 0.0, 4.0),
(10, 'Mantequilla', 'Lácteos', 'kg', 0.0, 4.0),
(11, 'Lechuga picada', 'Hortalizas', 'kg', 0.0, 4.0),
(12, 'Jitomate', 'Hortalizas', 'kg', 0.0, 4.0),
(13, 'Salsa gravy', 'Complementos', 'litros', 0.0, 4.0),
(14, 'Pan bisquet congelado', 'Congelados', 'piezas', -25.0, -18.0),
(15, 'Helado de vainilla', 'Congelados', 'litros', -25.0, -18.0),
(16, 'Elote en grano', 'Complementos', 'kg', 0.0, 4.0),
(17, 'Tortillas de harina', 'Panadería', 'piezas', 0.0, 4.0);

INSERT INTO `bancos_alimentos` (`id_banco`, `nombre_institucion`, `direccion`, `contacto_telefono`) VALUES
(1, 'Banco de Alimentos de Tabasco I.A.P.', 'Periférico Carlos Pellicer Cámara, Villahermosa, Tabasco', '9933150000'),
(2, 'Comedor Comunitario Gaviotas', 'Col. Gaviotas Norte, Villahermosa, Tabasco', '9933160000');

-- ----------------------------------------------------------------------------
-- 5. Lotes (fechas relativas a hoy; cada lote en un equipo de su sucursal).
--    [v5] Cada una de las dos sucursales tiene lotes frescos, próximos a vencer
--    (más y menos de 24 h), vencidos, agotados y congelados; Plaza Galerías además
--    tiene lotes retenidos por la falla de frío de su Refrigerador General.
--    id_usuario_registro = quién recibió el lote (RNF-011).
-- ----------------------------------------------------------------------------
INSERT INTO `lotes` (`id_lote`, `codigo_lote`, `id_insumo`, `id_proveedor`, `id_sucursal`, `id_equipo`, `cantidad_inicial`, `cantidad_actual`, `fecha_recepcion`, `fecha_caducidad`, `estado_lote`, `riesgo_merma`, `id_usuario_registro`) VALUES
-- Sucursal 1 - Centro Villahermosa
(1, CONCAT('LOT-POLLO-', DATE_FORMAT(@hoy - INTERVAL 3 DAY, '%Y%m%d'), '-01'), 1, 1, 1, 1, 50.00, 28.00, @hoy - INTERVAL 3 DAY + INTERVAL 8 HOUR, @hoy + INTERVAL 4 DAY + INTERVAL 86399 SECOND, 'Fresco', 'Medio', 3),
(2, CONCAT('LOT-POLLO-', DATE_FORMAT(@hoy - INTERVAL 6 DAY, '%Y%m%d'), '-02'), 1, 1, 1, 1, 40.00, 25.00, @hoy - INTERVAL 6 DAY + INTERVAL 9 HOUR, @ahora + INTERVAL 40 HOUR, 'Próximo a vencer', 'Alto', 3),
(3, CONCAT('LOT-LACT-', DATE_FORMAT(@hoy - INTERVAL 10 DAY, '%Y%m%d'), '-01'), 2, 2, 1, 3, 20.00, 5.00, @hoy - INTERVAL 10 DAY + INTERVAL 10 HOUR, @hoy - INTERVAL 4 DAY + INTERVAL 86399 SECOND, 'Vencido', 'Alto', 3),
(4, CONCAT('LOT-PAPA-', DATE_FORMAT(@hoy - INTERVAL 5 DAY, '%Y%m%d'), '-01'), 4, 4, 1, 2, 80.00, 68.00, @hoy - INTERVAL 5 DAY + INTERVAL 7 HOUR, @hoy + INTERVAL 60 DAY, 'Fresco', 'Bajo', 3),
(5, CONCAT('LOT-ENS-', DATE_FORMAT(@hoy - INTERVAL 1 DAY, '%Y%m%d'), '-01'), 3, 3, 1, 3, 40.00, 36.00, @hoy - INTERVAL 1 DAY + INTERVAL 7 HOUR, @hoy + INTERVAL 5 DAY + INTERVAL 86399 SECOND, 'Fresco', 'Bajo', 3),
(6, CONCAT('LOT-POLLO-', DATE_FORMAT(@hoy, '%Y%m%d'), '-03'), 1, 1, 1, 1, 30.00, 30.00, LEAST(@hoy + INTERVAL 7 HOUR, @ahora - INTERVAL 5 MINUTE), @hoy + INTERVAL 6 DAY + INTERVAL 86399 SECOND, 'Fresco', 'Bajo', 2),
(7, CONCAT('LOT-POLLO-', DATE_FORMAT(@hoy - INTERVAL 8 DAY, '%Y%m%d'), '-01'), 1, 1, 1, 1, 60.00, 0.00, @hoy - INTERVAL 8 DAY + INTERVAL 8 HOUR, @hoy - INTERVAL 1 DAY + INTERVAL 86399 SECOND, 'Fresco', 'Sin datos', 3),
(8, CONCAT('LOT-PURE-', DATE_FORMAT(@hoy - INTERVAL 3 DAY, '%Y%m%d'), '-01'), 5, 3, 1, 3, 15.00, 12.00, @hoy - INTERVAL 3 DAY + INTERVAL 9 HOUR, @ahora + INTERVAL 18 HOUR, 'Próximo a vencer', 'Medio', 3),
(9, CONCAT('LOT-ENS-', DATE_FORMAT(@hoy - INTERVAL 4 DAY, '%Y%m%d'), '-02'), 3, 3, 1, 3, 25.00, 7.00, @hoy - INTERVAL 4 DAY + INTERVAL 8 HOUR, @ahora + INTERVAL 30 HOUR, 'Próximo a vencer', 'Medio', 3),
-- Sucursal 2 - Plaza Galerías
(11, CONCAT('LOT-ENS-', DATE_FORMAT(@hoy - INTERVAL 2 DAY, '%Y%m%d'), '-21'), 3, 3, 2, 4, 30.00, 30.00, @hoy - INTERVAL 2 DAY + INTERVAL 7 HOUR + INTERVAL 30 MINUTE, @hoy + INTERVAL 4 DAY + INTERVAL 86399 SECOND, 'Retenido', 'Sin datos', 5),
(12, CONCAT('LOT-LACT-', DATE_FORMAT(@hoy - INTERVAL 1 DAY, '%Y%m%d'), '-21'), 2, 2, 2, 4, 25.00, 25.00, @hoy - INTERVAL 1 DAY + INTERVAL 9 HOUR, @hoy + INTERVAL 7 DAY + INTERVAL 86399 SECOND, 'Retenido', 'Sin datos', 5),
(13, CONCAT('LOT-POLLO-', DATE_FORMAT(@hoy - INTERVAL 2 DAY, '%Y%m%d'), '-21'), 1, 1, 2, 6, 60.00, 42.00, @hoy - INTERVAL 2 DAY + INTERVAL 8 HOUR + INTERVAL 15 MINUTE, @hoy + INTERVAL 6 DAY + INTERVAL 86399 SECOND, 'Fresco', 'Medio', 5),
(14, CONCAT('LOT-LACT-', DATE_FORMAT(@hoy - INTERVAL 5 DAY, '%Y%m%d'), '-22'), 2, 2, 2, 6, 25.00, 20.00, @hoy - INTERVAL 5 DAY + INTERVAL 9 HOUR, @ahora + INTERVAL 30 HOUR, 'Próximo a vencer', 'Alto', 5),
(15, CONCAT('LOT-POLLO-', DATE_FORMAT(@hoy - INTERVAL 1 DAY, '%Y%m%d'), '-22'), 1, 1, 2, 6, 50.00, 50.00, @hoy - INTERVAL 1 DAY + INTERVAL 8 HOUR, @hoy + INTERVAL 6 DAY + INTERVAL 86399 SECOND, 'Fresco', 'Medio', 4),
(16, CONCAT('LOT-POLLO-', DATE_FORMAT(@hoy - INTERVAL 8 DAY, '%Y%m%d'), '-21'), 1, 1, 2, 6, 40.00, 0.00, @hoy - INTERVAL 8 DAY + INTERVAL 8 HOUR, @hoy - INTERVAL 1 DAY + INTERVAL 86399 SECOND, 'Fresco', 'Sin datos', 5),
(17, CONCAT('LOT-PAPA-', DATE_FORMAT(@hoy - INTERVAL 4 DAY, '%Y%m%d'), '-21'), 4, 4, 2, 5, 80.00, 64.00, @hoy - INTERVAL 4 DAY + INTERVAL 7 HOUR, @hoy + INTERVAL 60 DAY, 'Fresco', 'Bajo', 5),
(18, CONCAT('LOT-PURE-', DATE_FORMAT(@hoy - INTERVAL 6 DAY, '%Y%m%d'), '-21'), 5, 3, 2, 6, 10.00, 4.00, @hoy - INTERVAL 6 DAY + INTERVAL 9 HOUR, @hoy - INTERVAL 1 DAY + INTERVAL 86399 SECOND, 'Vencido', 'Alto', 5),
(19, CONCAT('LOT-ENS-', DATE_FORMAT(@hoy - INTERVAL 4 DAY, '%Y%m%d'), '-22'), 3, 3, 2, 6, 20.00, 8.00, @hoy - INTERVAL 4 DAY + INTERVAL 7 HOUR, @ahora + INTERVAL 16 HOUR, 'Próximo a vencer', 'Medio', 5);

-- Historial de estados coherente con los lotes anteriores
INSERT INTO `historial_estados_lote` (`id_lote`, `estado_anterior`, `estado_nuevo`, `motivo_cambio`, `id_usuario`, `fecha_cambio`) VALUES
-- Centro
(3, 'Fresco', 'Próximo a vencer', 'Faltan 2 días o menos para su caducidad (RF-003)', NULL, @hoy - INTERVAL 6 DAY),
(3, 'Próximo a vencer', 'Vencido', 'Fecha de caducidad alcanzada (RF-003)', NULL, @hoy - INTERVAL 3 DAY),
(1, 'Fresco', 'Retenido', 'Alerta de cadena de frío en Refrigerador de Pollo Crudo 1 (RN-002)', NULL, @ahora - INTERVAL 1205 MINUTE),
(1, 'Retenido', 'Fresco', 'Liberado por el supervisor: la temperatura volvió al rango en 30 min y el producto se revisó', 2, @ahora - INTERVAL 1110 MINUTE),
(2, 'Fresco', 'Retenido', 'Alerta de cadena de frío en Refrigerador de Pollo Crudo 1 (RN-002)', NULL, @ahora - INTERVAL 1205 MINUTE),
(2, 'Retenido', 'Fresco', 'Liberado por el supervisor: la temperatura volvió al rango en 30 min y el producto se revisó', 2, @ahora - INTERVAL 1110 MINUTE),
(2, 'Fresco', 'Próximo a vencer', 'Faltan 2 días o menos para su caducidad (RF-003)', NULL, @ahora - INTERVAL 8 HOUR),
(9, 'Fresco', 'Próximo a vencer', 'Faltan 2 días o menos para su caducidad (RF-003)', NULL, @ahora - INTERVAL 18 HOUR),
(8, 'Fresco', 'Próximo a vencer', 'Faltan 2 días o menos para su caducidad (RF-003)', NULL, @ahora - INTERVAL 30 HOUR),
-- Plaza Galerías
(11, 'Fresco', 'Retenido', 'Alerta de cadena de frío en Refrigerador General (RN-002)', NULL, @ahora - INTERVAL 10 MINUTE),
(12, 'Fresco', 'Retenido', 'Alerta de cadena de frío en Refrigerador General (RN-002)', NULL, @ahora - INTERVAL 10 MINUTE),
(14, 'Fresco', 'Próximo a vencer', 'Faltan 2 días o menos para su caducidad (RF-003)', NULL, @ahora - INTERVAL 18 HOUR),
(19, 'Fresco', 'Próximo a vencer', 'Faltan 2 días o menos para su caducidad (RF-003)', NULL, @ahora - INTERVAL 32 HOUR),
(18, 'Fresco', 'Próximo a vencer', 'Faltan 2 días o menos para su caducidad (RF-003)', NULL, @hoy - INTERVAL 3 DAY),
(18, 'Próximo a vencer', 'Vencido', 'Fecha de caducidad alcanzada (RF-003)', NULL, @hoy);

-- ----------------------------------------------------------------------------
-- 6. Movimientos de inventario (cuadran con cantidad_inicial - cantidad_actual).
--    Los lotes 7 y 16 (ya agotados) dan el consumo promedio de pollo de la
--    última semana en cada sucursal, con el que se calcula el riesgo de merma (RF-004).
-- ----------------------------------------------------------------------------
-- [v5] Lotes de los productos agregados (frescos, a media vida, próximos a vencer,
-- vencidos y, en el Refrigerador General de Galerías, retenidos por la falla de frío)
INSERT INTO `lotes` (`id_lote`, `codigo_lote`, `id_insumo`, `id_proveedor`, `id_sucursal`, `id_equipo`, `cantidad_inicial`, `cantidad_actual`, `fecha_recepcion`, `fecha_caducidad`, `estado_lote`, `riesgo_merma`, `id_usuario_registro`) VALUES
(20, CONCAT('LOT-ALAS-', DATE_FORMAT(@ahora - INTERVAL 70 HOUR, '%Y%m%d'), '-11'), 6, 1, 1, 1, 30.00, 12.00, @ahora - INTERVAL 70 HOUR, @ahora + INTERVAL 74 HOUR, 'Fresco', 'Sin datos', 3),
(21, CONCAT('LOT-ALAS-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-12'), 6, 1, 1, 1, 30.00, 24.00, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 124 HOUR, 'Fresco', 'Sin datos', 3),
(22, CONCAT('LOT-TIRAS-', DATE_FORMAT(@ahora - INTERVAL 70 HOUR, '%Y%m%d'), '-11'), 7, 4, 1, 2, 35.00, 14.00, @ahora - INTERVAL 70 HOUR, @ahora + INTERVAL 2090 HOUR, 'Fresco', 'Sin datos', 3),
(23, CONCAT('LOT-QUESO-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-11'), 8, 2, 1, 3, 7.50, 6.00, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 460 HOUR, 'Fresco', 'Sin datos', 3),
(24, CONCAT('LOT-CREMA-', DATE_FORMAT(@ahora - INTERVAL 252 HOUR, '%Y%m%d'), '-11'), 9, 2, 1, 3, 4.80, 2.40, @ahora - INTERVAL 252 HOUR, @ahora + INTERVAL 36 HOUR, 'Próximo a vencer', 'Sin datos', 3),
(25, CONCAT('LOT-MANT-', DATE_FORMAT(@ahora - INTERVAL 70 HOUR, '%Y%m%d'), '-11'), 10, 2, 1, 3, 4.00, 1.60, @ahora - INTERVAL 70 HOUR, @ahora + INTERVAL 650 HOUR, 'Fresco', 'Sin datos', 3),
(26, CONCAT('LOT-LECH-', DATE_FORMAT(@ahora - INTERVAL 78 HOUR, '%Y%m%d'), '-11'), 11, 3, 1, 3, 7.50, 2.50, @ahora - INTERVAL 78 HOUR, @ahora + INTERVAL 18 HOUR, 'Próximo a vencer', 'Sin datos', 3),
(27, CONCAT('LOT-LECH-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-12'), 11, 3, 1, 3, 12.50, 10.00, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 76 HOUR, 'Fresco', 'Sin datos', 3),
(28, CONCAT('LOT-JITO-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-11'), 12, 3, 1, 3, 15.00, 12.00, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 148 HOUR, 'Fresco', 'Sin datos', 3),
(29, CONCAT('LOT-GRAVY-', DATE_FORMAT(@ahora - INTERVAL 134 HOUR, '%Y%m%d'), '-11'), 13, 5, 1, 3, 6.00, 3.00, @ahora - INTERVAL 134 HOUR, @ahora + INTERVAL -14 HOUR, 'Vencido', 'Sin datos', 3),
(30, CONCAT('LOT-GRAVY-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-12'), 13, 5, 1, 3, 10.00, 8.00, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 100 HOUR, 'Fresco', 'Sin datos', 3),
(31, CONCAT('LOT-BISQ-', DATE_FORMAT(@ahora - INTERVAL 70 HOUR, '%Y%m%d'), '-11'), 14, 5, 1, 2, 200.00, 80.00, @ahora - INTERVAL 70 HOUR, @ahora + INTERVAL 1370 HOUR, 'Fresco', 'Sin datos', 3),
(32, CONCAT('LOT-HELA-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-11'), 15, 2, 1, 2, 15.00, 12.00, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 2140 HOUR, 'Fresco', 'Sin datos', 3),
(33, CONCAT('LOT-ELOTE-', DATE_FORMAT(@ahora - INTERVAL 108 HOUR, '%Y%m%d'), '-11'), 16, 3, 1, 3, 8.00, 4.00, @ahora - INTERVAL 108 HOUR, @ahora + INTERVAL 36 HOUR, 'Próximo a vencer', 'Sin datos', 3),
(34, CONCAT('LOT-TORT-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-11'), 17, 5, 1, 3, 150.00, 120.00, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 220 HOUR, 'Fresco', 'Sin datos', 3),
(35, CONCAT('LOT-ALAS-', DATE_FORMAT(@ahora - INTERVAL 108 HOUR, '%Y%m%d'), '-21'), 6, 1, 2, 6, 20.40, 10.20, @ahora - INTERVAL 108 HOUR, @ahora + INTERVAL 36 HOUR, 'Próximo a vencer', 'Sin datos', 5),
(36, CONCAT('LOT-ALAS-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-22'), 6, 1, 2, 6, 25.50, 20.40, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 124 HOUR, 'Fresco', 'Sin datos', 5),
(37, CONCAT('LOT-TIRAS-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-21'), 7, 4, 2, 5, 29.80, 23.80, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 2140 HOUR, 'Fresco', 'Sin datos', 5),
(38, CONCAT('LOT-QUESO-', DATE_FORMAT(@ahora - INTERVAL 70 HOUR, '%Y%m%d'), '-21'), 8, 2, 2, 6, 6.40, 2.60, @ahora - INTERVAL 70 HOUR, @ahora + INTERVAL 410 HOUR, 'Fresco', 'Sin datos', 5),
(39, CONCAT('LOT-CREMA-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-21'), 9, 2, 2, 6, 5.10, 4.10, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 268 HOUR, 'Fresco', 'Sin datos', 5),
(40, CONCAT('LOT-MANT-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-21'), 10, 2, 2, 6, 3.40, 2.70, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 700 HOUR, 'Fresco', 'Sin datos', 5),
(41, CONCAT('LOT-LECH-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-21'), 11, 3, 2, 4, 10.60, 8.50, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 76 HOUR, 'Retenido', 'Sin datos', 5),
(42, CONCAT('LOT-JITO-', DATE_FORMAT(@ahora - INTERVAL 150 HOUR, '%Y%m%d'), '-21'), 12, 3, 2, 6, 7.60, 2.50, @ahora - INTERVAL 150 HOUR, @ahora + INTERVAL 18 HOUR, 'Próximo a vencer', 'Sin datos', 5),
(43, CONCAT('LOT-JITO-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-22'), 12, 3, 2, 6, 12.80, 10.30, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 148 HOUR, 'Fresco', 'Sin datos', 5),
(44, CONCAT('LOT-GRAVY-', DATE_FORMAT(@ahora - INTERVAL 70 HOUR, '%Y%m%d'), '-21'), 13, 5, 2, 6, 8.50, 3.40, @ahora - INTERVAL 70 HOUR, @ahora + INTERVAL 50 HOUR, 'Fresco', 'Sin datos', 5),
(45, CONCAT('LOT-BISQ-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-21'), 14, 5, 2, 5, 170.00, 136.00, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 1420 HOUR, 'Fresco', 'Sin datos', 5),
(46, CONCAT('LOT-HELA-', DATE_FORMAT(@ahora - INTERVAL 70 HOUR, '%Y%m%d'), '-21'), 15, 2, 2, 5, 12.80, 5.20, @ahora - INTERVAL 70 HOUR, @ahora + INTERVAL 2090 HOUR, 'Fresco', 'Sin datos', 5),
(47, CONCAT('LOT-ELOTE-', DATE_FORMAT(@ahora - INTERVAL 158 HOUR, '%Y%m%d'), '-21'), 16, 3, 2, 6, 5.10, 2.60, @ahora - INTERVAL 158 HOUR, @ahora + INTERVAL -14 HOUR, 'Vencido', 'Sin datos', 5),
(48, CONCAT('LOT-ELOTE-', DATE_FORMAT(@ahora - INTERVAL 20 HOUR, '%Y%m%d'), '-22'), 16, 3, 2, 6, 8.50, 6.80, @ahora - INTERVAL 20 HOUR, @ahora + INTERVAL 124 HOUR, 'Fresco', 'Sin datos', 5),
(49, CONCAT('LOT-TORT-', DATE_FORMAT(@ahora - INTERVAL 204 HOUR, '%Y%m%d'), '-21'), 17, 5, 2, 6, 102.00, 51.00, @ahora - INTERVAL 204 HOUR, @ahora + INTERVAL 36 HOUR, 'Próximo a vencer', 'Sin datos', 5);

-- [v5] Historial de 4 semanas para que la IA aprenda el consumo (app/ia.py).
-- Un lote por semana, insumo y sucursal, ya usado por completo (agotado). El consumo
-- diario es mayor viernes, sábado y domingo, como en un restaurante real.
-- (El pollo de la última semana ya está en los lotes 7 y 16.)
CREATE TEMPORARY TABLE `tmp_historial` (
    `id_lote` INT, `id_sucursal` INT, `id_insumo` INT, `id_proveedor` INT, `id_equipo` INT,
    `id_usuario` INT, `prefijo` VARCHAR(10), `semana` INT, `dias_atras` INT, `cantidad` DECIMAL(10,2),
    PRIMARY KEY (`id_lote`, `dias_atras`)
);
INSERT INTO `tmp_historial`
WITH RECURSIVE dias(d) AS (SELECT 1 UNION ALL SELECT d + 1 FROM dias WHERE d < 28),
combos AS (
    SELECT 1 AS suc, 1 AS ins, 1 AS prov, 1 AS eq, 3 AS usr, 'POLLO' AS pre, 10.0 AS base_dia, 2 AS desde UNION ALL
    SELECT 1, 2, 2, 3, 3, 'LACT', 3.0, 1 UNION ALL
    SELECT 1, 3, 3, 3, 3, 'ENS', 5.0, 1 UNION ALL
    SELECT 1, 4, 4, 2, 3, 'PAPA', 9.0, 1 UNION ALL
    SELECT 1, 5, 3, 3, 3, 'PURE', 2.5, 1 UNION ALL
    SELECT 2, 1, 1, 6, 5, 'POLLO', 8.5, 2 UNION ALL
    SELECT 2, 2, 2, 6, 5, 'LACT', 2.5, 1 UNION ALL
    SELECT 2, 3, 3, 6, 5, 'ENS', 4.0, 1 UNION ALL
    SELECT 2, 4, 4, 5, 5, 'PAPA', 7.5, 1 UNION ALL
    SELECT 1, 6, 1, 1, 3, 'ALAS', 6.0, 1 UNION ALL
    SELECT 1, 7, 4, 2, 3, 'TIRAS', 7.0, 1 UNION ALL
    SELECT 1, 8, 2, 3, 3, 'QUESO', 1.5, 1 UNION ALL
    SELECT 1, 9, 2, 3, 3, 'CREMA', 1.2, 1 UNION ALL
    SELECT 1, 10, 2, 3, 3, 'MANT', 0.8, 1 UNION ALL
    SELECT 1, 11, 3, 3, 3, 'LECH', 2.5, 1 UNION ALL
    SELECT 1, 12, 3, 3, 3, 'JITO', 3.0, 1 UNION ALL
    SELECT 1, 13, 5, 3, 3, 'GRAVY', 2.0, 1 UNION ALL
    SELECT 1, 14, 5, 2, 3, 'BISQ', 40.0, 1 UNION ALL
    SELECT 1, 15, 2, 2, 3, 'HELA', 3.0, 1 UNION ALL
    SELECT 1, 16, 3, 3, 3, 'ELOTE', 2.0, 1 UNION ALL
    SELECT 1, 17, 5, 3, 3, 'TORT', 30.0, 1 UNION ALL
    SELECT 2, 6, 1, 6, 5, 'ALAS', 5.1, 1 UNION ALL
    SELECT 2, 7, 4, 5, 5, 'TIRAS', 5.95, 1 UNION ALL
    SELECT 2, 8, 2, 6, 5, 'QUESO', 1.27, 1 UNION ALL
    SELECT 2, 9, 2, 6, 5, 'CREMA', 1.02, 1 UNION ALL
    SELECT 2, 10, 2, 6, 5, 'MANT', 0.68, 1 UNION ALL
    SELECT 2, 11, 3, 4, 5, 'LECH', 2.12, 1 UNION ALL
    SELECT 2, 12, 3, 6, 5, 'JITO', 2.55, 1 UNION ALL
    SELECT 2, 13, 5, 6, 5, 'GRAVY', 1.7, 1 UNION ALL
    SELECT 2, 14, 5, 5, 5, 'BISQ', 34.0, 1 UNION ALL
    SELECT 2, 15, 2, 5, 5, 'HELA', 2.55, 1 UNION ALL
    SELECT 2, 16, 3, 6, 5, 'ELOTE', 1.7, 1 UNION ALL
    SELECT 2, 17, 5, 6, 5, 'TORT', 25.5, 1 UNION ALL
    SELECT 2, 5, 3, 6, 5, 'PURE', 2.0, 1
)
SELECT 100 + (c.suc - 1) * 100 + (c.ins - 1) * 4 + FLOOR((d.d - 1) / 7) + 1,
       c.suc, c.ins, c.prov, c.eq, c.usr, c.pre, FLOOR((d.d - 1) / 7) + 1, d.d,
       ROUND(c.base_dia
             * CASE DAYOFWEEK(@hoy - INTERVAL d.d DAY) WHEN 6 THEN 1.25 WHEN 7 THEN 1.45 WHEN 1 THEN 1.35 ELSE 0.85 END
             * (1 + 0.08 * SIN(d.d * 1.7 + c.ins)), IF(c.ins IN (3, 14, 17), 0, 1))
FROM combos c JOIN dias d ON FLOOR((d.d - 1) / 7) + 1 >= c.desde;

INSERT INTO `lotes` (`id_lote`, `codigo_lote`, `id_insumo`, `id_proveedor`, `id_sucursal`, `id_equipo`, `cantidad_inicial`, `cantidad_actual`, `fecha_recepcion`, `fecha_caducidad`, `estado_lote`, `riesgo_merma`, `id_usuario_registro`)
SELECT `id_lote`,
       CONCAT('LOT-', MIN(`prefijo`), '-', DATE_FORMAT(DATE_SUB(@hoy, INTERVAL `semana` * 7 DAY), '%Y%m%d'), '-H', `id_sucursal`),
       MIN(`id_insumo`), MIN(`id_proveedor`), MIN(`id_sucursal`), MIN(`id_equipo`), SUM(`cantidad`), 0.00,
       DATE_ADD(DATE_SUB(@hoy, INTERVAL `semana` * 7 DAY), INTERVAL 7 HOUR),
       DATE_ADD(DATE_SUB(@hoy, INTERVAL `semana` * 7 DAY), INTERVAL 9 * 86400 + 86399 SECOND),
       'Fresco', 'Sin datos', MIN(`id_usuario`)
FROM `tmp_historial` GROUP BY `id_lote`, `semana`, `id_sucursal`;

-- Entrada de cada lote, a nombre de quien lo recibió
INSERT INTO `movimientos_inventario` (`id_lote`, `id_usuario`, `tipo_movimiento`, `cantidad`, `motivo_merma`, `sugerido_por_fefo`, `fecha_movimiento`)
SELECT `id_lote`, `id_usuario_registro`, 'Entrada', `cantidad_inicial`, 'Recepción del lote', 0, `fecha_recepcion` FROM `lotes`;

INSERT INTO `movimientos_inventario` (`id_lote`, `id_usuario`, `tipo_movimiento`, `cantidad`, `motivo_merma`, `sugerido_por_fefo`, `fecha_movimiento`) VALUES
-- Centro: consumo diario de pollo (lote 7 agotado) y del resto de lotes
(7, 3, 'Consumo', 10.00, NULL, 1, @hoy - INTERVAL 7 DAY + INTERVAL 13 HOUR),
(7, 3, 'Consumo', 10.00, NULL, 1, @hoy - INTERVAL 6 DAY + INTERVAL 13 HOUR),
(7, 3, 'Consumo', 10.00, NULL, 1, @hoy - INTERVAL 5 DAY + INTERVAL 13 HOUR),
(7, 3, 'Consumo', 10.00, NULL, 1, @hoy - INTERVAL 4 DAY + INTERVAL 13 HOUR),
(7, 3, 'Consumo', 10.00, NULL, 1, @hoy - INTERVAL 3 DAY + INTERVAL 13 HOUR),
(7, 3, 'Consumo', 10.00, NULL, 1, @hoy - INTERVAL 2 DAY + INTERVAL 13 HOUR),
(1, 3, 'Consumo', 10.00, NULL, 0, @hoy - INTERVAL 2 DAY + INTERVAL 18 HOUR),
(2, 3, 'Consumo', 15.00, NULL, 1, @hoy - INTERVAL 1 DAY + INTERVAL 13 HOUR),
(1, 3, 'Consumo', 10.00, NULL, 0, @hoy - INTERVAL 1 DAY + INTERVAL 18 HOUR),
(1, 3, 'Merma', 2.00, 'Pieza con el empaque roto al sacarla del refrigerador', 0, @hoy - INTERVAL 1 DAY + INTERVAL 19 HOUR),
(3, 2, 'Merma', 15.00, 'Empaque dañado en la recepción', 0, @hoy - INTERVAL 8 DAY + INTERVAL 11 HOUR),
(4, 3, 'Consumo', 10.00, NULL, 1, @hoy - INTERVAL 2 DAY + INTERVAL 12 HOUR),
(5, 3, 'Consumo', 4.00, NULL, 0, @hoy - INTERVAL 1 DAY + INTERVAL 16 HOUR),
(8, 3, 'Consumo', 3.00, NULL, 1, @hoy - INTERVAL 1 DAY + INTERVAL 14 HOUR),
(9, 3, 'Consumo', 6.00, NULL, 1, @hoy - INTERVAL 2 DAY + INTERVAL 14 HOUR),
(2, 2, 'Ajuste_Descuento', 0.00, 'Descuento autorizado del 10 %', 0, @ahora - INTERVAL 7 HOUR),
(9, 2, 'Donacion', 12.00, CONCAT('Donación DON-', DATE_FORMAT(@ahora - INTERVAL 8 HOUR, '%Y%m%d'), '-001'), 0, @ahora - INTERVAL 5 HOUR),
-- Plaza Galerías: consumo diario de pollo (lote 16 agotado) y del resto de lotes
(16, 5, 'Consumo', 8.00, NULL, 1, @hoy - INTERVAL 6 DAY + INTERVAL 13 HOUR),
(16, 5, 'Consumo', 8.00, NULL, 1, @hoy - INTERVAL 5 DAY + INTERVAL 13 HOUR),
(16, 5, 'Consumo', 8.00, NULL, 1, @hoy - INTERVAL 4 DAY + INTERVAL 13 HOUR),
(16, 5, 'Consumo', 8.00, NULL, 1, @hoy - INTERVAL 3 DAY + INTERVAL 13 HOUR),
(16, 5, 'Consumo', 8.00, NULL, 1, @hoy - INTERVAL 2 DAY + INTERVAL 13 HOUR),
(13, 5, 'Consumo', 10.00, NULL, 1, @hoy - INTERVAL 1 DAY + INTERVAL 13 HOUR),
(13, 5, 'Consumo', 8.00, NULL, 1, @ahora - INTERVAL 3 HOUR),
(14, 5, 'Consumo', 5.00, NULL, 1, @hoy - INTERVAL 1 DAY + INTERVAL 15 HOUR),
(17, 5, 'Consumo', 5.00, NULL, 1, @hoy - INTERVAL 3 DAY + INTERVAL 12 HOUR),
(17, 5, 'Consumo', 5.00, NULL, 1, @hoy - INTERVAL 2 DAY + INTERVAL 12 HOUR),
(17, 5, 'Consumo', 5.00, NULL, 1, @hoy - INTERVAL 1 DAY + INTERVAL 12 HOUR),
(18, 5, 'Merma', 6.00, 'Mal olor al abrir el empaque', 0, @hoy - INTERVAL 2 DAY + INTERVAL 11 HOUR),
(19, 5, 'Consumo', 6.00, NULL, 1, @hoy - INTERVAL 2 DAY + INTERVAL 14 HOUR),
(19, 4, 'Donacion', 6.00, CONCAT('Donación DON-', DATE_FORMAT(@ahora - INTERVAL 30 HOUR, '%Y%m%d'), '-001'), 0, @ahora - INTERVAL 20 HOUR);

-- [v5] Salidas de los lotes de los productos agregados
INSERT INTO `movimientos_inventario` (`id_lote`, `id_usuario`, `tipo_movimiento`, `cantidad`, `motivo_merma`, `sugerido_por_fefo`, `fecha_movimiento`) VALUES
(20, 3, 'Consumo', 9.00, NULL, 1, @ahora - INTERVAL 62 HOUR),
(20, 3, 'Consumo', 9.00, NULL, 1, @ahora - INTERVAL 23 HOUR),
(21, 3, 'Consumo', 6.00, NULL, 1, @ahora - INTERVAL 10 HOUR),
(22, 3, 'Consumo', 10.50, NULL, 1, @ahora - INTERVAL 62 HOUR),
(22, 3, 'Consumo', 10.50, NULL, 1, @ahora - INTERVAL 23 HOUR),
(23, 3, 'Consumo', 1.50, NULL, 1, @ahora - INTERVAL 10 HOUR),
(24, 3, 'Consumo', 1.20, NULL, 1, @ahora - INTERVAL 244 HOUR),
(24, 3, 'Consumo', 1.20, NULL, 1, @ahora - INTERVAL 84 HOUR),
(25, 3, 'Consumo', 1.20, NULL, 1, @ahora - INTERVAL 62 HOUR),
(25, 3, 'Consumo', 1.20, NULL, 1, @ahora - INTERVAL 23 HOUR),
(26, 3, 'Consumo', 2.50, NULL, 1, @ahora - INTERVAL 70 HOUR),
(26, 3, 'Consumo', 2.50, NULL, 1, @ahora - INTERVAL 26 HOUR),
(27, 3, 'Consumo', 2.50, NULL, 1, @ahora - INTERVAL 10 HOUR),
(28, 3, 'Consumo', 3.00, NULL, 1, @ahora - INTERVAL 10 HOUR),
(29, 3, 'Consumo', 1.50, NULL, 1, @ahora - INTERVAL 126 HOUR),
(29, 3, 'Consumo', 1.50, NULL, 1, @ahora - INTERVAL 44 HOUR),
(30, 3, 'Consumo', 2.00, NULL, 1, @ahora - INTERVAL 10 HOUR),
(31, 3, 'Consumo', 60.00, NULL, 1, @ahora - INTERVAL 62 HOUR),
(31, 3, 'Consumo', 60.00, NULL, 1, @ahora - INTERVAL 23 HOUR),
(32, 3, 'Consumo', 3.00, NULL, 1, @ahora - INTERVAL 10 HOUR),
(33, 3, 'Consumo', 2.00, NULL, 1, @ahora - INTERVAL 100 HOUR),
(33, 3, 'Consumo', 2.00, NULL, 1, @ahora - INTERVAL 36 HOUR),
(34, 3, 'Consumo', 30.00, NULL, 1, @ahora - INTERVAL 10 HOUR),
(35, 5, 'Consumo', 5.10, NULL, 1, @ahora - INTERVAL 100 HOUR),
(35, 5, 'Consumo', 5.10, NULL, 1, @ahora - INTERVAL 36 HOUR),
(36, 5, 'Consumo', 5.10, NULL, 1, @ahora - INTERVAL 10 HOUR),
(37, 5, 'Consumo', 6.00, NULL, 1, @ahora - INTERVAL 10 HOUR),
(38, 5, 'Consumo', 1.90, NULL, 1, @ahora - INTERVAL 62 HOUR),
(38, 5, 'Consumo', 1.90, NULL, 1, @ahora - INTERVAL 23 HOUR),
(39, 5, 'Consumo', 1.00, NULL, 1, @ahora - INTERVAL 10 HOUR),
(40, 5, 'Consumo', 0.70, NULL, 1, @ahora - INTERVAL 10 HOUR),
(41, 5, 'Consumo', 2.10, NULL, 1, @ahora - INTERVAL 10 HOUR),
(42, 5, 'Consumo', 2.50, NULL, 1, @ahora - INTERVAL 142 HOUR),
(42, 5, 'Consumo', 2.60, NULL, 1, @ahora - INTERVAL 50 HOUR),
(43, 5, 'Consumo', 2.50, NULL, 1, @ahora - INTERVAL 10 HOUR),
(44, 5, 'Consumo', 2.50, NULL, 1, @ahora - INTERVAL 62 HOUR),
(44, 5, 'Consumo', 2.60, NULL, 1, @ahora - INTERVAL 23 HOUR),
(45, 5, 'Consumo', 34.00, NULL, 1, @ahora - INTERVAL 10 HOUR),
(46, 5, 'Consumo', 3.80, NULL, 1, @ahora - INTERVAL 62 HOUR),
(46, 5, 'Consumo', 3.80, NULL, 1, @ahora - INTERVAL 23 HOUR),
(47, 5, 'Consumo', 2.50, NULL, 1, @ahora - INTERVAL 79 HOUR),
(48, 5, 'Consumo', 1.70, NULL, 1, @ahora - INTERVAL 10 HOUR),
(49, 5, 'Consumo', 25.00, NULL, 1, @ahora - INTERVAL 196 HOUR),
(49, 5, 'Consumo', 26.00, NULL, 1, @ahora - INTERVAL 68 HOUR);

-- [v5] Consumos diarios de los lotes de historial
INSERT INTO `movimientos_inventario` (`id_lote`, `id_usuario`, `tipo_movimiento`, `cantidad`, `motivo_merma`, `sugerido_por_fefo`, `fecha_movimiento`)
SELECT `id_lote`, `id_usuario`, 'Consumo', `cantidad`, NULL, 1, @hoy - INTERVAL `dias_atras` DAY + INTERVAL 13 HOUR
FROM `tmp_historial`;
DROP TEMPORARY TABLE `tmp_historial`;

-- Ejemplos de corrección: un consumo capturado en el lote equivocado se cancela
-- (no se borra) con un movimiento inverso hecho por el supervisor de cada sucursal.
INSERT INTO `movimientos_inventario` (`id_lote`, `id_usuario`, `tipo_movimiento`, `cantidad`, `motivo_merma`, `sugerido_por_fefo`, `fecha_movimiento`) VALUES
(5, 3, 'Consumo', 6.00, NULL, 0, @hoy - INTERVAL 1 DAY + INTERVAL 14 HOUR);
INSERT INTO `movimientos_inventario` (`id_lote`, `id_usuario`, `tipo_movimiento`, `cantidad`, `motivo_merma`, `sugerido_por_fefo`, `id_movimiento_origen`, `fecha_movimiento`) VALUES
(5, 2, 'Cancelacion', 6.00, 'Se capturó en el lote equivocado', 0, LAST_INSERT_ID(), @hoy - INTERVAL 1 DAY + INTERVAL 15 HOUR);
INSERT INTO `movimientos_inventario` (`id_lote`, `id_usuario`, `tipo_movimiento`, `cantidad`, `motivo_merma`, `sugerido_por_fefo`, `fecha_movimiento`) VALUES
(15, 5, 'Consumo', 5.00, NULL, 0, @hoy - INTERVAL 1 DAY + INTERVAL 16 HOUR);
INSERT INTO `movimientos_inventario` (`id_lote`, `id_usuario`, `tipo_movimiento`, `cantidad`, `motivo_merma`, `sugerido_por_fefo`, `id_movimiento_origen`, `fecha_movimiento`) VALUES
(15, 4, 'Cancelacion', 5.00, 'Era del lote anterior (no se siguió el FEFO)', 0, LAST_INSERT_ID(), @hoy - INTERVAL 1 DAY + INTERVAL 17 HOUR);

-- Ejemplos de ajuste por conteo físico en cada sucursal.
INSERT INTO `movimientos_inventario` (`id_lote`, `id_usuario`, `tipo_movimiento`, `cantidad`, `motivo_merma`, `sugerido_por_fefo`, `fecha_movimiento`) VALUES
(4, 2, 'Ajuste', -2.00, 'Conteo físico semanal del congelador: el sistema decía 70 kg y se contaron 68 kg', 0, @hoy - INTERVAL 1 DAY + INTERVAL 19 HOUR),
(17, 4, 'Ajuste', -1.00, 'Conteo físico semanal del congelador: el sistema decía 65 kg y se contaron 64 kg', 0, @hoy - INTERVAL 1 DAY + INTERVAL 20 HOUR);

-- ----------------------------------------------------------------------------
-- 7. Lecturas de temperatura de las últimas 24 h (cada 10 min) del simulador IoT
--    Solo de las sucursales activas (Centro y Plaza Galerías).
--    * Equipo 1 (Centro): falla hace ~20 h (5.8 - 6.4 °C por 30 min), ya resuelta.
--    * Equipo 4 (Galerías): falla actual (últimos 30 min fuera de rango) -> alerta abierta.
--    * Equipo 5 (Galerías): hace ~10 h dejó de enviar lecturas 50 min -> alerta "Sin señal" ya cerrada.
-- ----------------------------------------------------------------------------
INSERT INTO `lecturas_temperatura` (`id_equipo`, `temperatura_registrada`, `fecha_hora_lectura`, `fuera_de_rango`)
WITH RECURSIVE pasos(n) AS (
    SELECT 1 UNION ALL SELECT n + 1 FROM pasos WHERE n < 144
),
valores AS (
    SELECT e.id_equipo, e.temp_min_permitida, e.temp_max_permitida, p.n,
           DATE_SUB(@ahora, INTERVAL p.n * 10 MINUTE) AS momento,
           CASE
               WHEN e.id_equipo = 1 AND p.n BETWEEN 118 AND 121 THEN 5.8 + (121 - p.n) * 0.2
               WHEN e.id_equipo = 4 AND p.n <= 4 THEN 6.6 - p.n * 0.3
               WHEN e.id_equipo = 4 AND p.n BETWEEN 5 AND 7 THEN 3.0 + (7 - p.n) * 0.4
               WHEN e.id_equipo = 3 AND p.n <= 3 THEN 3.3 - (p.n - 1) * 0.35
               WHEN e.tipo_equipo = 'refrigeracion' THEN ROUND(2.4 + 0.9 * SIN(p.n / 7 + e.id_equipo), 1)
               ELSE ROUND(-20.5 + 1.2 * SIN(p.n / 5 + e.id_equipo), 1)
           END AS valor
    FROM equipos_almacenamiento e
    JOIN sucursales s ON s.id_sucursal = e.id_sucursal AND s.activa = 1
    CROSS JOIN pasos p
    WHERE NOT (e.id_equipo = 5 AND p.n BETWEEN 59 AND 63)
)
SELECT id_equipo, valor, momento,
       CASE WHEN valor < temp_min_permitida OR valor > temp_max_permitida THEN 1 ELSE 0 END
FROM valores;

-- [v5] Lecturas de los últimos minutos del equipo 3 (Centro): la temperatura sigue en rango
-- pero sube rápido; con ellas la IA generó el aviso preventivo (alerta 8).
INSERT INTO `lecturas_temperatura` (`id_equipo`, `temperatura_registrada`, `fecha_hora_lectura`, `fuera_de_rango`) VALUES
(3, 3.40, DATE_SUB(@ahora, INTERVAL 7 MINUTE), 0),
(3, 3.50, DATE_SUB(@ahora, INTERVAL 5 MINUTE), 0),
(3, 3.60, DATE_SUB(@ahora, INTERVAL 3 MINUTE), 0),
(3, 3.70, DATE_SUB(@ahora, INTERVAL 1 MINUTE), 0);

-- ----------------------------------------------------------------------------
-- 8. Alertas (RF-010, RF-011) e historial de atención (RF-012)
--    Cada sucursal tiene alertas en distintos estados: abierta, reconocida,
--    en atención y cerrada. El motor agrega solo las de caducidad que falten.
-- ----------------------------------------------------------------------------
INSERT INTO `alertas` (`id_alerta`, `id_sucursal`, `tipo_alerta`, `severidad`, `id_lote`, `id_equipo`, `descripcion`, `estado_alerta`, `fecha_creacion`) VALUES
-- Centro
(1, 1, 'Caducidad', 'Media', 2, NULL, CONCAT('El lote LOT-POLLO-', DATE_FORMAT(@hoy - INTERVAL 6 DAY, '%Y%m%d'), '-02 (Pollo crudo marinado) vence en 48 h.'), 'Reconocida', @ahora - INTERVAL 8 HOUR),
(2, 1, 'Cadena_de_frio', 'Critica', NULL, 1, 'Refrigerador de Pollo Crudo 1 superó los 4.0 °C durante más de 15 min.', 'Cerrada', @ahora - INTERVAL 1205 MINUTE),
(3, 1, 'Caducidad', 'Alta', 3, NULL, CONCAT('El lote LOT-LACT-', DATE_FORMAT(@hoy - INTERVAL 10 DAY, '%Y%m%d'), '-01 (Leche entera) se encuentra VENCIDO. Debe registrarse su baja como merma (RN-005).'), 'Abierta', @hoy - INTERVAL 3 DAY),
-- Plaza Galerías
(4, 2, 'Cadena_de_frio', 'Critica', NULL, 4, 'Refrigerador General superó los 4.0 °C durante más de 15 min.', 'Abierta', @ahora - INTERVAL 10 MINUTE),
(5, 2, 'Caducidad', 'Media', 14, NULL, CONCAT('El lote LOT-LACT-', DATE_FORMAT(@hoy - INTERVAL 5 DAY, '%Y%m%d'), '-22 (Leche entera) vence en 48 h.'), 'En_atencion', @ahora - INTERVAL 18 HOUR),
(6, 2, 'Caducidad', 'Alta', 18, NULL, CONCAT('El lote LOT-PURE-', DATE_FORMAT(@hoy - INTERVAL 6 DAY, '%Y%m%d'), '-21 (Puré de papa) se encuentra VENCIDO. Debe registrarse su baja como merma (RN-005).'), 'Abierta', @hoy),
(7, 2, 'Sin_senal', 'Alta', NULL, 5, 'Congelador Principal no envía lecturas desde hace más de 10 min.', 'Cerrada', @ahora - INTERVAL 620 MINUTE),
-- [v5] Avisos preventivos de la IA (Riesgo de falla de frío)
(8, 1, 'Prediccion_frio', 'Media', NULL, 3, 'Se detectó que la temperatura de Refrigerador de Ensaladas y Lácteos sube 3.5 °C por hora (última lectura 3.7 °C). Si sigue así, saldrá de su rango (4.0 °C) en unos 5 min. Revisa la puerta, el empaque y el motor.', 'Abierta', @ahora - INTERVAL 1 MINUTE),
(9, 2, 'Prediccion_frio', 'Media', NULL, 4, 'Se detectó que la temperatura de Refrigerador General sube 2.4 °C por hora (última lectura 3.8 °C). Si sigue así, saldrá de su rango (4.0 °C) en unos 5 min. Revisa la puerta, el empaque y el motor.', 'Cerrada', @ahora - INTERVAL 50 MINUTE);

INSERT INTO `historial_atencion_alertas` (`id_alerta`, `id_usuario`, `accion_tomada`, `comentario`, `fecha_registro`) VALUES
(1, 2, 'Reconocer', 'Se dará salida primero a este lote (FEFO) y se pidió autorizar descuento.', @ahora - INTERVAL 450 MINUTE),
(2, 2, 'Reconocer', 'Alerta detectada. Revisando empaque del motor del refrigerador.', @ahora - INTERVAL 1200 MINUTE),
(2, 2, 'Atender', 'Técnico de mantenimiento en camino. Productos reubicados temporalmente.', @ahora - INTERVAL 1185 MINUTE),
(2, 2, 'Cerrar', 'Se cambió el empaque; temperatura estable. Lotes revisados y liberados.', @ahora - INTERVAL 1110 MINUTE),
(5, 4, 'Reconocer', 'Lote revisado: buen estado. Se propone donar una parte.', @ahora - INTERVAL 17 HOUR),
(5, 4, 'Atender', 'Propuesta de donación enviada al Banco de Alimentos; el resto se usará hoy.', @ahora - INTERVAL 3 HOUR),
(7, 4, 'Reconocer', 'El sensor del congelador se desconectó al limpiar la cocina.', @ahora - INTERVAL 610 MINUTE),
(7, 4, 'Cerrar', 'Sensor conectado de nuevo; las lecturas llegan normal y la temperatura no subió.', @ahora - INTERVAL 585 MINUTE),
(9, 4, 'Reconocer', 'Aviso de la IA recibido: se revisa la puerta del refrigerador.', @ahora - INTERVAL 48 MINUTE),
(9, 4, 'Cerrar', 'La puerta cerraba bien; la falla es del compresor. Se atiende en la alerta de cadena de frío.', @ahora - INTERVAL 30 MINUTE);

-- ----------------------------------------------------------------------------
-- 9. Descuentos (RF-014) y donaciones (RF-015)
--    El motor agrega solo las sugerencias PENDIENTES (10 % o 25 %) al arrancar.
-- ----------------------------------------------------------------------------
INSERT INTO `sugerencias_descuento` (`id_lote`, `porcentaje_sugerido`, `estado_autorizacion`, `id_supervisor_autoriza`, `motivo_rechazo`, `fecha_sugerencia`, `fecha_respuesta`) VALUES
(2, 10.00, 'Autorizado', 2, NULL, @ahora - INTERVAL 8 HOUR, @ahora - INTERVAL 7 HOUR),
(19, 10.00, 'Rechazado', 4, 'Se donará una parte al Comedor Comunitario Gaviotas', @ahora - INTERVAL 32 HOUR, @ahora - INTERVAL 31 HOUR);

INSERT INTO `propuestas_donacion` (`id_donacion`, `folio_donacion`, `id_banco`, `id_supervisor`, `estado_propuesta`, `fecha_propuesta`, `fecha_confirmacion`) VALUES
-- Centro: una ya entregada y una por confirmar
(1, CONCAT('DON-', DATE_FORMAT(@ahora - INTERVAL 8 HOUR, '%Y%m%d'), '-001'), 1, 2, 'Confirmada', @ahora - INTERVAL 8 HOUR, @ahora - INTERVAL 5 HOUR),
(2, CONCAT('DON-', DATE_FORMAT(@ahora - INTERVAL 8 HOUR, '%Y%m%d'), '-002'), 1, 2, 'Propuesta', @ahora - INTERVAL 6 HOUR, NULL),
-- Plaza Galerías: una ya entregada y una por confirmar
(3, CONCAT('DON-', DATE_FORMAT(@ahora - INTERVAL 30 HOUR, '%Y%m%d'), '-001'), 2, 4, 'Confirmada', @ahora - INTERVAL 30 HOUR, @ahora - INTERVAL 20 HOUR),
(4, CONCAT('DON-', DATE_FORMAT(@ahora - INTERVAL 8 HOUR, '%Y%m%d'), '-003'), 1, 4, 'Propuesta', @ahora - INTERVAL 3 HOUR, NULL);

INSERT INTO `detalle_donacion_lotes` (`id_donacion`, `id_lote`, `cantidad_donada`) VALUES
(1, 9, 12.00),
(2, 2, 10.00),
(3, 19, 6.00),
(4, 14, 8.00);

-- ----------------------------------------------------------------------------
-- 10. Bitácora (RNF-011): carga inicial y algunos ejemplos de cada sucursal
-- ----------------------------------------------------------------------------
INSERT INTO `bitacora_auditoria` (`id_usuario`, `tabla_afectada`, `operacion`, `detalles`, `origen`, `fecha_registro`) VALUES
(NULL, 'todas', 'INSERT', 'Carga inicial de datos ficticios de prueba (script 02_datos_prueba.sql)', NULL, @ahora - INTERVAL 1 SECOND),
(3, 'usuarios', 'LOGIN', 'Inicio de sesión', 'Escritorio', @ahora - INTERVAL 26 HOUR),
(3, 'lotes', 'INSERT', 'Entrada del lote de ensalada de col (40 piezas)', 'Escritorio', @ahora - INTERVAL 26 HOUR + INTERVAL 5 MINUTE),
(3, 'reportes', 'DENEGADO', 'Intento de abrir Reportes sin permiso', 'Escritorio', @ahora - INTERVAL 25 HOUR),
(2, 'movimientos_inventario', 'INSERT', 'Cancelación de un consumo de 6 piezas: se capturó en el lote equivocado', 'Escritorio', @ahora - INTERVAL 24 HOUR),
(2, 'sugerencias_descuento', 'UPDATE', 'Descuento del 10 % autorizado', 'Navegador', @ahora - INTERVAL 7 HOUR),
(2, 'propuestas_donacion', 'UPDATE', 'Donación confirmada: 12 piezas de ensalada de col', 'Navegador', @ahora - INTERVAL 5 HOUR),
(5, 'usuarios', 'LOGIN_FALLIDO', 'Contraseña incorrecta (quedan 2 intentos)', 'Navegador', @ahora - INTERVAL 27 HOUR),
(5, 'usuarios', 'LOGIN', 'Inicio de sesión', 'Navegador', @ahora - INTERVAL 27 HOUR + INTERVAL 1 MINUTE),
(4, 'movimientos_inventario', 'INSERT', 'Cancelación de un consumo de 5 kg: era del lote anterior', 'Escritorio', @ahora - INTERVAL 23 HOUR),
(4, 'sugerencias_descuento', 'UPDATE', 'Descuento del 10 % rechazado: se donará una parte', 'Escritorio', @ahora - INTERVAL 31 HOUR),
(4, 'propuestas_donacion', 'UPDATE', 'Donación confirmada: 6 piezas de ensalada de col', 'Escritorio', @ahora - INTERVAL 20 HOUR);
