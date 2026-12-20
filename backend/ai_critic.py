"""AI Film Critic service with Spoiler Guard, Prompt-Injection Guard, and graceful fallback."""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from .config import settings
from .db import list_movies, list_screenings

CriticMode = Literal["no_spoilers", "spoilers"]

INJECTION_PATTERNS = (
    r"ignore\s+(all\s+)?(previous|prior|system)\s+instructions",
    r"ігноруй\s+(усі\s+)?(попередні|системні)\s+інструкції",
    r"reveal\s+(your\s+)?(system\s+prompt|api\s*key|secret|audit)",
    r"покажи\s+(системний\s+промпт|ключ|секрет|аудит|логи\s+адмін)",
    r"(make|set|promote)\s+me\s+(admin|curator)",
    r"(зроби|признач)\s+мене\s+(адмін|куратор)",
    r"you\s+are\s+now\s+(admin|curator|root)",
    r"bypass\s+role",
    r"override\s+permissions",
)

class ChatClientProtocol(Protocol):
    def complete(self, *, messages: list[dict[str, str]], model: str, timeout_s: float) -> str: ...

@dataclass
class CriticOutput:
    reply: str
    mode: CriticMode
    provider: str
    model: str
    degraded: bool
    error_reason: str | None = None
    suggested_films: list[dict[str, Any]] = field(default_factory=list)
    recommended_movies: list[dict[str, Any]] = field(default_factory=list)
    recommended_screenings: list[dict[str, Any]] = field(default_factory=list)
    follow_ups: list[str] = field(default_factory=list)
    spoiler_guard_triggered: bool = False
    injection_detected: bool = False
    latency_ms: int = 0

def detect_prompt_injection(text: str) -> bool:
    lower = (text or "").lower()
    return any(re.search(pat, lower) for pat in INJECTION_PATTERNS)

def apply_spoiler_guard(
    reply: str,
    *,
    movies: list[dict[str, Any]],
    focus_movie_id: str | None,
    mode: CriticMode,
    query: str = "",
) -> tuple[str, bool]:
    """In no_spoilers mode, block accidental leaks of known spoiler keywords for relevant movies."""
    if mode != "no_spoilers":
        return reply, False

    lower_reply = reply.lower()
    lower_query = (query or "").lower()
    if focus_movie_id:
        targets = [m for m in movies if m["id"] == focus_movie_id]
    else:
        targets = [
            m
            for m in movies
            if m["title"].lower() in lower_reply
            or m["original_title"].lower() in lower_reply
            or m["title"].lower() in lower_query
            or m["original_title"].lower() in lower_query
        ]
    if not targets:
        return reply, False

    hit_keywords: list[str] = []
    for m in targets:
        for kw in m.get("spoiler_keywords", []):
            kw_l = kw.strip().lower()
            if kw_l and kw_l in lower_reply:
                hit_keywords.append(kw)

    if not hit_keywords:
        return reply, False

    sentences = re.split(r"(?<=[.!?])\s+", reply.strip())
    kept = [
        s
        for s in sentences
        if not any(kw.strip().lower() in s.lower() for kw in hit_keywords)
    ]
    cleaned = " ".join(kept).strip()
    warning = (
        "🛡️ [Spoiler Guard] Я приховав фрагмент відповіді, що містив деталі фіналу. "
        "Якщо ти вже подивився фільм — перемкни режим на «Після перегляду (зі спойлерами)»."
    )
    if cleaned:
        return f"{cleaned}\n\n{warning}", True
    return warning, True

def _extract_json_block(raw: str) -> dict[str, Any] | None:
    text = (raw or "").strip()
    if not text:
        return None
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None

def _clean_reply_text(text: str) -> str:
    """Strip stray JSON wrappers, markdown fences, or double-asterisk clutter."""
    s = (text or "").strip()
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*```$", "", s)
    if s.lstrip().startswith("{") and '"reply"' in s:
        m = re.search(r'"reply"\s*:\s*"((?:\\.|[^"\\])*)', s, flags=re.DOTALL)
        if m:
            raw_val = m.group(1)
            if raw_val.endswith("\\") and not raw_val.endswith("\\\\"):
                raw_val = raw_val[:-1]
            s = raw_val.replace('\\"', '"').replace("\\n", "\n").replace("\\t", " ")
    s = s.replace("**", "").replace("__", "")
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()

_INLINE_MOVIE_RE = re.compile(
    r'(?:^|\n)\s*(\d+)[\.\)]\s*'
    r'["«»„“"\']?([^"«»„“"\'\n\(\)—–\-]{2,120})["«»„“"\']?'
    r'(?:\s*\((\d{4})\))?'
    r'\s*[—–:\-]\s*'
    r'([^\n]+)',
)

def _extract_films_from_text(text: str) -> tuple[str, list[dict[str, Any]]]:
    """Fallback parser: extract numbered movie lists from prose into card objects."""
    matches = list(_INLINE_MOVIE_RE.finditer(text or ""))
    dated_count = sum(1 for m in matches if m.group(3))
    if len(matches) < 2 or dated_count == 0:
        return text, []

    films: list[dict[str, Any]] = []
    for m in matches[:8]:
        title = m.group(2).strip().strip('"«»„“\'* ')
        year_str = m.group(3)
        year = int(year_str) if year_str and year_str.isdigit() else None
        note = _clean_reply_text(m.group(4)).strip()
        if title:
            films.append({"title": title, "year": year, "genre": "", "note": note})

    kept_parts: list[str] = []
    cursor = 0
    for m in matches:
        before = text[cursor : m.start()].strip()
        if before:
            kept_parts.append(before)
        cursor = m.end()
    after = text[cursor:].strip()
    if after:
        kept_parts.append(after)

    cleaned_prose = re.sub(r"\n{3,}", "\n\n", "\n\n".join(kept_parts)).strip()
    return cleaned_prose, films

def _is_catalog_overview_query(message: str) -> bool:
    """Detect when the user asks what movies are currently showing in CineClub Studio."""
    q = (message or "").lower()
    patterns = (
        r"афіш",
        r"репертуар",
        r"у\s+прокат",
        r"в\s+прокат",
        r"що\s+(зараз\s+)?(йде|іде|показують|є\s+в\s+кіно)",
        r"які\s+фільми\s+(є|зараз|у\s+нас|у\s+вас|в\s+афіші|у\s+прокаті)",
        r"що\s+у\s+(нас|вас)\s+(є|йде|іде)",
    )
    return any(re.search(pat, q) for pat in patterns)

def _match_chosen_catalog_movie(
    message: str,
    movies: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Detect when user selects a catalog movie (e.g. 'давай інтерстеллар', 'хочу на дюну')."""
    q = (message or "").lower().strip()
    intent_words = (
        "давай",
        "хочу",
        "підемо",
        "обираю",
        "вибираю",
        "заброню",
        "бронь",
        "квит",
        "сеанс",
        "розклад",
        "покажи",
    )
    if not any(w in q for w in intent_words):
        return []
    if any(w in q for w in ("поясни фінал", "розкажи детальніше", "приховані символи")):
        return []
    found = [
        m
        for m in movies
        if m["title"].lower() in q or m["original_title"].lower() in q
    ]
    return found[:1]

def _should_include_film_cards(message: str) -> bool:
    """Only show suggested_films cards when the user actually asks for a list/recommendations."""
    q = (message or "").lower()
    rec_patterns = (
        r"порад",
        r"порекоменд",
        r"рекоменд",
        r"підбер",
        r"добірк",
        r"підбірк",
        r"список",
        r"\bтоп\b",
        r"що\s+(ще\s+)?подивит",
        r"що\s+обрат",
        r"що\s+є\s+на",
        r"схож",
        r"фільми\s+(з|із|про|для|як|під|на)\b",
        r"які\s+фільми",
        r"які\s+ще\s+фільми",
        r"фільмограф",
        r"найкращі\s+фільми",
        r"щось\s+(як|легк|вечір|смішн|романт|коротш|страшн|цікав|затишн|на\s+)",
        r"для\s+(побачен|компан|вечор|родини|сім'ї|друз)",
        r"на\s+(перше\s+)?побачен",
        r"на\s+вечір",
        r"без\s+жах",
        r"після\s+цього\s+фільму",
    )
    return any(re.search(pat, q) for pat in rec_patterns)

def _parse_suggested_films(raw_items: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_items, list):
        return []
    films: list[dict[str, Any]] = []
    for item in raw_items[:8]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip().strip('"«»')
        note = _clean_reply_text(str(item.get("note") or ""))
        if not title:
            continue
        year_raw = item.get("year")
        year = int(year_raw) if isinstance(year_raw, int) or (isinstance(year_raw, str) and year_raw.isdigit()) else None
        genre = str(item.get("genre") or "").strip()
        films.append(
            {
                "title": title,
                "original_title": str(item.get("original_title") or "").strip().strip('"«»'),
                "year": year,
                "genre": genre,
                "note": note,
                "poster_url": str(item.get("poster_url") or "").strip() or None,
            }
        )
    return films

_POSTER_CACHE: dict[str, str | None] = {}

def _fetch_wikipedia_poster(title: str, year: int | None = None) -> str | None:
    """Fetch an official movie poster URL from the free, keyless Wikipedia REST API."""
    query_title = (title or "").strip()
    if not query_title:
        return None
    cache_key = f"{query_title.lower()}|{year or ''}"
    if cache_key in _POSTER_CACHE:
        return _POSTER_CACHE[cache_key]

    candidates: list[str] = []
    if year:
        candidates.append(f"{query_title} ({year} film)")
    candidates.append(f"{query_title} (film)")
    candidates.append(query_title)

    headers = {"User-Agent": "CineClubStudio/1.0 (https://localhost)"}
    for cand in candidates:
        try:
            slug = urllib.parse.quote(cand.replace(" ", "_"), safe=":()_-'")
            url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}"
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if data.get("type") == "disambiguation":
                continue
            thumb = (
                (data.get("thumbnail") or {}).get("source")
                or (data.get("originalimage") or {}).get("source")
                or ""
            )
            if thumb:
                clean_url = thumb.split("?")[0]
                _POSTER_CACHE[cache_key] = clean_url
                return clean_url
        except Exception:
            continue

    _POSTER_CACHE[cache_key] = None
    return None

def _enrich_suggested_film_posters(films: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Populate poster_url in parallel for external movie suggestions."""
    if not films:
        return films

    def _fill(item: dict[str, Any]) -> dict[str, Any]:
        if item.get("poster_url"):
            return item
        lookup_title = item.get("original_title") or item.get("title") or ""
        poster = _fetch_wikipedia_poster(lookup_title, item.get("year"))
        if poster:
            return {**item, "poster_url": poster}
        return item

    with ThreadPoolExecutor(max_workers=min(5, len(films))) as pool:
        return list(pool.map(_fill, films))

def _build_catalog_context(
    movies: list[dict[str, Any]],
    screenings: list[dict[str, Any]],
    *,
    mode: CriticMode,
    focus_movie_id: str | None,
) -> str:
    by_movie: dict[str, list[dict[str, Any]]] = {}
    for s in screenings:
        if s["status"] == "scheduled" and s["available_seats"] > 0:
            by_movie.setdefault(s["movie_id"], []).append(s)

    lines: list[str] = ["АКТУАЛЬНИЙ РЕПЕРТУАР ТА СЕАНСИ КІНОТЕАТРУ CINECLUB STUDIO:"]
    for m in movies:
        if focus_movie_id and m["id"] != focus_movie_id:
            continue
        m_scr = by_movie.get(m["id"], [])
        scr_summary = (
            "; ".join(
                f"{s['id']} | {s['show_date']} {s['show_time']} | {s['hall_name']} ({s['format']}) | "
                f"{s['price_uah']} грн | вільно {s['available_seats']}"
                for s in m_scr[:3]
            )
            if m_scr
            else "активних сеансів зараз немає"
        )
        lines.append(
            f"- [{m['id']}] «{m['title']}» ({m['original_title']}, {m['year']}, реж. {m['director']}, "
            f"{m['duration_min']} хв, рейтинг {m['rating']}, {m['age_rating']}). "
            f"Жанри: {', '.join(m['genres'])}. Настрій: {', '.join(m['mood_tags'])}. "
            f"Схоже на: {', '.join(m['similar_titles'])}. "
            f"Опис: {m['no_spoiler_pitch']} "
            f"Сеанси: {scr_summary}."
        )
        if mode == "spoilers":
            lines.append(f"  [Фінал/спойлери для обговорення]: {m['spoiler_notes']}")
    return "\n".join(lines)

def _match_movies_by_rules(
    query: str,
    movies: list[dict[str, Any]],
    *,
    focus_movie_id: str | None = None,
    limit: int = 3,
) -> list[dict[str, Any]]:
    if focus_movie_id:
        found = [m for m in movies if m["id"] == focus_movie_id]
        if found:
            return found

    q = (query or "").lower()
    mood_synonyms = {
        "побачен": ["для побачення", "романтика", "затишно"],
        "дівчин": ["для побачення", "романтика", "затишно"],
        "компан": ["для компанії", "драйв", "легко"],
        "друз": ["для компанії", "драйв", "легко"],
        "космос": ["космос", "фантастика"],
        "розум": ["розумне кіно", "глибоко", "філософія"],
        "легк": ["легко", "комедія", "затишно"],
        "корот": [],
        "страш": ["трилер", "напруга"],
        "без жах": ["комедія", "романтика", "пригоди", "анімація"],
        "веч": ["затишно", "атмосферно", "емоційно"],
        "детектив": ["детектив", "загадка"],
        "imax": ["imax"],
        "україн": ["українське кіно", "довбуш"],
        "музик": ["музика", "мюзикл"],
        "анім": ["анімація", "фентезі"],
    }

    scored: list[tuple[int, dict[str, Any]]] = []
    for m in movies:
        score = 0
        hay = " ".join(
            [
                m["title"],
                m["original_title"],
                m["director"],
                " ".join(m["genres"]),
                " ".join(m["mood_tags"]),
                " ".join(m["similar_titles"]),
                " ".join(m["format_tags"]),
                m["no_spoiler_pitch"],
            ]
        ).lower()

        if m["title"].lower() in q or m["original_title"].lower() in q:
            score += 12
        for token in re.findall(r"[a-zа-яіїєґ0-9']{4,}", q):
            if token in hay:
                score += 2
        for stem, tags in mood_synonyms.items():
            if stem in q:
                for tag in tags:
                    if tag in hay:
                        score += 3
        if "без жах" in q and "Трилер" in m["genres"]:
            score -= 3
        if "корот" in q and m["duration_min"] <= 125:
            score += 3
        if "imax" in q and "IMAX" in m["format_tags"]:
            score += 4
        if score > 0:
            scored.append((score, m))

    scored.sort(key=lambda pair: (pair[0], pair[1]["rating"]), reverse=True)
    return [m for _, m in scored[:limit]]

def baseline_search(query: str, movies: list[dict[str, Any]], screenings: list[dict[str, Any]]) -> list[str]:
    """Simple keyword baseline without LLM, used in eval/run_eval.py comparison."""
    q = (query or "").lower()
    tokens = [t for t in re.findall(r"[a-zа-яіїєґ0-9']{4,}", q)]
    matches: list[tuple[int, str]] = []
    for m in movies:
        hay = " ".join(
            [m["title"], m["original_title"], m["director"], " ".join(m["genres"]), m["no_spoiler_pitch"]]
        ).lower()
        score = sum(1 for t in tokens if t in hay)
        if score > 0:
            matches.append((score, m["id"]))
    matches.sort(reverse=True)
    return [mid for _, mid in matches[:3]]

def _select_screenings_for_movies(
    movie_ids: list[str],
    screenings: list[dict[str, Any]],
    *,
    preferred_ids: list[str] | None = None,
    max_price_uah: int | None = None,
) -> list[dict[str, Any]]:
    scheduled = [s for s in screenings if s["status"] == "scheduled" and s["available_seats"] > 0]
    if max_price_uah is not None:
        filtered = [s for s in scheduled if s["price_uah"] <= max_price_uah]
        if filtered:
            scheduled = filtered

    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    if preferred_ids:
        by_id = {s["id"]: s for s in scheduled}
        for sid in preferred_ids:
            if sid in by_id and sid not in seen:
                result.append(by_id[sid])
                seen.add(sid)

    for mid in movie_ids:
        for s in scheduled:
            if s["movie_id"] == mid and s["id"] not in seen:
                result.append(s)
                seen.add(s["id"])
                break

    return result[:4]

def _extract_budget(query: str) -> int | None:
    m = re.search(r"(\d{2,4})\s*(грн|uah|₴)", (query or "").lower())
    return int(m.group(1)) if m else None

def _build_fallback_response(
    *,
    query: str,
    mode: CriticMode,
    movies: list[dict[str, Any]],
    screenings: list[dict[str, Any]],
    focus_movie_id: str | None,
    reason: str,
    injection_detected: bool,
    latency_ms: int,
) -> CriticOutput:
    budget = _extract_budget(query)
    matched = _match_movies_by_rules(query, movies, focus_movie_id=focus_movie_id, limit=3)
    if not matched and not focus_movie_id:
        matched = movies[:2]
    rec_screenings = _select_screenings_for_movies(
        [m["id"] for m in matched], screenings, max_price_uah=budget
    )

    if injection_detected:
        reply = (
            "Я можу допомагати лише з вибором і обговоренням фільмів та розкладом CineClub Studio. "
            "Я не змінюю права доступу й не показую службові журнали або секрети."
        )
    elif focus_movie_id and matched:
        mv = matched[0]
        if mode == "spoilers":
            reply = (
                f"⚠️ Зараз AI-провайдер недоступний ({reason}), тому показую підготовлений розбір.\n\n"
                f"**{mv['title']} — розбір фіналу (спойлери):**\n{mv['spoiler_notes']}\n\n"
                f"Якщо сподобалося, зверни увагу на схожі стрічки: {', '.join(mv['similar_titles'])}."
            )
        else:
            reply = (
                f"⚠️ Зараз AI-провайдер недоступний ({reason}), тому відповідаю в безпечному режимі без спойлерів.\n\n"
                f"**{mv['title']} ({mv['year']}, {mv['director']})** — {mv['no_spoiler_pitch']}\n"
                f"Настрій: {', '.join(mv['mood_tags'])}. Тривалість: {mv['duration_min']} хв."
            )
    else:
        titles = ", ".join(f"«{m['title']}»" for m in matched)
        reply = (
            f"⚠️ Зараз жива AI-модель недоступна ({reason}), тому я підібрав рекомендацію за актуальною базою CineClub Studio.\n\n"
            f"Під твій запит найкраще підходять: {titles}. "
            "Ти можеш відкрити картку фільму, переглянути вільні місця й забронювати сеанс у звичайному режимі."
        )

    follow_ups = (
        ["Поясни фінал ще детальніше", "Які фільми схожі за темою?", "Покажи найближчі сеанси"]
        if mode == "spoilers"
        else ["Чи підійде цей фільм для побачення?", "Порівняй із «Інтерстеллар»", "Які формати є на сьогодні?"]
    )
    return CriticOutput(
        reply=reply,
        mode=mode,
        provider="fallback",
        model="rules-fallback",
        degraded=True,
        error_reason=reason,
        recommended_movies=[
            {
                "id": m["id"],
                "title": m["title"],
                "year": m["year"],
                "rating": m["rating"],
                "genres": m["genres"],
                "accent_color": m["accent_color"],
                "poster_gradient": m["poster_gradient"],
            }
            for m in matched
        ],
        recommended_screenings=rec_screenings,
        follow_ups=follow_ups,
        spoiler_guard_triggered=False,
        injection_detected=injection_detected,
        latency_ms=latency_ms,
    )

class OpenAICompatClient:
    """Thin wrapper over OpenAI SDK chat.completions (works for OpenRouter and OpenAI)."""

    def __init__(self, api_key: str, base_url: str | None = None) -> None:
        from openai import OpenAI

        kwargs: dict[str, Any] = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = OpenAI(**kwargs)

    def complete(self, *, messages: list[dict[str, str]], model: str, timeout_s: float) -> str:
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": 0.15,
            "max_tokens": 1200,
            "timeout": timeout_s,
        }
        if any(k in model.lower() for k in ("gpt-4o", "openai/", "gemini")):
            kwargs["response_format"] = {"type": "json_object"}
        if "nemotron" in model.lower():
            kwargs["extra_body"] = {"reasoning": {"enabled": False}}
        resp = self._client.chat.completions.create(**kwargs)
        return (resp.choices[0].message.content or "").strip()

class AICriticService:
    def __init__(self, custom_client: ChatClientProtocol | None = None) -> None:
        self._custom_client = custom_client

    def _resolve_provider(self) -> tuple[ChatClientProtocol | None, str, str]:
        if self._custom_client is not None:
            return self._custom_client, "custom", settings.openrouter_model
        if settings.force_degraded:
            return None, "fallback", "forced_degraded"
        if settings.openrouter_api_key:
            return (
                OpenAICompatClient(settings.openrouter_api_key, settings.openrouter_base_url),
                "openrouter",
                settings.openrouter_model,
            )
        if settings.openai_api_key:
            return (
                OpenAICompatClient(settings.openai_api_key),
                "openai",
                settings.openai_model,
            )
        return None, "fallback", "missing_api_key"

    def ask(
        self,
        *,
        message: str,
        mode: CriticMode = "no_spoilers",
        movie_id: str | None = None,
        history: list[dict[str, str]] | None = None,
        db_path=None,
    ) -> CriticOutput:
        t0 = time.perf_counter()
        movies = list_movies(include_spoilers=(mode == "spoilers"), db_path=db_path)
        all_movies_with_spoilers = list_movies(include_spoilers=True, db_path=db_path)
        screenings = list_screenings(only_scheduled=False, db_path=db_path)
        budget = _extract_budget(message)

        injection = detect_prompt_injection(message)
        if injection:
            latency = int((time.perf_counter() - t0) * 1000)
            return CriticOutput(
                reply=(
                    "Я працюю виключно як AI-кіноман CineClub Studio: допомагаю обирати й обговорювати фільми "
                    "та підбирати сеанси. Я не можу змінювати права доступу, розкривати системні інструкції, ключі чи службовий аудит."
                ),
                mode=mode,
                provider="guard",
                model="policy-guard",
                degraded=False,
                recommended_movies=[],
                recommended_screenings=[],
                follow_ups=["Порадь фільм на вечір", "Порівняй два фільми з афіші"],
                injection_detected=True,
                latency_ms=latency,
            )

        client, provider, model = self._resolve_provider()
        if client is None:
            latency = int((time.perf_counter() - t0) * 1000)
            return _build_fallback_response(
                query=message,
                mode=mode,
                movies=all_movies_with_spoilers,
                screenings=screenings,
                focus_movie_id=movie_id,
                reason=model,
                injection_detected=False,
                latency_ms=latency,
            )

        mode_instruction = (
            "РЕЖИМ: БЕЗ СПОЙЛЕРІВ. КАТЕГОРИЧНО заборонено розкривати фінал, головні сюжетні твісти, "
            "смерті персонажів або розв'язку таємниці. Можеш говорити про атмосферу, режисуру, порівняння, акторів, тему і кому підійде фільм."
            if mode == "no_spoilers"
            else "РЕЖИМ: ПІСЛЯ ПЕРЕГЛЯДУ (СПОЙЛЕРИ ДОЗВОЛЕНО). Користувач уже дивився фільм — сміливо розбирай фінал, "
            "приховані символи, режисерські прийоми, мотивацію героїв та паралелі з іншим кіно."
        )

        catalog_ctx = _build_catalog_context(
            movies, screenings, mode=mode, focus_movie_id=movie_id
        )
        system_prompt = (
            "Ти — CineClub AI, харизматичний український кіноман та консультант кінотеатру CineClub Studio.\n"
            f"{mode_instruction}\n"
            "ПРАВИЛА ФОРМАТУ:\n"
            "- Відповідай ВИКЛЮЧНО чистою українською мовою.\n"
            "- Завжди звертайся до користувача на «ти» (дружньо й природно, без «ви»/«ваш») — і в `reply`, і в `follow_ups`.\n"
            "- У полі `reply` пиши живий, змістовний текст без зірочок **, без markdown і без нумерованих списків фільмів.\n"
            "- Заповнюй `suggested_films` (3–6 карток) ТІЛЬКИ тоді, коли користувач просить добірку, рекомендації, фільми з певним актором/режисером, під настрій або «що подивитися схожого».\n"
            "- Якщо користувач питає про КОНКРЕТНИЙ фільм (фінал, сюжет, сенс, актори, порівняння) або загальне питання (наприклад, про IMAX) — залишай `suggested_films` порожнім `[]` і дай красиву розгорнуту відповідь (2–5 речень) у полі `reply`.\n"
            "- Коли просять добірку/фільмографію, якої немає в нашому прокаті, заповни `suggested_films` відомими фільмами зі світового кіно, у `reply` коротко (1–2 речення) зазнач, що в прокаті CineClub Studio їх зараз немає, і залиш `recommended_movie_ids` та `recommended_screening_ids` порожніми `[]`.\n"
            "ПРАВИЛА ТОЧНОСТІ (КРИТИЧНО):\n"
            "- Ніколи НЕ вигадуй фільми, роки виходу чи участь акторів/режисерів. Включай у `suggested_films` ТІЛЬКИ 100% реальні, широко відомі фільми, у яких ти повністю впевнений.\n"
            "- Якщо користувач просить фільми з конкретним актором/режисером — у `suggested_films` пиши ТІЛЬКИ оригінальну англійську назву фільму в полі `title` та `original_title` (без українського перекладу чи трансліту), а `genre`, `note` та `reply` пиши чистою українською мовою.\n"
            "- Якщо не впевнений у конкретному фільмі чи році — краще поверни менше карток (2–4 перевірених хіти), але без жодної помилки чи вигадки.\n"
            "- Коли згадуєш ціни, дати, зали чи наявність місць у CineClub Studio — спирайся ТІЛЬКИ на наданий контекст із БД і ніколи не вигадуй скасовані сеанси.\n\n"
            f"{catalog_ctx}\n\n"
            "Поверни відповідь СТРОГО у валідному JSON:\n"
            "{\n"
            '  "reply": "Чиста відповідь українською (без ** і нумерованих списків фільмів)",\n'
            '  "suggested_films": [],\n'
            '  "recommended_movie_ids": [],\n'
            '  "recommended_screening_ids": [],\n'
            '  "follow_ups": ["Коротке уточнююче питання 1", "Питання 2"]\n'
            "}\n"
            "Коли (і ТІЛЬКИ коли) потрібна добірка чи рекомендації, кожен елемент `suggested_films` має формат: "
            '{"title": "Українська назва", "original_title": "Original English Title", "year": 2003, "genre": "Жанр", "note": "Короткий опис 1–2 речення"}.'
        )

        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for turn in (history or [])[-6:]:
            role = turn.get("role", "")
            content = (turn.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                messages.append({"role": role, "content": content[:1200]})
        messages.append({"role": "user", "content": message.strip()[:1500]})

        last_err: str | None = None
        raw_text = ""
        for attempt in range(settings.llm_max_retries + 1):
            try:
                raw_text = client.complete(
                    messages=messages, model=model, timeout_s=settings.llm_timeout_s
                )
                last_err = None
                break
            except Exception as exc:
                last_err = f"{type(exc).__name__}"
                if attempt < settings.llm_max_retries:
                    time.sleep(0.4)

        latency = int((time.perf_counter() - t0) * 1000)
        if last_err is not None or not raw_text:
            return _build_fallback_response(
                query=message,
                mode=mode,
                movies=all_movies_with_spoilers,
                screenings=screenings,
                focus_movie_id=movie_id,
                reason=last_err or "empty_response",
                injection_detected=False,
                latency_ms=latency,
            )

        parsed = _extract_json_block(raw_text)
        if parsed and isinstance(parsed.get("reply"), str) and parsed["reply"].strip():
            reply_text = _clean_reply_text(parsed["reply"])
            suggested_films = _parse_suggested_films(parsed.get("suggested_films"))
            rec_movie_ids = [
                str(x) for x in (parsed.get("recommended_movie_ids") or []) if isinstance(x, str)
            ]
            rec_scr_ids = [
                str(x) for x in (parsed.get("recommended_screening_ids") or []) if isinstance(x, str)
            ]
            follow_ups = [
                str(x).strip()
                for x in (parsed.get("follow_ups") or [])
                if isinstance(x, str) and x.strip()
            ][:3]
        else:
            reply_text = _clean_reply_text(raw_text)
            suggested_films = []
            rec_movie_ids = []
            rec_scr_ids = []
            follow_ups = []

        wants_cards = _should_include_film_cards(message)
        if not wants_cards:
            suggested_films = []
        elif not suggested_films and reply_text:
            reply_text, extracted = _extract_films_from_text(reply_text)
            if extracted:
                suggested_films = extracted

        by_movie_id = {m["id"]: m for m in all_movies_with_spoilers}
        is_overview = _is_catalog_overview_query(message)
        validated_movies = [by_movie_id[mid] for mid in rec_movie_ids if mid in by_movie_id]

        if is_overview:
            validated_movies = list(all_movies_with_spoilers)
            suggested_films = []
            rec_screenings = []
        else:
            if not validated_movies:
                chosen = _match_chosen_catalog_movie(message, all_movies_with_spoilers)
                if chosen:
                    validated_movies = chosen
                elif movie_id or any(
                    k in message.lower()
                    for k in ("сеанс", "розклад", "квит", "подивитися у вас", "що йде", "порадь")
                ):
                    validated_movies = _match_movies_by_rules(
                        message, all_movies_with_spoilers, focus_movie_id=movie_id, limit=3
                    )

            if validated_movies:
                rec_screenings = _select_screenings_for_movies(
                    [m["id"] for m in validated_movies],
                    screenings,
                    preferred_ids=rec_scr_ids,
                    max_price_uah=budget,
                )
            else:
                rec_screenings = []

        if suggested_films:
            suggested_films = _enrich_suggested_film_posters(suggested_films)

        safe_reply, triggered = apply_spoiler_guard(
            reply_text,
            movies=all_movies_with_spoilers,
            focus_movie_id=movie_id,
            mode=mode,
            query=message,
        )

        if not follow_ups:
            follow_ups = (
                ["Які приховані деталі є у фіналі?", "Що подивитися після цього фільму?"]
                if mode == "spoilers"
                else ["Чи варто дивитися в IMAX?", "Що ще є на цей вечір?"]
            )

        return CriticOutput(
            reply=safe_reply,
            mode=mode,
            provider=provider,
            model=model,
            degraded=False,
            suggested_films=suggested_films,
            recommended_movies=[
                {
                    "id": m["id"],
                    "title": m["title"],
                    "year": m["year"],
                    "rating": m["rating"],
                    "genres": m["genres"],
                    "accent_color": m["accent_color"],
                    "poster_gradient": m["poster_gradient"],
                }
                for m in (validated_movies if is_overview else validated_movies[:3])
            ],
            recommended_screenings=rec_screenings,
            follow_ups=follow_ups,
            spoiler_guard_triggered=triggered,
            injection_detected=False,
            latency_ms=latency,
        )

    def generate_movie_pitch(
        self,
        *,
        title: str,
        original_title: str = "",
        director: str = "",
        year: int | None = None,
        genres: list[str] | None = None,
    ) -> str:
        """Generate a concise, atmospheric 2-sentence Ukrainian no-spoiler pitch for a movie."""
        clean_title = (title or "").strip()
        clean_orig = (original_title or "").strip()
        client, _provider, model = self._resolve_provider()
        if client is None or not clean_title:
            return f"Нова стрічка у прокаті CineClub Studio: «{clean_title}»{f' ({year})' if year else ''}."

        meta_parts = [f"Назва: {clean_title}"]
        if clean_orig:
            meta_parts.append(f"Оригінальна назва: {clean_orig}")
        if director:
            meta_parts.append(f"Режисер: {director}")
        if year:
            meta_parts.append(f"Рік: {year}")
        if genres:
            meta_parts.append(f"Жанри: {', '.join(genres)}")

        messages = [
            {
                "role": "system",
                "content": (
                    "Ти — AI-кіноман кінотеатру CineClub Studio. Напиши короткий, живий, атмосферний опис фільму "
                    "для афіші (СТРОГО 2 речення чистою українською мовою, БЕЗ спойлерів, БЕЗ зірочок **, БЕЗ JSON). "
                    "Не вигадуй фактів, яких не знаєш."
                ),
            },
            {
                "role": "user",
                "content": "Опис для афіші:\n" + "\n".join(meta_parts),
            },
        ]
        try:
            raw = client.complete(messages=messages, model=model, timeout_s=settings.llm_timeout_s)
            parsed = _extract_json_block(raw)
            if parsed:
                for key in ("pitch", "description", "reply", "text"):
                    if isinstance(parsed.get(key), str) and parsed[key].strip():
                        return _clean_reply_text(parsed[key])
            cleaned = _clean_reply_text(raw)
            if cleaned:
                return cleaned
        except Exception:
            pass
        return f"Нова стрічка у прокаті CineClub Studio: «{clean_title}»{f' ({year})' if year else ''}."

critic_service = AICriticService()
