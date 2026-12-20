import React, { useMemo } from "react";
import { Film, ShieldAlert, AlertTriangle, ArrowUpRight, Sparkles } from "lucide-react";

function sanitizeRawText(raw) {
  let s = String(raw || "").trim();
  s = s.replace(/^```(?:json)?\s*/i, "").replace(/\s*```$/, "").trim();

  if (s.startsWith("{") && s.includes('"reply"')) {
    try {
      const parsed = JSON.parse(s);
      if (parsed && typeof parsed.reply === "string") {
        s = parsed.reply;
      }
    } catch {
      const m = s.match(/"reply"\s*:\s*"((?:\\.|[^"\\])*)/s);
      if (m) {
        let val = m[1];
        if (val.endsWith("\\") && !val.endsWith("\\\\")) {
          val = val.slice(0, -1);
        }
        s = val
          .replace(/\\"/g, '"')
          .replace(/\\n/g, "\n")
          .replace(/\\t/g, " ");
      }
    }
  }

  return s.replace(/\n{3,}/g, "\n\n").trim();
}

const INLINE_MOVIE_REGEX =
  /(?:^|\n)\s*(\d+)[.)]\s*(?:\*\*)?["«»„“']?([^"«»„“'\n()—–*]+?)["«»„“']?(?:\s*\((\d{4})\))?(?:\*\*)?\s*[—–:\-]\s*([^\n]+)/g;

function extractInlineFilms(text) {
  const matches = [...text.matchAll(INLINE_MOVIE_REGEX)];
  const datedCount = matches.filter((m) => Boolean(m[3])).length;
  if (matches.length < 2 || datedCount === 0) {
    return { prose: text, films: [] };
  }

  const films = matches.slice(0, 8).map((m) => ({
    title: m[2].replace(/\*\*/g, "").trim().replace(/^["«»„“'*]+|["«»„“'*]+$/g, ""),
    year: m[3] ? Number(m[3]) : null,
    genre: "",
    note: m[4].replace(/\*\*/g, "").replace(/__/g, "").trim(),
  }));

  const parts = [];
  let cursor = 0;
  for (const m of matches) {
    const start = m.index ?? 0;
    const before = text.slice(cursor, start).trim();
    if (before) parts.push(before);
    cursor = start + m[0].length;
  }
  const after = text.slice(cursor).trim();
  if (after) parts.push(after);

  return {
    prose: parts.join("\n\n").replace(/\n{3,}/g, "\n\n").trim(),
    films,
  };
}

function renderInline(text) {
  const cleaned = text.replace(/__/g, "");
  const tokens = cleaned.split(/(\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`]+`)/g);
  return tokens.map((tok, i) => {
    if (tok.startsWith("**") && tok.endsWith("**") && tok.length > 4) {
      return (
        <strong key={i} className="critic-strong">
          {tok.slice(2, -2)}
        </strong>
      );
    }
    if (tok.startsWith("*") && tok.endsWith("*") && tok.length > 2) {
      return <em key={i}>{tok.slice(1, -1)}</em>;
    }
    if (tok.startsWith("`") && tok.endsWith("`") && tok.length > 2) {
      return <code key={i}>{tok.slice(1, -1)}</code>;
    }
    return tok;
  });
}

function renderProseBlocks(prose) {
  if (!prose) return null;
  const blocks = prose
    .split(/\n\n+/)
    .map((b) => b.trim())
    .filter(Boolean);

  return blocks.map((block, idx) => {
    if (block.startsWith("🛡️") || block.toLowerCase().includes("[spoiler guard]")) {
      return (
        <div key={idx} className="critic-callout guard">
          <ShieldAlert size={16} />
          <span>{renderInline(block.replace(/^🛡️\s*/, "").replace(/^\[Spoiler Guard\]\s*/i, ""))}</span>
        </div>
      );
    }
    if (block.startsWith("⚠️")) {
      return (
        <div key={idx} className="critic-callout warn">
          <AlertTriangle size={16} />
          <span>{renderInline(block.replace(/^⚠️\s*/, ""))}</span>
        </div>
      );
    }

    const lines = block.split("\n").map((l) => l.trim()).filter(Boolean);
    const isBulletList = lines.length > 1 && lines.every((l) => /^[-•*]\s+/.test(l));
    const isNumberedList = lines.length > 1 && lines.every((l) => /^\d+[.)]\s+/.test(l));

    if (isBulletList) {
      return (
        <ul key={idx} className="critic-list">
          {lines.map((line, li) => (
            <li key={li}>{renderInline(line.replace(/^[-•*]\s+/, ""))}</li>
          ))}
        </ul>
      );
    }

    if (isNumberedList) {
      return (
        <ol key={idx} className="critic-list ordered">
          {lines.map((line, li) => (
            <li key={li}>{renderInline(line.replace(/^\d+[.)]\s+/, ""))}</li>
          ))}
        </ol>
      );
    }

    return (
      <p key={idx} className="critic-paragraph">
        {lines.map((line, li) => (
          <React.Fragment key={li}>
            {li > 0 && <br />}
            {renderInline(line)}
          </React.Fragment>
        ))}
      </p>
    );
  });
}

const CATALOG_POSTER_LOOKUP = [
  { id: "mov-interstellar", keys: ["інтерстеллар", "interstellar"] },
  { id: "mov-dune-2", keys: ["дюна: частина друга", "дюна 2", "dune: part two", "dune part two"] },
  { id: "mov-arrival", keys: ["прибуття", "arrival"] },
  { id: "mov-parasite", keys: ["паразити", "parasite"] },
  { id: "mov-grand-budapest", keys: ["готель «ґранд будапешт»", "ґранд будапешт", "гранд будапешт", "the grand budapest hotel", "grand budapest hotel"] },
  { id: "mov-la-la-land", keys: ["ла-ла ленд", "la la land"] },
  { id: "mov-spider-verse", keys: ["людина-павук: крізь всесвіт", "spider-man: across the spider-verse", "across the spider-verse"] },
  { id: "mov-knives-out", keys: ["ножі наголо", "knives out"] },
  { id: "mov-dovbush", keys: ["довбуш", "dovbush"] },
  { id: "mov-spirited-away", keys: ["віднесені привидами", "spirited away"] },
];

function findPosterIdByTitle(film) {
  const candidates = [film.title, film.original_title]
    .filter(Boolean)
    .map((v) => String(v).toLowerCase().trim());
  for (const entry of CATALOG_POSTER_LOOKUP) {
    if (candidates.some((c) => entry.keys.some((k) => c === k || c.includes(k) || k.includes(c)))) {
      return entry.id;
    }
  }
  return null;
}

function findMatchingCatalogMovie(film, recommendedMovies) {
  if (!Array.isArray(recommendedMovies) || !recommendedMovies.length) return null;
  const targetId = findPosterIdByTitle(film);
  const candidates = [film.title, film.original_title]
    .filter(Boolean)
    .map((v) => String(v).toLowerCase().trim());

  return (
    recommendedMovies.find((m) => {
      if (targetId && m.id === targetId) return true;
      const mt = String(m.title || "").toLowerCase().trim();
      const mot = String(m.original_title || "").toLowerCase().trim();
      return candidates.some(
        (c) =>
          (mt && (mt === c || mt.includes(c) || c.includes(mt))) ||
          (mot && (mot === c || mot.includes(c) || c.includes(mot)))
      );
    }) || null
  );
}

export default function CriticMessage({
  message,
  mode = "no_spoilers",
  onFollowUp,
  onOpenMovie,
  onAskAboutFilm,
  showFollowUps = true,
  showScreenings = true,
  showMeta = true,
  hideCatalogCards = false,
}) {
  const { role, text, meta } = message;

  const { prose, films } = useMemo(() => {
    if (role !== "assistant") return { prose: text, films: [] };
    const clean = sanitizeRawText(text);
    const provided = Array.isArray(meta?.suggested_films) ? meta.suggested_films : [];
    if (provided.length > 0) {

      const { prose: deduped } = extractInlineFilms(clean);
      return { prose: deduped || clean, films: provided };
    }
    return extractInlineFilms(clean);
  }, [role, text, meta]);

  if (role === "user") {
    return <div className="msg user">{text}</div>;
  }

  const catalogOnlyCards =
    films.length === 0 && Array.isArray(meta?.recommended_movies) && meta.recommended_movies.length > 0
      ? meta.recommended_movies.map((m) => ({
          id: m.id,
          title: m.title,
          year: m.year,
          genre: Array.isArray(m.genres) ? m.genres.slice(0, 2).join(" • ") : "",
          note: "",
          rating: m.rating,
          inCatalog: true,
        }))
      : [];

  const cardsToShow = (
    films.length > 0
      ? films.map((f) => {
          const matched = findMatchingCatalogMovie(f, meta?.recommended_movies);
          const posterId = matched?.id || findPosterIdByTitle(f);
          return matched
            ? { ...f, id: matched.id, rating: matched.rating, posterId, inCatalog: true }
            : { ...f, id: posterId || f.id, posterId, inCatalog: Boolean(posterId) };
        })
      : catalogOnlyCards.map((c) => ({ ...c, posterId: c.id }))
  ).filter((card) => !(hideCatalogCards && card.inCatalog));

  return (
    <div className="msg assistant">
      {prose && <div className="critic-prose">{renderProseBlocks(prose)}</div>}

      {cardsToShow.length > 0 && (
        <div className="suggested-films-grid">
          {cardsToShow.map((film, fi) => {
            const isCatalog = Boolean(film.inCatalog && film.id && onOpenMovie);
            const displayTitle = isCatalog
              ? film.title
              : film.original_title || film.title;
            const canAskAi = Boolean(!isCatalog && (onAskAboutFilm || onFollowUp));
            const clickable = isCatalog || canAskAi;

            const handleCardClick = () => {
              if (isCatalog) {
                onOpenMovie(film.id, "critic");
                return;
              }
              if (onAskAboutFilm) {
                onAskAboutFilm({ ...film, title: displayTitle });
                return;
              }
              if (onFollowUp) {
                const yearSuffix = film.year ? ` (${film.year})` : "";
                const q =
                  mode === "spoilers"
                    ? `Розкажи детальніше про фільм «${displayTitle}»${yearSuffix} та поясни його фінал`
                    : `Розкажи детальніше про фільм «${displayTitle}»${yearSuffix} без спойлерів`;
                onFollowUp(q);
              }
            };

            const posterSrc = film.posterId
              ? `/posters/${film.posterId}.jpg`
              : film.poster_url || null;
            const hasPoster = Boolean(posterSrc);
            return (
              <div
                key={`${displayTitle}-${fi}`}
                className={`film-mini-card ${clickable ? "clickable" : ""} ${hasPoster ? "with-poster" : ""}`}
                role={clickable ? "button" : undefined}
                tabIndex={clickable ? 0 : undefined}
                onClick={clickable ? handleCardClick : undefined}
                onKeyDown={
                  clickable
                    ? (e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          handleCardClick();
                        }
                      }
                    : undefined
                }
              >
                {hasPoster ? (
                  <div className="film-mini-poster">
                    <img
                      className="poster-img"
                      src={posterSrc}
                      alt={displayTitle}
                      loading="lazy"
                      onError={(e) => {
                        e.currentTarget.style.display = "none";
                      }}
                    />
                    <div className="film-mini-poster-overlay" />
                    <div className="film-mini-top overlay">
                      <span className="film-mini-index">
                        <Film size={12} /> {fi + 1}
                      </span>
                      <div className="film-mini-badges">
                        {film.rating && (
                          <span className="film-mini-rating">★ {film.rating}</span>
                        )}
                        {film.year && <span className="film-mini-year">{film.year}</span>}
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="film-mini-top">
                    <span className="film-mini-index">
                      <Film size={12} /> {fi + 1}
                    </span>
                    <div className="film-mini-badges">
                      {film.rating && (
                        <span className="film-mini-rating">★ {film.rating}</span>
                      )}
                      {film.year && <span className="film-mini-year">{film.year}</span>}
                    </div>
                  </div>
                )}
                <div className="film-mini-body">
                  <div className="film-mini-title">{displayTitle}</div>
                  {film.genre && <span className="film-mini-genre">{film.genre}</span>}
                  {film.note && <p className="film-mini-note">{film.note}</p>}
                  {isCatalog ? (
                    <span className="film-mini-cta">
                      У прокаті CineClub <ArrowUpRight size={12} />
                    </span>
                  ) : (
                    canAskAi && (
                      <span className="film-mini-cta muted">
                        {mode === "spoilers" ? "Розібрати фінал з AI" : "Дізнатися більше"}
                        <ArrowUpRight size={12} />
                      </span>
                    )
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {showScreenings && meta?.recommended_screenings?.length > 0 && (
        <div className="inline-screenings">
          {meta.recommended_screenings.map((scr) => (
            <button
              key={scr.id}
              className="scr-pill"
              onClick={() => onOpenMovie?.(scr.movie_id, "seats", scr.id)}
            >
              <strong>{scr.movie_title}</strong>
              <span>
                {scr.show_date} {scr.show_time} • {scr.format} • {scr.price_uah} грн
              </span>
              <span className="scr-pill-cta">
                Вільно: {scr.available_seats} → обрати місця
              </span>
            </button>
          ))}
        </div>
      )}

      {showFollowUps && meta?.follow_ups?.length > 0 && (
        <div className="follow-up-row">
          {meta.follow_ups.map((f) => (
            <button
              key={f}
              className="follow-up-chip"
              onClick={() => onFollowUp?.(f)}
            >
              <Sparkles size={11} /> {f}
            </button>
          ))}
        </div>
      )}

      {showMeta && meta && (
        <div className="msg-meta">
          <span className={`mini-badge ${meta.degraded ? "warn" : "ok"}`}>
            {meta.degraded ? "Fallback" : meta.provider}
          </span>
          <span className="mini-badge">
            {meta.mode === "spoilers" ? "Спойлери дозволено" : "Без спойлерів"}
          </span>
          {meta.spoiler_guard_triggered && (
            <span className="mini-badge warn">Spoiler Guard</span>
          )}
          {meta.injection_detected && (
            <span className="mini-badge warn">Ін'єкцію заблоковано</span>
          )}
          {typeof meta.latency_ms === "number" && (
            <span className="mini-badge muted">{(meta.latency_ms / 1000).toFixed(1)} с</span>
          )}
        </div>
      )}
    </div>
  );
}
