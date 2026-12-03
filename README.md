# Mugiwarapp Analytics | One Piece TCG

Base de datos relacional en **MySQL / MariaDB** para analizar el metajuego de *One Piece Card Game*: catálogo de cartas, mazos de usuario, resultados de torneos asiáticos y reglas del reglamento aplicadas en el propio motor.

> Todos los datos de usuarios y jugadores de este repositorio son **ficticios o anonimizados**. Las cartas y el catálogo son datos públicos del juego.

## Estructura del repositorio

```
.
├── sql/                          # Base de datos (ejecutar en orden)
│   ├── 01_schema_creation.sql    # Esquema: 21 tablas, claves y restricciones
│   ├── 02_seed_catalog.sql       # Catálogo de cartas, colores, tipos, torneos (datos públicos)
│   ├── 03_seed_sample_data.sql   # Datos de ejemplo anonimizados
│   ├── 04_triggers.sql           # Reglas del reglamento en INSERT y UPDATE, auditoría
│   ├── 05_views.sql              # Vistas analíticas y de documentación
│   ├── 06_functions_procedures_events.sql
│   └── 07_queries_examples.sql   # Consultas de ejemplo (solo lectura)
├── scripts/
│   └── ingest_tournaments.py     # Carga resultados de torneos desde un CSV
├── data/
│   └── torneos_ejemplo.csv       # Plantilla con un mazo de ejemplo
├── docs/
│   ├── erd_diagram.png           # Modelo entidad-relación del esquema actual
│   └── powerbi.md                # Conexión de Power BI
├── requirements.txt
└── README.md
```

## Instalación de la base de datos

Requisitos: MySQL 8.0+ o MariaDB 10.5+ (probado con MariaDB 10.11).

Ejecuta los scripts **en este orden**:

```bash
mysql -u <usuario> -p < sql/01_schema_creation.sql
mysql -u <usuario> -p < sql/02_seed_catalog.sql
mysql -u <usuario> -p < sql/03_seed_sample_data.sql
mysql -u <usuario> -p < sql/04_triggers.sql
mysql -u <usuario> -p < sql/05_views.sql
mysql -u <usuario> -p < sql/06_functions_procedures_events.sql
mysql -u <usuario> -p < sql/07_queries_examples.sql   # opcional
```

Los datos se cargan **antes** de los triggers, para que la carga inicial no quede bloqueada por las reglas.

**Limpieza diaria del histórico:** el evento `backup_maintenance_event` necesita el planificador activo:

```sql
SET GLOBAL event_scheduler = ON;
```

**Reconstruir desde cero:** el esquema no borra nada. Si quieres empezar de nuevo, ejecuta antes `DROP DATABASE IF EXISTS mugiwarapp;` tú mismo.

## Ingesta de torneos

`scripts/ingest_tournaments.py` lee un CSV (una fila por mazo ganador) y carga torneos, jugadores, resultados y mazos.

```bash
pip install -r requirements.txt
export MYSQL_USER=<usuario> MYSQL_PASSWORD=<contraseña> MYSQL_DATABASE=mugiwarapp
python scripts/ingest_tournaments.py data/torneos_ejemplo.csv --dry-run   # valida sin escribir
python scripts/ingest_tournaments.py data/torneos_ejemplo.csv
```

Columnas del CSV: `tournament_name`, `tournament_date`, `points`, `format_name`, `player_name`, `leader_code`, `deck`. En `deck` va la lista `CODIGO:cantidad;CODIGO:cantidad`, que incluye al líder con cantidad 1.

- Cada fila va en su propia transacción: si una falla, las demás siguen.
- Reejecutar el mismo archivo no duplica datos: las filas ya cargadas se omiten.
- Si el mazo no suma 51 cartas, avisa pero lo carga.

## Conexión con Power BI

Ver [`docs/powerbi.md`](docs/powerbi.md). Usa un usuario de solo lectura; las credenciales nunca van al repositorio.

## Contenido de la base de datos

| Elemento | Cantidad | Detalle |
|---|---|---|
| Tablas | 21 | Catálogo, usuarios, mazos, jugadores, torneos e histórico |
| Vistas | 8 | Rankings, mazos ganadores, colección y documentación |
| Triggers | 10 | Reglas en INSERT y UPDATE, más auditoría de mazos |
| Funciones | 2 | `impact_ratio`, `complete_collection_ratio` |
| Procedimientos | 2 | `deck_validator`, `backup_maintenance` |
| Eventos | 1 | Limpieza diaria del histórico |

Datos de ejemplo: 1.801 cartas (incluida la carta marcadora `99999`), 898 jugadores, 1.600 registros de victorias, 218 mazos ganadores y 6 usuarios con 15 mazos.

## Reglas de negocio (triggers)

| Regla | Dónde | Comportamiento |
|---|---|---|
| Máximo de copias | `max4copies`, `max4copies_upd` | Legal: 4 · Restricted: 1 · Banned: 0 · Unlimited/unknown: sin límite. |
| Máximo 51 cartas | `user_deck_plus_51`, `user_deck_plus_51_upd` | El total del mazo no puede superar 51. |
| Color del líder | `trg_check_card_color_match`, `_upd` | La carta debe compartir al menos un color con el líder. |
| Auditoría | `before_user_deck_insert`, `user_deck_header_backup`, `deck_detail_backup`, `deck_detail_delete_backup` | Fecha de creación y copias del mazo antes de modificar o borrar. |

Las reglas se aplican en INSERT y en UPDATE. Las restricciones de copias y de color se evalúan con el estado legal y los colores de la carta, no con IDs fijos.

## Funciones y procedimientos

- **`impact_ratio(carta)`**: porcentaje (0-100) de mazos ganadores que incluyen la carta.
- **`complete_collection_ratio(usuario)`**: porcentaje (0-100) de playsets completos del catálogo. Cada carta necesita 1 copia si es Leader y 4 en el resto; el valor suma el mínimo entre lo poseído y lo necesario.
- **`deck_validator(mazo)`**: devuelve una fila con tres comprobaciones: 51 cartas, cartas `Banned` y cartas de rotaciones caducadas. Lanza error si el mazo no existe.
- **`backup_maintenance()`**: borra el histórico con más de 32 días.

Ejemplo:

```sql
CALL deck_validator(6);
SELECT impact_ratio(1361) AS presencia_pct;
```

## Vistas principales

- **`top_leaders`**: top 10 de líderes por puntos de torneo (puntos del torneo por cada victoria).
- **`top_players`**: top 25 de jugadores por puntos, sin equipos genéricos.
- **`top_decks_view`**: hasta 5 mazos ganadores por cada uno de los 10 líderes principales.
- **`collection_user_view`**: cartas poseídas frente a playset necesario por usuario.
- **`leader_list`**, **`INFOTABLAS`**, **`REGISTROSTABLAS`**, **`estructurabbdd`**: catálogo de líderes y documentación de la base.

## Seguridad

- **No hay usuarios ni contraseñas en el repositorio.** Los roles y cuentas de MySQL se gestionan fuera del repo.
- Las contraseñas de `user_table` deben guardarse como hash (bcrypt o argon2, generado por la aplicación). Los datos de ejemplo usan hashes SHA-256 de cadenas demo (`demo-only-<id>`): no son válidos en producción.
- Los nombres de jugadores de torneo están sustituidos por pseudónimos (`Player 001`…). Están en la tabla `players`.

## Pruebas

Para comprobar la instalación, ejecuta:

```sql
SELECT * FROM top_leaders LIMIT 5;
CALL deck_validator(1);       -- debería devolver OK en las 51 cartas
```

Se han verificado estos casos en una base limpia:

- El ranking de líderes coincide con la suma real de puntos de sus victorias.
- `impact_ratio` y `complete_collection_ratio` devuelven valores entre 0 y 100.
- `deck_validator` valida el mazo que recibe.
- Un UPDATE que supera 4 copias, 51 cartas o los colores del líder se rechaza.
- Una carta con dos colores basta con que comparta uno con el líder para poder añadirse.
- Borrar un mazo funciona aunque tenga histórico, y el histórico se guarda con precisión de microsegundos.

## Cambios respecto a la versión anterior

- `impact_ratio` era una suma de cantidades dividida entre filas (los valores sumaban ~317%); ahora es el porcentaje de mazos que contienen la carta.
- `top_leaders` multiplicaba el ID del torneo por sus puntos; ahora suma los puntos de cada victoria.
- `complete_collection_ratio` estaba invertido (necesarias/poseídas); ahora mide playsets completos y queda acotado a 0-100.
- `deck_validator` validaba un mazo arbitrario; ahora valida el mazo que recibe.
- Los triggers de regla solo funcionaban en INSERT; ahora también en UPDATE.
- La regla de color comparaba solo el primer color de la carta; ahora basta con que coincida uno.
- La regla de copias aplica también Restricted (1 copia) y Banned (0).
- Un histórico de mazo con FK a la tabla viva impedía borrar mazos durante 32 días; ahora es independiente.
- La validación de email rechazaba `nombre.apellido@dominio.com`.
- La base usa utf8mb4, necesaria para nombres con kanji y emojis.
- Los nombres de jugador pasaron de texto repetido a la tabla `players`.
- Tres cartas Banned de los mazos de ejemplo se sustituyeron por cartas Legal del mismo color.
- Las claves de torneos, jugadores, mazos ganadores y victorias son autoincrementales, para la ingesta.
- Los scripts están en `sql/`, el diagrama en `docs/` y la ingesta en `scripts/`.
- Se ha eliminado la columna `full_type`, que daba NULL en casi todas las cartas.

## Pendiente

Ninguno de los puntos abiertos de la revisión anterior queda pendiente en este repositorio. Quedan como trabajo futuro, fuera del alcance del proyecto actual:

- Obtener una fuente automática de resultados de torneos (la ingesta hoy lee CSV).
- Programar la actualización de Power BI en el servicio.

---
*Autor: Chaim D. Medina Castilla*
*Portfolio de Data Analytics*
