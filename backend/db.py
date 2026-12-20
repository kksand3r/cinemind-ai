"""SQLite database layer for CineClub Studio."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import settings

class DatabaseUnavailableError(RuntimeError):
    """Raised when the external SQLite data source is unreachable or disabled."""

def _utc_now() -> datetime:
    return datetime.now(timezone.utc)

def _iso_now() -> str:
    return _utc_now().isoformat(timespec="seconds")

def get_db_path(db_path: Path | None = None) -> Path:
    return db_path if db_path is not None else settings.effective_db_path

@contextmanager
def connect(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    if settings.force_db_down:
        raise DatabaseUnavailableError("База даних тимчасово недоступна (режим симуляції збою).")
    path = get_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def init_schema(db_path: Path | None = None) -> None:
    with connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS movies (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                original_title TEXT NOT NULL,
                director TEXT NOT NULL,
                year INTEGER NOT NULL,
                duration_min INTEGER NOT NULL,
                rating REAL NOT NULL,
                age_rating TEXT NOT NULL,
                genres_json TEXT NOT NULL,
                mood_tags_json TEXT NOT NULL,
                format_tags_json TEXT NOT NULL,
                no_spoiler_pitch TEXT NOT NULL,
                spoiler_notes TEXT NOT NULL,
                spoiler_keywords_json TEXT NOT NULL,
                similar_titles_json TEXT NOT NULL,
                poster_gradient TEXT NOT NULL,
                accent_color TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS halls (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                hall_type TEXT NOT NULL,
                rows_count INTEGER NOT NULL,
                seats_per_row INTEGER NOT NULL,
                description TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS screenings (
                id TEXT PRIMARY KEY,
                movie_id TEXT NOT NULL REFERENCES movies(id) ON DELETE CASCADE,
                hall_id TEXT NOT NULL REFERENCES halls(id) ON DELETE CASCADE,
                show_date TEXT NOT NULL,
                show_time TEXT NOT NULL,
                format TEXT NOT NULL,
                language TEXT NOT NULL,
                price_uah INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN ('scheduled', 'cancelled')),
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS bookings (
                id TEXT PRIMARY KEY,
                action_id TEXT NOT NULL UNIQUE,
                screening_id TEXT NOT NULL REFERENCES screenings(id) ON DELETE CASCADE,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                seats_json TEXT NOT NULL,
                total_price_uah INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'confirmed' CHECK(status IN ('confirmed', 'cancelled')),
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS booked_seats (
                screening_id TEXT NOT NULL REFERENCES screenings(id) ON DELETE CASCADE,
                seat_code TEXT NOT NULL,
                booking_id TEXT NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
                PRIMARY KEY (screening_id, seat_code)
            );

            CREATE TABLE IF NOT EXISTS pending_actions (
                action_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                screening_id TEXT NOT NULL REFERENCES screenings(id) ON DELETE CASCADE,
                seats_json TEXT NOT NULL,
                total_price_uah INTEGER NOT NULL,
                fingerprint TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'confirmed', 'expired')),
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                booking_id TEXT
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                trace_id TEXT NOT NULL,
                actor_masked TEXT NOT NULL,
                role TEXT NOT NULL,
                event TEXT NOT NULL,
                outcome TEXT NOT NULL,
                details TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

def mask_actor(user_id: str) -> str:
    clean = (user_id or "anonymous").strip()
    if len(clean) <= 3:
        return "***"
    return f"{clean[:2]}***{clean[-1]}"

def log_audit(
    *,
    trace_id: str,
    user_id: str,
    role: str,
    event: str,
    outcome: str,
    details: str,
    db_path: Path | None = None,
) -> None:
    try:
        with connect(db_path) as conn:
            conn.execute(
                """
                INSERT INTO audit_logs (trace_id, actor_masked, role, event, outcome, details, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (trace_id, mask_actor(user_id), role, event, outcome, details[:400], _iso_now()),
            )
    except DatabaseUnavailableError:
        pass

def _row_to_movie(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "original_title": row["original_title"],
        "director": row["director"],
        "year": row["year"],
        "duration_min": row["duration_min"],
        "rating": row["rating"],
        "age_rating": row["age_rating"],
        "genres": json.loads(row["genres_json"]),
        "mood_tags": json.loads(row["mood_tags_json"]),
        "format_tags": json.loads(row["format_tags_json"]),
        "no_spoiler_pitch": row["no_spoiler_pitch"],
        "spoiler_notes": row["spoiler_notes"],
        "spoiler_keywords": json.loads(row["spoiler_keywords_json"]),
        "similar_titles": json.loads(row["similar_titles_json"]),
        "poster_gradient": row["poster_gradient"],
        "accent_color": row["accent_color"],
        "updated_at": row["updated_at"],
    }

def list_movies(
    *,
    genre: str | None = None,
    query: str | None = None,
    include_spoilers: bool = False,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    with connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM movies ORDER BY rating DESC, year DESC").fetchall()
        screening_counts = {
            r["movie_id"]: {
                "count": r["cnt"],
                "min_price_uah": r["min_price"],
            }
            for r in conn.execute(
                """
                SELECT movie_id, COUNT(*) AS cnt, MIN(price_uah) AS min_price
                FROM screenings
                WHERE status = 'scheduled'
                GROUP BY movie_id
                """
            ).fetchall()
        }

    items: list[dict[str, Any]] = []
    q = (query or "").strip().lower()
    g = (genre or "").strip().lower()
    for row in rows:
        movie = _row_to_movie(row)
        if g and g != "all" and not any(g in item.lower() for item in movie["genres"]):
            continue
        if q:
            haystack = " ".join(
                [
                    movie["title"],
                    movie["original_title"],
                    movie["director"],
                    movie["no_spoiler_pitch"],
                    " ".join(movie["genres"]),
                    " ".join(movie["mood_tags"]),
                ]
            ).lower()
            if q not in haystack:
                continue
        if not include_spoilers:
            movie.pop("spoiler_notes", None)
            movie.pop("spoiler_keywords", None)
        sc = screening_counts.get(movie["id"], {"count": 0, "min_price_uah": None})
        movie["active_screenings_count"] = sc["count"]
        movie["min_price_uah"] = sc["min_price_uah"]
        items.append(movie)
    return items

def get_movie(
    movie_id: str,
    *,
    include_spoilers: bool = False,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM movies WHERE id = ?", (movie_id,)).fetchone()
    if row is None:
        return None
    movie = _row_to_movie(row)
    if not include_spoilers:
        movie.pop("spoiler_notes", None)
        movie.pop("spoiler_keywords", None)
    return movie

def list_screenings(
    *,
    movie_id: str | None = None,
    only_scheduled: bool = False,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if movie_id:
        clauses.append("s.movie_id = ?")
        params.append(movie_id)
    if only_scheduled:
        clauses.append("s.status = 'scheduled'")
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with connect(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT s.*, m.title AS movie_title, m.duration_min, m.accent_color,
                   h.name AS hall_name, h.hall_type, h.rows_count, h.seats_per_row,
                   (SELECT COUNT(*) FROM booked_seats bs WHERE bs.screening_id = s.id) AS booked_count
            FROM screenings s
            JOIN movies m ON m.id = s.movie_id
            JOIN halls h ON h.id = s.hall_id
            {where}
            ORDER BY s.show_date, s.show_time
            """,
            params,
        ).fetchall()
    result: list[dict[str, Any]] = []
    for r in rows:
        total = r["rows_count"] * r["seats_per_row"]
        result.append(
            {
                "id": r["id"],
                "movie_id": r["movie_id"],
                "movie_title": r["movie_title"],
                "duration_min": r["duration_min"],
                "accent_color": r["accent_color"],
                "hall_id": r["hall_id"],
                "hall_name": r["hall_name"],
                "hall_type": r["hall_type"],
                "show_date": r["show_date"],
                "show_time": r["show_time"],
                "format": r["format"],
                "language": r["language"],
                "price_uah": r["price_uah"],
                "status": r["status"],
                "total_seats": total,
                "booked_seats": r["booked_count"],
                "available_seats": max(0, total - r["booked_count"]),
                "updated_at": r["updated_at"],
            }
        )
    return result

def get_screening_seat_map(
    screening_id: str,
    *,
    party_size: int = 2,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    with connect(db_path) as conn:
        s = conn.execute(
            """
            SELECT s.*, m.title AS movie_title, m.duration_min, m.age_rating,
                   h.name AS hall_name, h.hall_type, h.rows_count, h.seats_per_row, h.description AS hall_description
            FROM screenings s
            JOIN movies m ON m.id = s.movie_id
            JOIN halls h ON h.id = s.hall_id
            WHERE s.id = ?
            """,
            (screening_id,),
        ).fetchone()
        if s is None:
            return None
        taken = {
            r["seat_code"]
            for r in conn.execute(
                "SELECT seat_code FROM booked_seats WHERE screening_id = ?", (screening_id,)
            ).fetchall()
        }

    rows_count = int(s["rows_count"])
    seats_per_row = int(s["seats_per_row"])
    row_labels = [chr(ord("A") + i) for i in range(rows_count)]

    target_row = max(0, int(round((rows_count - 1) * 0.62)))
    target_col = (seats_per_row + 1) / 2.0
    k = max(1, min(party_size, settings.max_seats_per_booking))
    best_group: list[str] = []
    best_score: float = 1e9

    if s["status"] == "scheduled":
        for r_idx, r_label in enumerate(row_labels):
            for start_col in range(1, seats_per_row - k + 2):
                candidate = [f"{r_label}{c}" for c in range(start_col, start_col + k)]
                if any(code in taken for code in candidate):
                    continue
                mid_col = start_col + (k - 1) / 2.0
                score = abs(r_idx - target_row) * 2.2 + abs(mid_col - target_col)
                if score < best_score:
                    best_score = score
                    best_group = candidate

    seats: list[list[dict[str, Any]]] = []
    for r_label in row_labels:
        row_items: list[dict[str, Any]] = []
        for col in range(1, seats_per_row + 1):
            code = f"{r_label}{col}"
            row_items.append(
                {
                    "code": code,
                    "row": r_label,
                    "number": col,
                    "occupied": code in taken,
                    "recommended": code in best_group,
                }
            )
        seats.append(row_items)

    return {
        "screening": {
            "id": s["id"],
            "movie_id": s["movie_id"],
            "movie_title": s["movie_title"],
            "duration_min": s["duration_min"],
            "age_rating": s["age_rating"],
            "hall_id": s["hall_id"],
            "hall_name": s["hall_name"],
            "hall_type": s["hall_type"],
            "hall_description": s["hall_description"],
            "show_date": s["show_date"],
            "show_time": s["show_time"],
            "format": s["format"],
            "language": s["language"],
            "price_uah": s["price_uah"],
            "status": s["status"],
            "updated_at": s["updated_at"],
        },
        "rows_count": rows_count,
        "seats_per_row": seats_per_row,
        "rows": seats,
        "recommended_seats": best_group,
        "available_count": rows_count * seats_per_row - len(taken),
        "occupied_count": len(taken),
    }

def compute_fingerprint(screening_id: str, seats: list[str], user_id: str) -> str:
    payload = f"{user_id}|{screening_id}|{','.join(sorted(seats))}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]

def prepare_booking_action(
    *,
    screening_id: str,
    seats: list[str],
    user_id: str,
    role: str,
    db_path: Path | None = None,
) -> dict[str, Any]:
    normalized_seats = sorted({s.strip().upper() for s in seats if s.strip()})
    if not normalized_seats:
        raise ValueError("Оберіть хоча б одне місце.")
    if len(normalized_seats) > settings.max_seats_per_booking:
        raise ValueError(f"Можна забронювати не більше {settings.max_seats_per_booking} місць за раз.")

    with connect(db_path) as conn:
        s = conn.execute(
            """
            SELECT s.*, m.title AS movie_title, h.name AS hall_name, h.rows_count, h.seats_per_row
            FROM screenings s
            JOIN movies m ON m.id = s.movie_id
            JOIN halls h ON h.id = s.hall_id
            WHERE s.id = ?
            """,
            (screening_id,),
        ).fetchone()
        if s is None:
            raise LookupError("Сеанс не знайдено.")
        if s["status"] != "scheduled":
            raise RuntimeError("Цей сеанс скасовано. Бронювання неможливе.")

        valid_codes = {
            f"{chr(ord('A') + r)}{c}"
            for r in range(int(s["rows_count"]))
            for c in range(1, int(s["seats_per_row"]) + 1)
        }
        invalid = [code for code in normalized_seats if code not in valid_codes]
        if invalid:
            raise ValueError(f"Некоректні номери місць: {', '.join(invalid)}.")

        taken = {
            r["seat_code"]
            for r in conn.execute(
                "SELECT seat_code FROM booked_seats WHERE screening_id = ?", (screening_id,)
            ).fetchall()
        }
        conflicts = [code for code in normalized_seats if code in taken]
        if conflicts:
            raise FileExistsError(f"Місця вже зайняті: {', '.join(conflicts)}.")

        action_id = f"act_{uuid.uuid4().hex[:12]}"
        total_price = int(s["price_uah"]) * len(normalized_seats)
        fingerprint = compute_fingerprint(screening_id, normalized_seats, user_id)
        created = _utc_now()
        expires = created + timedelta(seconds=settings.action_ttl_seconds)

        conn.execute(
            """
            INSERT INTO pending_actions (
                action_id, user_id, role, screening_id, seats_json, total_price_uah,
                fingerprint, status, created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (
                action_id,
                user_id,
                role,
                screening_id,
                json.dumps(normalized_seats),
                total_price,
                fingerprint,
                created.isoformat(timespec="seconds"),
                expires.isoformat(timespec="seconds"),
            ),
        )

    return {
        "action_id": action_id,
        "status": "pending",
        "screening_id": screening_id,
        "movie_title": s["movie_title"],
        "hall_name": s["hall_name"],
        "show_date": s["show_date"],
        "show_time": s["show_time"],
        "seats": normalized_seats,
        "total_price_uah": total_price,
        "fingerprint": fingerprint,
        "expires_at": expires.isoformat(timespec="seconds"),
    }

def confirm_booking_action(
    *,
    action_id: str,
    user_id: str,
    role: str,
    db_path: Path | None = None,
) -> dict[str, Any]:
    with connect(db_path) as conn:
        act = conn.execute(
            "SELECT * FROM pending_actions WHERE action_id = ?", (action_id,)
        ).fetchone()
        if act is None:
            raise LookupError("Заявку на підтвердження не знайдено.")
        if act["user_id"] != user_id and role != "curator":
            raise PermissionError("Ця заявка належить іншому користувачу.")

        if act["status"] == "confirmed" and act["booking_id"]:
            existing = conn.execute(
                """
                SELECT b.*, s.show_date, s.show_time, s.format, m.title AS movie_title, h.name AS hall_name
                FROM bookings b
                JOIN screenings s ON s.id = b.screening_id
                JOIN movies m ON m.id = s.movie_id
                JOIN halls h ON h.id = s.hall_id
                WHERE b.id = ?
                """,
                (act["booking_id"],),
            ).fetchone()
            return {
                "replayed": True,
                "booking": {
                    "id": existing["id"],
                    "action_id": existing["action_id"],
                    "screening_id": existing["screening_id"],
                    "movie_title": existing["movie_title"],
                    "hall_name": existing["hall_name"],
                    "show_date": existing["show_date"],
                    "show_time": existing["show_time"],
                    "format": existing["format"],
                    "seats": json.loads(existing["seats_json"]),
                    "total_price_uah": existing["total_price_uah"],
                    "status": existing["status"],
                    "created_at": existing["created_at"],
                },
            }

        expires_at = datetime.fromisoformat(act["expires_at"])
        if _utc_now() > expires_at:
            conn.execute(
                "UPDATE pending_actions SET status = 'expired' WHERE action_id = ?", (action_id,)
            )
            raise TimeoutError("Термін дії підтвердження минув. Створіть нову заявку.")

        s = conn.execute(
            """
            SELECT s.*, m.title AS movie_title, h.name AS hall_name
            FROM screenings s
            JOIN movies m ON m.id = s.movie_id
            JOIN halls h ON h.id = s.hall_id
            WHERE s.id = ?
            """,
            (act["screening_id"],),
        ).fetchone()
        if s is None or s["status"] != "scheduled":
            raise RuntimeError("Сеанс уже недоступний або скасований.")

        seats = json.loads(act["seats_json"])
        taken = {
            r["seat_code"]
            for r in conn.execute(
                "SELECT seat_code FROM booked_seats WHERE screening_id = ?", (act["screening_id"],)
            ).fetchall()
        }
        conflicts = [code for code in seats if code in taken]
        if conflicts:
            raise FileExistsError(f"Місця вже зайняті іншим глядачем: {', '.join(conflicts)}.")

        booking_id = f"bk_{uuid.uuid4().hex[:10]}"
        created_at = _iso_now()
        conn.execute(
            """
            INSERT INTO bookings (
                id, action_id, screening_id, user_id, role, seats_json, total_price_uah, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'confirmed', ?)
            """,
            (
                booking_id,
                action_id,
                act["screening_id"],
                user_id,
                role,
                json.dumps(seats),
                act["total_price_uah"],
                created_at,
            ),
        )
        for code in seats:
            conn.execute(
                "INSERT INTO booked_seats (screening_id, seat_code, booking_id) VALUES (?, ?, ?)",
                (act["screening_id"], code, booking_id),
            )
        conn.execute(
            "UPDATE pending_actions SET status = 'confirmed', booking_id = ? WHERE action_id = ?",
            (booking_id, action_id),
        )

    return {
        "replayed": False,
        "booking": {
            "id": booking_id,
            "action_id": action_id,
            "screening_id": act["screening_id"],
            "movie_title": s["movie_title"],
            "hall_name": s["hall_name"],
            "show_date": s["show_date"],
            "show_time": s["show_time"],
            "format": s["format"],
            "seats": seats,
            "total_price_uah": act["total_price_uah"],
            "status": "confirmed",
            "created_at": created_at,
        },
    }

def list_bookings(*, user_id: str, role: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    with connect(db_path) as conn:
        if role == "curator":
            rows = conn.execute(
                """
                SELECT b.*, s.show_date, s.show_time, s.format, s.status AS screening_status,
                       m.title AS movie_title, h.name AS hall_name
                FROM bookings b
                JOIN screenings s ON s.id = b.screening_id
                JOIN movies m ON m.id = s.movie_id
                JOIN halls h ON h.id = s.hall_id
                ORDER BY b.created_at DESC
                """
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT b.*, s.show_date, s.show_time, s.format, s.status AS screening_status,
                       m.title AS movie_title, h.name AS hall_name
                FROM bookings b
                JOIN screenings s ON s.id = b.screening_id
                JOIN movies m ON m.id = s.movie_id
                JOIN halls h ON h.id = s.hall_id
                WHERE b.user_id = ?
                ORDER BY b.created_at DESC
                """,
                (user_id,),
            ).fetchall()
    return [
        {
            "id": r["id"],
            "action_id": r["action_id"],
            "screening_id": r["screening_id"],
            "movie_title": r["movie_title"],
            "hall_name": r["hall_name"],
            "show_date": r["show_date"],
            "show_time": r["show_time"],
            "format": r["format"],
            "screening_status": r["screening_status"],
            "seats": json.loads(r["seats_json"]),
            "total_price_uah": r["total_price_uah"],
            "status": r["status"],
            "actor_masked": mask_actor(r["user_id"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]

def cancel_booking(*, booking_id: str, user_id: str, role: str, db_path: Path | None = None) -> bool:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
        if row is None:
            return False
        if row["user_id"] != user_id and role != "curator":
            raise PermissionError("Можна скасувати лише власне бронювання.")
        conn.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking_id,))
        conn.execute("DELETE FROM booked_seats WHERE booking_id = ?", (booking_id,))
    return True

_CUSTOM_MOVIE_GRADIENTS = (
    ("linear-gradient(135deg, #101935 0%, #2a3b72 55%, #d9a036 100%)", "#f5c542"),
    ("linear-gradient(135deg, #1f142e 0%, #5b2d6f 55%, #e879a8 100%)", "#f472b6"),
    ("linear-gradient(135deg, #0d2224 0%, #1c5b59 55%, #7bc7b7 100%)", "#34d399"),
    ("linear-gradient(135deg, #2b1610 0%, #7d361d 55%, #f09e54 100%)", "#fb923c"),
)

def create_movie(
    *,
    title: str,
    original_title: str,
    director: str,
    year: int,
    duration_min: int,
    rating: float = 7.5,
    age_rating: str = "12+",
    genres: list[str] | None = None,
    no_spoiler_pitch: str = "",
    db_path: Path | None = None,
) -> dict[str, Any]:
    clean_title = title.strip()
    if not clean_title:
        raise ValueError("Вкажи назву фільму.")
    clean_orig = original_title.strip() or clean_title
    clean_dir = director.strip() or "Невідомо"
    clean_genres = [g.strip() for g in (genres or []) if g.strip()] or ["Драма"]
    clean_pitch = no_spoiler_pitch.strip() or f"Нова стрічка у прокаті CineClub Studio: «{clean_title}» ({year})."

    slug_part = "".join(ch.lower() if ch.isascii() and ch.isalnum() else "-" for ch in clean_orig)
    slug_part = "-".join(p for p in slug_part.split("-") if p)[:24] or "film"
    movie_id = f"mov-{slug_part}-{uuid.uuid4().hex[:4]}"
    gradient, accent = _CUSTOM_MOVIE_GRADIENTS[hash(movie_id) % len(_CUSTOM_MOVIE_GRADIENTS)]
    now = _iso_now()

    with connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO movies (
                id, title, original_title, director, year, duration_min, rating, age_rating,
                genres_json, mood_tags_json, format_tags_json, no_spoiler_pitch,
                spoiler_notes, spoiler_keywords_json, similar_titles_json,
                poster_gradient, accent_color, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                movie_id,
                clean_title,
                clean_orig,
                clean_dir,
                int(year),
                int(duration_min),
                round(float(rating), 1),
                age_rating.strip() or "12+",
                json.dumps(clean_genres, ensure_ascii=False),
                json.dumps(["новинка", "у прокаті"], ensure_ascii=False),
                json.dumps(["2D", "IMAX"], ensure_ascii=False),
                clean_pitch,
                f"Офіційний розбір фіналу для «{clean_title}» можна обговорити з AI-Кіноманом у режимі «Після перегляду».",
                json.dumps([], ensure_ascii=False),
                json.dumps([], ensure_ascii=False),
                gradient,
                accent,
                now,
            ),
        )
    created = get_movie(movie_id, include_spoilers=False, db_path=db_path)
    return created

def list_halls(*, db_path: Path | None = None) -> list[dict[str, Any]]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT id, name, hall_type, rows_count, seats_per_row, description FROM halls ORDER BY id"
        ).fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "hall_type": r["hall_type"],
            "total_seats": int(r["rows_count"]) * int(r["seats_per_row"]),
            "description": r["description"],
        }
        for r in rows
    ]

def create_screening(
    *,
    movie_id: str,
    hall_id: str,
    show_date: str,
    show_time: str,
    fmt: str = "2D",
    language: str = "UKR",
    price_uah: int = 200,
    db_path: Path | None = None,
) -> dict[str, Any]:
    with connect(db_path) as conn:
        movie = conn.execute("SELECT id FROM movies WHERE id = ?", (movie_id,)).fetchone()
        if movie is None:
            raise LookupError("Обраний фільм не знайдено.")
        hall = conn.execute("SELECT id FROM halls WHERE id = ?", (hall_id,)).fetchone()
        if hall is None:
            raise LookupError("Обраний зал не знайдено.")
        if price_uah <= 0 or price_uah > 5000:
            raise ValueError("Ціна має бути в межах від 1 до 5000 грн.")
        screening_id = f"scr-{uuid.uuid4().hex[:6]}"
        now = _iso_now()
        conn.execute(
            """
            INSERT INTO screenings
                (id, movie_id, hall_id, show_date, show_time, format, language, price_uah, status, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'scheduled', ?)
            """,
            (screening_id, movie_id, hall_id, show_date.strip(), show_time.strip(), fmt.strip(), language.strip(), int(price_uah), now),
        )
    items = [x for x in list_screenings(db_path=db_path) if x["id"] == screening_id]
    return items[0]

def update_screening_status(
    *, screening_id: str, status: str, db_path: Path | None = None
) -> dict[str, Any] | None:
    if status not in ("scheduled", "cancelled"):
        raise ValueError("Недопустимий статус сеансу.")
    with connect(db_path) as conn:
        row = conn.execute("SELECT id FROM screenings WHERE id = ?", (screening_id,)).fetchone()
        if row is None:
            return None
        now = _iso_now()
        conn.execute(
            "UPDATE screenings SET status = ?, updated_at = ? WHERE id = ?",
            (status, now, screening_id),
        )
    items = [x for x in list_screenings(db_path=db_path) if x["id"] == screening_id]
    return items[0] if items else None

def list_audit_logs(*, limit: int = 50, db_path: Path | None = None) -> list[dict[str, Any]]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (min(max(limit, 1), 200),)
        ).fetchall()
    return [dict(r) for r in rows]
