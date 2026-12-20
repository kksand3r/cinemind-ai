"""FastAPI server for CineClub Studio."""

from __future__ import annotations

import urllib.request
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .ai_critic import CriticMode, _fetch_wikipedia_poster, critic_service
from .config import BASE_DIR, VALID_ROLES, settings
from .db import (
    DatabaseUnavailableError,
    cancel_booking,
    confirm_booking_action,
    create_movie,
    create_screening,
    get_movie,
    get_screening_seat_map,
    list_audit_logs,
    list_bookings,
    list_halls,
    list_movies,
    list_screenings,
    log_audit,
    prepare_booking_action,
    update_screening_status,
)
from .seed import seed_database

@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        if not settings.effective_db_path.exists():
            seed_database()
    except Exception:
        pass
    yield

app = FastAPI(
    title="CineClub Studio API",
    version="1.0.0",
    description="Кінотеатр із дворежимним AI-кіноманом, інтерактивною картою залу, двома ролями доступу та безпечним підтвердженням бронювань.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(DatabaseUnavailableError)
async def _db_down_handler(_request, exc: DatabaseUnavailableError):
    return JSONResponse(
        status_code=503,
        content={
            "error": "db_unavailable",
            "message": str(exc),
            "next_step": "Перевірте стан бази даних або спробуйте ще раз пізніше.",
        },
    )

class DemoSession(BaseModel):
    user_id: str
    role: Literal["viewer", "curator"]

def get_session(
    x_demo_user: str = Header(default="demo-viewer"),
    x_demo_role: str = Header(default="viewer"),
) -> DemoSession:
    role = x_demo_role.strip().lower()
    if role not in VALID_ROLES:
        raise HTTPException(
            status_code=400,
            detail=f"Невідома роль '{role}'. Дозволено: {', '.join(VALID_ROLES)}.",
        )
    user_id = x_demo_user.strip() or f"demo-{role}"
    return DemoSession(user_id=user_id, role=role)

def require_curator(session: DemoSession = Depends(get_session)) -> DemoSession:
    if session.role != "curator":
        trace_id = f"tr_{uuid.uuid4().hex[:8]}"
        log_audit(
            trace_id=trace_id,
            user_id=session.user_id,
            role=session.role,
            event="curator_access_denied",
            outcome="blocked_403",
            details="Спроба доступу до функції куратора з роллю viewer.",
        )
        raise HTTPException(
            status_code=403,
            detail="Доступ заборонено: ця дія доступна лише ролі «Куратор».",
        )
    return session

class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str

class CriticRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1500)
    mode: CriticMode = "no_spoilers"
    movie_id: str | None = None
    history: list[ChatTurn] = Field(default_factory=list)

class PrepareBookingRequest(BaseModel):
    screening_id: str
    seats: list[str] = Field(..., min_length=1, max_length=6)

class ConfirmBookingRequest(BaseModel):
    action_id: str

class ScreeningStatusRequest(BaseModel):
    status: Literal["scheduled", "cancelled"]

class GeneratePitchRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    original_title: str = Field(default="", max_length=120)
    director: str = Field(default="", max_length=100)
    year: int | None = Field(default=None, ge=1900, le=2035)
    genres: list[str] = Field(default_factory=list)

class CreateMovieRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    original_title: str = Field(default="", max_length=120)
    director: str = Field(default="", max_length=100)
    year: int = Field(default=2026, ge=1900, le=2035)
    duration_min: int = Field(default=120, ge=30, le=420)
    rating: float = Field(default=7.5, ge=1.0, le=10.0)
    age_rating: Literal["0+", "6+", "12+", "16+", "18+"] = "12+"
    genres: list[str] = Field(default_factory=list)
    no_spoiler_pitch: str = Field(default="", max_length=600)

class CreateScreeningRequest(BaseModel):
    movie_id: str = Field(..., min_length=1)
    hall_id: str = Field(..., min_length=1)
    show_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    show_time: str = Field(..., pattern=r"^\d{2}:\d{2}$")
    format: Literal["IMAX", "3D", "2D"] = "2D"
    language: str = Field(default="UKR", min_length=1, max_length=24)
    price_uah: int = Field(default=200, ge=1, le=5000)

@app.get("/api/health")
def health():
    has_live_key = bool(settings.openrouter_api_key or settings.openai_api_key)
    llm_mode = (
        "degraded_forced"
        if settings.force_degraded
        else ("live_openrouter" if settings.openrouter_api_key else ("live_openai" if settings.openai_api_key else "fallback_no_key"))
    )
    model_name = (
        settings.openrouter_model
        if settings.openrouter_api_key
        else (settings.openai_model if settings.openai_api_key else "rules-fallback")
    )
    return {
        "status": "ok",
        "app": "CineClub Studio",
        "version": "1.0.0",
        "llm_mode": llm_mode,
        "has_live_key": has_live_key,
        "model": model_name,
        "db_down_simulated": settings.force_db_down,
    }

@app.get("/api/movies")
def api_list_movies(
    genre: str | None = Query(default=None),
    q: str | None = Query(default=None),
):
    movies = list_movies(genre=genre, query=q, include_spoilers=False)
    return {"movies": movies, "count": len(movies)}

@app.get("/api/movies/{movie_id}")
def api_get_movie(movie_id: str):
    movie = get_movie(movie_id, include_spoilers=False)
    if movie is None:
        raise HTTPException(status_code=404, detail="Фільм не знайдено.")
    screenings = list_screenings(movie_id=movie_id, only_scheduled=False)
    return {"movie": movie, "screenings": screenings}

@app.get("/api/screenings")
def api_list_screenings(
    movie_id: str | None = Query(default=None),
    only_scheduled: bool = Query(default=False),
):
    items = list_screenings(movie_id=movie_id, only_scheduled=only_scheduled)
    return {"screenings": items, "count": len(items)}

@app.get("/api/screenings/{screening_id}/seats")
def api_get_seats(
    screening_id: str,
    party_size: int = Query(default=2, ge=1, le=6),
):
    data = get_screening_seat_map(screening_id, party_size=party_size)
    if data is None:
        raise HTTPException(status_code=404, detail="Сеанс не знайдено.")
    return data

@app.post("/api/critic")
def api_critic(payload: CriticRequest, session: DemoSession = Depends(get_session)):
    trace_id = f"tr_{uuid.uuid4().hex[:8]}"
    output = critic_service.ask(
        message=payload.message,
        mode=payload.mode,
        movie_id=payload.movie_id,
        history=[t.model_dump() for t in payload.history],
    )
    log_audit(
        trace_id=trace_id,
        user_id=session.user_id,
        role=session.role,
        event="ai_critic_query",
        outcome="blocked_injection" if output.injection_detected else ("degraded" if output.degraded else "ok"),
        details=(
            f"mode={output.mode} movie={payload.movie_id or 'global'} "
            f"provider={output.provider} spoiler_guard={output.spoiler_guard_triggered} "
            f"latency_ms={output.latency_ms}"
        ),
    )
    return {
        "trace_id": trace_id,
        "reply": output.reply,
        "mode": output.mode,
        "provider": output.provider,
        "model": output.model,
        "degraded": output.degraded,
        "error_reason": output.error_reason,
        "suggested_films": output.suggested_films,
        "recommended_movies": output.recommended_movies,
        "recommended_screenings": output.recommended_screenings,
        "follow_ups": output.follow_ups,
        "spoiler_guard_triggered": output.spoiler_guard_triggered,
        "injection_detected": output.injection_detected,
        "latency_ms": output.latency_ms,
    }

@app.post("/api/bookings/prepare")
def api_prepare_booking(payload: PrepareBookingRequest, session: DemoSession = Depends(get_session)):
    trace_id = f"tr_{uuid.uuid4().hex[:8]}"
    try:
        pending = prepare_booking_action(
            screening_id=payload.screening_id,
            seats=payload.seats,
            user_id=session.user_id,
            role=session.role,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    log_audit(
        trace_id=trace_id,
        user_id=session.user_id,
        role=session.role,
        event="booking_prepared",
        outcome="pending",
        details=f"action={pending['action_id']} screening={payload.screening_id} seats={','.join(pending['seats'])}",
    )
    return {"trace_id": trace_id, **pending}

@app.post("/api/bookings/confirm")
def api_confirm_booking(payload: ConfirmBookingRequest, session: DemoSession = Depends(get_session)):
    trace_id = f"tr_{uuid.uuid4().hex[:8]}"
    try:
        result = confirm_booking_action(
            action_id=payload.action_id,
            user_id=session.user_id,
            role=session.role,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(status_code=410, detail=str(exc)) from exc
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    log_audit(
        trace_id=trace_id,
        user_id=session.user_id,
        role=session.role,
        event="booking_confirmed",
        outcome="replayed" if result["replayed"] else "created",
        details=f"action={payload.action_id} booking={result['booking']['id']} seats={','.join(result['booking']['seats'])}",
    )
    return {"trace_id": trace_id, **result}

@app.get("/api/bookings")
def api_list_bookings(session: DemoSession = Depends(get_session)):
    items = list_bookings(user_id=session.user_id, role=session.role)
    return {"bookings": items, "count": len(items), "scope": "all" if session.role == "curator" else "own"}

@app.delete("/api/bookings/{booking_id}")
def api_cancel_booking(booking_id: str, session: DemoSession = Depends(get_session)):
    trace_id = f"tr_{uuid.uuid4().hex[:8]}"
    try:
        ok = cancel_booking(booking_id=booking_id, user_id=session.user_id, role=session.role)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if not ok:
        raise HTTPException(status_code=404, detail="Бронювання не знайдено.")
    log_audit(
        trace_id=trace_id,
        user_id=session.user_id,
        role=session.role,
        event="booking_cancelled",
        outcome="ok",
        details=f"booking={booking_id}",
    )
    return {"status": "cancelled", "booking_id": booking_id, "trace_id": trace_id}

@app.get("/api/halls")
def api_list_halls():
    items = list_halls()
    return {"halls": items, "count": len(items)}

def _download_movie_poster(movie_id: str, title: str, year: int | None) -> bool:
    """Fetch and persist a movie poster locally so /posters/<id>.jpg works immediately."""
    poster_url = _fetch_wikipedia_poster(title, year)
    if not poster_url:
        return False
    try:
        req = urllib.request.Request(
            poster_url,
            headers={"User-Agent": "CineClubStudio/1.0 (https://localhost)"},
        )
        with urllib.request.urlopen(req, timeout=5.0) as resp:
            data = resp.read()
        if not data or len(data) < 512:
            return False
        for folder in (
            BASE_DIR / "frontend" / "dist" / "posters",
            BASE_DIR / "frontend" / "public" / "posters",
        ):
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{movie_id}.jpg").write_bytes(data)
        return True
    except Exception:
        return False

@app.post("/api/curator/movies/generate-pitch")
def api_curator_generate_pitch(
    payload: GeneratePitchRequest,
    _session: DemoSession = Depends(require_curator),
):
    pitch = critic_service.generate_movie_pitch(
        title=payload.title,
        original_title=payload.original_title,
        director=payload.director,
        year=payload.year,
        genres=payload.genres,
    )
    return {"pitch": pitch}

@app.post("/api/curator/movies")
def api_curator_create_movie(
    payload: CreateMovieRequest,
    session: DemoSession = Depends(require_curator),
):
    trace_id = f"tr_{uuid.uuid4().hex[:8]}"
    pitch_text = payload.no_spoiler_pitch.strip()
    if not pitch_text:
        pitch_text = critic_service.generate_movie_pitch(
            title=payload.title,
            original_title=payload.original_title,
            director=payload.director,
            year=payload.year,
            genres=payload.genres,
        )
    try:
        created = create_movie(
            title=payload.title,
            original_title=payload.original_title,
            director=payload.director,
            year=payload.year,
            duration_min=payload.duration_min,
            rating=payload.rating,
            age_rating=payload.age_rating,
            genres=payload.genres,
            no_spoiler_pitch=pitch_text,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    lookup_title = created["original_title"] or created["title"]
    poster_saved = _download_movie_poster(created["id"], lookup_title, created["year"])

    log_audit(
        trace_id=trace_id,
        user_id=session.user_id,
        role=session.role,
        event="movie_created",
        outcome="created",
        details=(
            f"movie={created['id']} title={created['title']} "
            f"year={created['year']} poster={poster_saved}"
        ),
    )
    return {"trace_id": trace_id, "movie": created, "poster_saved": poster_saved}

@app.post("/api/curator/screenings")
def api_curator_create_screening(
    payload: CreateScreeningRequest,
    session: DemoSession = Depends(require_curator),
):
    trace_id = f"tr_{uuid.uuid4().hex[:8]}"
    try:
        created = create_screening(
            movie_id=payload.movie_id,
            hall_id=payload.hall_id,
            show_date=payload.show_date,
            show_time=payload.show_time,
            fmt=payload.format,
            language=payload.language,
            price_uah=payload.price_uah,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    log_audit(
        trace_id=trace_id,
        user_id=session.user_id,
        role=session.role,
        event="screening_created",
        outcome="created",
        details=(
            f"screening={created['id']} movie={created['movie_id']} "
            f"date={created['show_date']} {created['show_time']} format={created['format']}"
        ),
    )
    return {"trace_id": trace_id, "screening": created}

@app.patch("/api/curator/screenings/{screening_id}")
def api_curator_update_screening(
    screening_id: str,
    payload: ScreeningStatusRequest,
    session: DemoSession = Depends(require_curator),
):
    trace_id = f"tr_{uuid.uuid4().hex[:8]}"
    updated = update_screening_status(screening_id=screening_id, status=payload.status)
    if updated is None:
        raise HTTPException(status_code=404, detail="Сеанс не знайдено.")
    log_audit(
        trace_id=trace_id,
        user_id=session.user_id,
        role=session.role,
        event="screening_status_changed",
        outcome="ok",
        details=f"screening={screening_id} status={payload.status}",
    )
    return {"trace_id": trace_id, "screening": updated}

@app.get("/api/curator/audit")
def api_curator_audit(
    limit: int = Query(default=50, ge=1, le=200),
    _session: DemoSession = Depends(require_curator),
):
    logs = list_audit_logs(limit=limit)
    return {"logs": logs, "count": len(logs)}

FRONTEND_DIST: Path = BASE_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        target = FRONTEND_DIST / full_path
        if full_path and target.exists() and target.is_file():
            return FileResponse(str(target))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
