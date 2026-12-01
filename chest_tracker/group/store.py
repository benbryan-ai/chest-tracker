"""SQLite storage for chest counts."""

import sqlite3
from pathlib import Path


class Store:
    def __init__(self, path: Path | str):
        self.db = sqlite3.connect(path)
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY,
                player TEXT NOT NULL COLLATE NOCASE,
                amount INTEGER NOT NULL,
                ts INTEGER NOT NULL,
                message_id INTEGER UNIQUE
            );
            CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS matches (
                id INTEGER PRIMARY KEY,
                player TEXT NOT NULL COLLATE NOCASE,
                start INTEGER NOT NULL,
                chests INTEGER NOT NULL,
                opened INTEGER NOT NULL,
                broken INTEGER NOT NULL,
                treasures INTEGER NOT NULL,
                UNIQUE (player, start)
            );
            CREATE TABLE IF NOT EXISTS spots (
                player TEXT NOT NULL COLLATE NOCASE,
                start INTEGER NOT NULL,
                idx INTEGER NOT NULL,
                x INTEGER NOT NULL,
                y INTEGER NOT NULL,
                PRIMARY KEY (player, start, idx)
            );
            CREATE TABLE IF NOT EXISTS fortnite (
                player TEXT NOT NULL COLLATE NOCASE,
                window TEXT NOT NULL,
                wins INTEGER NOT NULL,
                kills INTEGER NOT NULL,
                matches INTEGER NOT NULL,
                kd REAL NOT NULL,
                minutes INTEGER NOT NULL,
                PRIMARY KEY (player, window)
            );
            """
        )
        self.db.commit()

    @classmethod
    def read_only(cls, path: Path) -> "Store":
        """Open for reading alongside the bot's connection, without taking any write lock."""
        store = cls.__new__(cls)
        store.db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
        return store

    def record_message(self, message_id: int, player: str, amount: int, ts: int) -> bool:
        """Save a tracker message. Returns False if it was already counted."""
        cursor = self.db.execute(
            "INSERT OR IGNORE INTO events (player, amount, ts, message_id) VALUES (?, ?, ?, ?)",
            (player, amount, ts, message_id),
        )
        self.db.commit()
        return cursor.rowcount == 1

    def record_match(self, player: str, start: int, chests: int, opened: int, broken: int, treasures: int) -> None:
        """Save a finished match. The same player's match at the same start time is replaced (a later, exact count)."""
        self.db.execute(
            """
            INSERT INTO matches (player, start, chests, opened, broken, treasures) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (player, start) DO UPDATE SET
                chests = excluded.chests, opened = excluded.opened,
                broken = excluded.broken, treasures = excluded.treasures
            """,
            (player, start, chests, opened, broken, treasures),
        )
        self.db.commit()

    def record_spots(self, player: str, start: int, offset: int, points: list[tuple[int, int]]) -> None:
        """Save a chunk of a match's chest positions. The first chunk replaces whatever was saved for that match."""
        if offset == 0:
            self.db.execute("DELETE FROM spots WHERE player = ? AND start = ?", (player, start))
        self.db.executemany(
            "INSERT OR REPLACE INTO spots (player, start, idx, x, y) VALUES (?, ?, ?, ?, ?)",
            [(player, start, offset + i, x, y) for i, (x, y) in enumerate(points)],
        )
        self.db.commit()

    def spot_points(self, since: int | None = None, limit: int = 30000) -> list[tuple[str, int, int, int]]:
        """(player, match start, x, y) for the group's shared chest positions, newest matches first."""
        rows = self.db.execute(
            "SELECT player, start, x, y FROM spots WHERE start >= ? ORDER BY start DESC, idx LIMIT ?",
            (since or 0, limit),
        ).fetchall()
        return [tuple(r) for r in rows]

    def record_fortnite(self, player: str, window: str, wins: int, kills: int, matches: int, kd: float,
                        minutes: int) -> None:
        """Keep a player's latest Fortnite numbers for a window ("lifetime" or "season")."""
        self.db.execute(
            """
            INSERT INTO fortnite (player, window, wins, kills, matches, kd, minutes) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (player, window) DO UPDATE SET wins = excluded.wins, kills = excluded.kills,
                matches = excluded.matches, kd = excluded.kd, minutes = excluded.minutes
            """,
            (player, window, wins, kills, matches, kd, minutes),
        )
        self.db.commit()

    def fortnite_stats(self, window: str) -> list[dict]:
        rows = self.db.execute(
            "SELECT player, wins, kills, matches, kd, minutes FROM fortnite WHERE window = ?", (window,)
        ).fetchall()
        return [
            {"name": name, "wins": wins, "kills": kills, "matches": matches, "kd": kd, "minutes": minutes,
             "winrate": (100.0 * wins / matches) if matches else 0.0}
            for name, wins, kills, matches, kd, minutes in rows
        ]

    def player_stats(self, since: int | None = None) -> list[dict]:
        """Everyone's numbers since a Unix time (None = all time), one row per player.

        All-time chests come from the running total, which includes corrections and imports;
        for a period they are the chests in that period's matches.
        """
        rows = {}
        found = self.db.execute(
            """
            SELECT player, COUNT(*), SUM(chests), MAX(chests), SUM(opened), SUM(broken), SUM(treasures)
            FROM matches WHERE start >= ? GROUP BY player
            """,
            (since or 0,),
        ).fetchall()
        for name, matches, chests, best, opened, broken, treasures in found:
            rows[name.lower()] = {
                "name": name, "chests": chests, "matches": matches, "best": best,
                "opened": opened, "broken": broken, "treasures": treasures,
            }
        if since is None:
            for name, total in self.db.execute("SELECT player, SUM(amount) FROM events GROUP BY player").fetchall():
                row = rows.setdefault(name.lower(), {
                    "name": name, "matches": 0, "best": 0, "opened": 0, "broken": 0, "treasures": 0,
                })
                row["chests"] = max(0, total)
        return list(rows.values())

    def add_manual(self, player: str, amount: int, ts: int) -> None:
        self.db.execute(
            "INSERT INTO events (player, amount, ts) VALUES (?, ?, ?)", (player, amount, ts)
        )
        self.db.commit()

    def get_last_message_id(self) -> int | None:
        row = self.db.execute("SELECT value FROM meta WHERE key = 'last_message_id'").fetchone()
        return row[0] if row else None

    def set_last_message_id(self, message_id: int) -> None:
        # Kept apart from events so a /reset can't make old messages count again.
        self.db.execute(
            """
            INSERT INTO meta (key, value) VALUES ('last_message_id', ?)
            ON CONFLICT (key) DO UPDATE SET value = max(value, excluded.value)
            """,
            (message_id,),
        )
        self.db.commit()

    def total(self, player: str | None = None) -> int:
        return self._sum("", player)

    def today(self, player: str | None = None) -> int:
        return self._sum(
            "date(ts, 'unixepoch', 'localtime') = date('now', 'localtime')", player
        )

    def _sum(self, condition: str, player: str | None) -> int:
        clauses = [condition] if condition else []
        params = []
        if player is not None:
            clauses.append("player = ?")
            params.append(player)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return self.db.execute(f"SELECT COALESCE(SUM(amount), 0) FROM events {where}", params).fetchone()[0]

    def leaderboard(self, limit: int = 10) -> list[tuple[str, int]]:
        return self.db.execute(
            """
            SELECT player, SUM(amount) AS chests FROM events
            GROUP BY player ORDER BY chests DESC, player LIMIT ?
            """,
            (limit,),
        ).fetchall()

    def reset_player(self, player: str) -> int:
        cursor = self.db.execute("DELETE FROM events WHERE player = ?", (player,))
        self.db.execute("DELETE FROM matches WHERE player = ?", (player,))
        self.db.execute("DELETE FROM fortnite WHERE player = ?", (player,))
        self.db.commit()
        return cursor.rowcount
