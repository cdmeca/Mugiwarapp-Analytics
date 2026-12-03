# Conectar Power BI a Mugiwarapp Analytics

Power BI Desktop puede leer la base directamente con el conector nativo de MySQL, que también funciona con MariaDB.

## 1. Crear un usuario de solo lectura

No guardes credenciales en el repositorio. Crea un usuario dedicado en tu servidor, con permisos de lectura sobre la base `mugiwarapp`:

```sql
CREATE USER 'powerbi_reader'@'localhost' IDENTIFIED BY '<contraseña-fuerte>';
GRANT SELECT ON mugiwarapp.* TO 'powerbi_reader'@'localhost';
```

## 2. Conectar desde Power BI Desktop

1. Abre **Obtener datos** y elige **Base de datos MySQL**.
2. Servidor: `localhost` (o la IP del servidor). Base de datos: `mugiwarapp`.
3. Modo de conectividad: **Importar** (recomendado para este volumen de datos).
4. Autenticación: **Base de datos**, con el usuario `powerbi_reader`.

## 3. Tablas y vistas recomendadas

| Objeto | Uso |
|---|---|
| `top_leaders` | Ranking de líderes por puntos de torneo |
| `top_players` | Ranking de jugadores |
| `top_decks_view` | Mazos ganadores de los líderes principales |
| `collection_user_view` | Colección por usuario |
| `winner_decks`, `winner_deck_detail`, `meta_winners`, `players`, `tournaments` | Modelo para medidas propias |
| `cardlist`, `card_colour`, `card_type`, `card_rarity` | Dimensiones de cartas |

Crea relaciones según `docs/erd_diagram.png`. Las claves foráneas ya están definidas en la base, así que Power BI suele detectarlas al importar.

## 4. Actualizar los datos

Power BI no ejecuta la ingesta. Después de cargar nuevos torneos con `scripts/ingest_tournaments.py`, pulsa **Actualizar** en Power BI Desktop, o programa la actualización en el servicio de Power BI con una puerta de enlace local.
