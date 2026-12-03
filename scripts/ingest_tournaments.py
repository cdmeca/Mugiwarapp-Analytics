#!/usr/bin/env python3
"""
Ingesta de resultados de torneos en Mugiwarapp Analytics.

Lee un CSV en UTF-8 (una fila por mazo ganador) y lo inserta en:
  tournaments, players, meta_winners, winner_decks y winner_deck_detail.

Columnas del CSV (cabecera obligatoria):
  tournament_name   nombre del torneo (si no existe, se crea)
  tournament_date   fecha YYYY-MM-DD del resultado
  points            puntos del torneo (solo se usan al crear el torneo)
  format_name       formato existente en format_game (p. ej. "East")
  player_name       jugador ganador (si no existe, se crea)
  leader_code       código de carta del líder, p. ej. OP05-002
  deck              lista del mazo: "CODIGO:cantidad;CODIGO:cantidad"
                    debe incluir el líder con cantidad 1; el total ideal es 51

Cada fila se inserta en su propia transacción. Las filas ya cargadas
(mismo torneo, fecha, jugador y líder) se omiten, así que puedes reejecutar el
mismo archivo sin duplicar datos.

Configuración por variables de entorno:
  MYSQL_HOST (127.0.0.1) · MYSQL_PORT (3306) · MYSQL_USER · MYSQL_PASSWORD
  MYSQL_DATABASE (mugiwarapp)

Uso:
  python scripts/ingest_tournaments.py data/torneos_ejemplo.csv --dry-run
  python scripts/ingest_tournaments.py data/torneos_ejemplo.csv
"""
import argparse
import csv
import os
import sys
from datetime import date

import pymysql

REQUIRED = ["tournament_name", "tournament_date", "points", "format_name",
            "player_name", "leader_code", "deck"]
DECK_SIZE = 51


class RowError(Exception):
    """Error de validación de una fila: se salta la fila y se sigue."""


def parse_deck(text):
    cards = []
    for item in filter(None, (x.strip() for x in text.split(";"))):
        try:
            code, qty = item.split(":")
            cards.append((code.strip(), int(qty)))
        except ValueError as exc:
            raise RowError(f"formato de deck no válido: '{item}'") from exc
    if not cards:
        raise RowError("deck vacío")
    return cards


def get_or_create_tournament(cur, name, points):
    cur.execute("SELECT pk_tournament FROM tournaments WHERE name_tournament = %s", (name,))
    row = cur.fetchone()
    if row:
        return row[0]
    cur.execute("INSERT INTO tournaments (name_tournament, points_by_tournament) VALUES (%s, %s)",
                (name, points))
    return cur.lastrowid


def get_or_create_player(cur, name):
    cur.execute("SELECT pk_player FROM players WHERE player_name = %s", (name,))
    row = cur.fetchone()
    if row:
        return row[0]
    cur.execute("INSERT INTO players (player_name) VALUES (%s)", (name,))
    return cur.lastrowid


def lookup_one(cur, sql, args, what):
    cur.execute(sql, args)
    row = cur.fetchone()
    if not row:
        raise RowError(f"{what} no existe: {args[0]}")
    return row[0]


def ingest_row(conn, row, dry_run):
    cur = conn.cursor()
    deck = parse_deck(row["deck"])
    total = sum(q for _, q in deck)
    if total != DECK_SIZE:
        print(f"  aviso: el mazo suma {total} cartas (se esperan {DECK_SIZE})", file=sys.stderr)

    fmt = lookup_one(cur, "SELECT pk_format FROM format_game WHERE format_name = %s",
                     (row["format_name"],), "formato")
    leader = lookup_one(cur, "SELECT pk_card FROM cardlist WHERE card_code = %s",
                        (row["leader_code"],), "líder")
    card_ids = []
    for code, qty in deck:
        card_ids.append((lookup_one(cur, "SELECT pk_card FROM cardlist WHERE card_code = %s",
                                    (code,), "carta"), qty))
    if leader not in [c for c, _ in card_ids]:
        raise RowError("el líder debe aparecer en el deck con cantidad 1")
    try:
        played_on = date.fromisoformat(row["tournament_date"])
    except ValueError as exc:
        raise RowError(f"fecha no válida: {row['tournament_date']}") from exc

    if dry_run:
        return "simulado"

    tournament = get_or_create_tournament(cur, row["tournament_name"], int(row["points"]))
    player = get_or_create_player(cur, row["player_name"])

    cur.execute("""SELECT 1 FROM meta_winners
                   WHERE fk_tournament = %s AND fk_player = %s AND winner_date = %s AND fk_card = %s""",
                (tournament, player, played_on, leader))
    if cur.fetchone():
        return "omitido (ya existe)"

    cur.execute("INSERT INTO meta_winners (fk_tournament, fk_player, winner_date, fk_card) VALUES (%s,%s,%s,%s)",
                (tournament, player, played_on, leader))
    cur.execute("INSERT INTO winner_decks (fk_format, winner_date, fk_tournament, fk_player) VALUES (%s,%s,%s,%s)",
                (fmt, played_on, tournament, player))
    deck_id = cur.lastrowid
    cur.executemany("INSERT INTO winner_deck_detail (fk_winner_deck, fk_card, amount) VALUES (%s,%s,%s)",
                    [(deck_id, card, qty) for card, qty in card_ids])
    return f"insertado (mazo {deck_id})"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv_path")
    parser.add_argument("--dry-run", action="store_true", help="valida sin escribir nada")
    args = parser.parse_args()

    conn = pymysql.connect(
        host=os.getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.environ["MYSQL_USER"],
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "mugiwarapp"),
        charset="utf8mb4",
        autocommit=False,
    )
    ok = skipped = failed = 0
    try:
        with open(args.csv_path, newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
            if missing:
                sys.exit(f"Faltan columnas en el CSV: {', '.join(missing)}")
            for line_no, row in enumerate(reader, start=2):
                try:
                    result = ingest_row(conn, row, args.dry_run)
                    if args.dry_run:
                        conn.rollback()
                    else:
                        conn.commit()
                    if result.startswith("omitido"):
                        skipped += 1
                    else:
                        ok += 1
                    print(f"línea {line_no}: {result}")
                except RowError as exc:
                    conn.rollback()
                    failed += 1
                    print(f"línea {line_no}: ERROR - {exc}", file=sys.stderr)
                except pymysql.MySQLError as exc:
                    conn.rollback()
                    failed += 1
                    print(f"línea {line_no}: ERROR de base de datos - {exc}", file=sys.stderr)
    finally:
        conn.close()
    print(f"\nResumen: {ok} procesadas, {skipped} omitidas, {failed} con error"
          + (" (dry-run, nada escrito)" if args.dry_run else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
