import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Calendar,
  CheckCircle2,
  Clock,
  Film,
  Lock,
  MessageSquare,
  Plus,
  RefreshCw,
  Search,
  Send,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Star,
  Ticket,
  Trash2,
  Users,
  X,
} from "lucide-react";
import { api } from "./api.js";
import CriticMessage from "./components/CriticMessage.jsx";

const GENRES = [
  "all",
  "Фантастика",
  "Драма",
  "Комедія",
  "Трилер",
  "Детектив",
  "Анімація",
  "Романтика",
  "Екшн",
];

const GLOBAL_STARTERS = [
  "Порадь щось як «Інтерстеллар», але коротше",
  "Що обрати на перше побачення без жахів?",
  "Чи варто переплачувати за IMAX?",
  "Чим крутий фільм «Паразити» і який там фінал?",
];

const INITIAL_GLOBAL_MESSAGE = {
  role: "assistant",
  text: "Привіт! Я — AI-кіноман CineClub Studio. Можеш питати про будь-які фільми, режисерів, формати IMAX/2D чи просити підібрати сеанс під настрій. Обери режим «Без спойлерів» або «Після перегляду» — і поїхали!",
  meta: null,
};

export default function App() {
  const [tab, setTab] = useState("catalog");
  const [role, setRole] = useState("viewer");
  const [health, setHealth] = useState(null);
  const [movies, setMovies] = useState([]);
  const [genre, setGenre] = useState("all");
  const [search, setSearch] = useState("");
  const [loadingMovies, setLoadingMovies] = useState(true);
  const [globalError, setGlobalError] = useState("");
  const [heroPrompt, setHeroPrompt] = useState("");

  const [selectedMovieId, setSelectedMovieId] = useState(null);
  const [movieDetail, setMovieDetail] = useState(null);
  const [movieScreenings, setMovieScreenings] = useState([]);
  const [modalTab, setModalTab] = useState("critic");
  const [activeScreeningId, setActiveScreeningId] = useState(null);
  const [partySize, setPartySize] = useState(2);
  const [seatMap, setSeatMap] = useState(null);
  const [selectedSeats, setSelectedSeats] = useState([]);

  const [movieMode, setMovieMode] = useState("no_spoilers");
  const [movieChat, setMovieChat] = useState([]);
  const [movieInput, setMovieInput] = useState("");
  const [movieBusy, setMovieBusy] = useState(false);

  const [globalMode, setGlobalMode] = useState("no_spoilers");
  const [globalChat, setGlobalChat] = useState([INITIAL_GLOBAL_MESSAGE]);
  const [globalInput, setGlobalInput] = useState("");
  const [globalBusy, setGlobalBusy] = useState(false);
  const globalChatEndRef = useRef(null);
  const movieChatEndRef = useRef(null);

  const [pendingAction, setPendingAction] = useState(null);
  const [confirmResult, setConfirmResult] = useState(null);
  const [confirmBusy, setConfirmBusy] = useState(false);

  const [bookings, setBookings] = useState([]);
  const [bookingStatusFilter, setBookingStatusFilter] = useState("all");
  const [hiddenBookingIds, setHiddenBookingIds] = useState(() => {
    try {
      const saved = localStorage.getItem("cineclub_hidden_bookings");
      return saved ? JSON.parse(saved) : [];
    } catch {
      return [];
    }
  });
  const [curatorScreenings, setCuratorScreenings] = useState([]);
  const [curatorHalls, setCuratorHalls] = useState([]);
  const [curatorDateFilter, setCuratorDateFilter] = useState("all");
  const [showAddScreening, setShowAddScreening] = useState(false);
  const [showAddMovie, setShowAddMovie] = useState(false);
  const [newMovie, setNewMovie] = useState({
    title: "",
    originalTitle: "",
    director: "",
    year: new Date().getFullYear(),
    durationMin: 120,
    rating: 8.0,
    ageRating: "12+",
    genresText: "Драма",
    pitch: "",
  });
  const [addingMovie, setAddingMovie] = useState(false);
  const [generatingPitch, setGeneratingPitch] = useState(false);
  const [newScreening, setNewScreening] = useState({
    movieId: "",
    hallId: "hall-imax",
    showDate: new Date().toISOString().slice(0, 10),
    showTime: "19:30",
    format: "2D",
    language: "UKR",
    priceUah: 200,
  });
  const [addingScreening, setAddingScreening] = useState(false);
  const [auditLogs, setAuditLogs] = useState([]);
  const [curatorError, setCuratorError] = useState(null);
  const [toast, setToast] = useState("");

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(""), 3600);
  };

  const loadHealth = async () => {
    try {
      const h = await api.health();
      setHealth(h);
    } catch {
      setHealth({ llm_mode: "offline", model: "unavailable" });
    }
  };

  const loadMovies = async () => {
    setLoadingMovies(true);
    setGlobalError("");
    try {
      const data = await api.listMovies({ genre, q: search });
      setMovies(data.movies || []);
    } catch (e) {
      setGlobalError(e.message);
    } finally {
      setLoadingMovies(false);
    }
  };

  useEffect(() => {
    loadHealth();
  }, []);

  useEffect(() => {
    loadMovies();
  }, [genre, search]);

  const loadBookings = async () => {
    try {
      const data = await api.listBookings({ role });
      setBookings(data.bookings || []);
    } catch (e) {
      setGlobalError(e.message);
    }
  };

  const loadCuratorPanel = async () => {
    setCuratorError(null);
    try {
      const [aud, scr, hl] = await Promise.all([
        api.getAuditLogs({ role }),
        api.listScreenings(),
        api.listHalls(),
      ]);
      setAuditLogs(aud.logs || []);
      setCuratorScreenings(scr.screenings || []);
      const hallItems = hl.halls || [];
      setCuratorHalls(hallItems);
      setNewScreening((prev) => ({
        ...prev,
        movieId: prev.movieId || movies[0]?.id || "mov-interstellar",
        hallId: prev.hallId || hallItems[0]?.id || "hall-imax",
      }));
    } catch (e) {
      setAuditLogs([]);
      setCuratorScreenings([]);
      setCuratorError({ status: e.status || 403, message: e.message });
    }
  };

  const handleGenerateMoviePitch = async () => {
    if (!newMovie.title.trim()) {
      showToast("Спершу введи назву фільму.");
      return;
    }
    setGeneratingPitch(true);
    try {
      const genres = newMovie.genresText
        .split(",")
        .map((g) => g.trim())
        .filter(Boolean);
      const res = await api.generateMoviePitch({
        title: newMovie.title.trim(),
        originalTitle: newMovie.originalTitle.trim(),
        director: newMovie.director.trim(),
        year: newMovie.year,
        genres,
        role,
      });
      if (res?.pitch) {
        setNewMovie((p) => ({ ...p, pitch: res.pitch }));
        showToast("AI згенерував опис!");
      }
    } catch (err) {
      showToast(err.message);
    } finally {
      setGeneratingPitch(false);
    }
  };

  const handleCreateMovie = async (e) => {
    e.preventDefault();
    if (!newMovie.title.trim()) {
      showToast("Вкажи назву фільму.");
      return;
    }
    setAddingMovie(true);
    try {
      const genres = newMovie.genresText
        .split(",")
        .map((g) => g.trim())
        .filter(Boolean);
      const res = await api.createMovie({
        title: newMovie.title.trim(),
        originalTitle: newMovie.originalTitle.trim(),
        director: newMovie.director.trim(),
        year: newMovie.year,
        durationMin: newMovie.durationMin,
        rating: newMovie.rating,
        ageRating: newMovie.ageRating,
        genres,
        pitch: newMovie.pitch.trim(),
        role,
      });
      showToast(
        res.poster_saved
          ? `Фільм «${res.movie.title}» додано разом із постером!`
          : `Фільм «${res.movie.title}» додано в афішу (постер — градієнт).`
      );
      setNewScreening((p) => ({ ...p, movieId: res.movie.id }));
      setNewMovie({
        title: "",
        originalTitle: "",
        director: "",
        year: new Date().getFullYear(),
        durationMin: 120,
        rating: 8.0,
        ageRating: "12+",
        genresText: "Драма",
        pitch: "",
      });
      setShowAddMovie(false);
      setShowAddScreening(true);
      await Promise.all([loadMovies(), loadCuratorPanel()]);
    } catch (err) {
      showToast(err.message);
    } finally {
      setAddingMovie(false);
    }
  };

  const handleCreateScreening = async (e) => {
    e.preventDefault();
    if (!newScreening.movieId || !newScreening.hallId || !newScreening.showDate || !newScreening.showTime) {
      showToast("Заповни всі обов'язкові поля сеансу.");
      return;
    }
    setAddingScreening(true);
    try {
      const res = await api.createScreening({ ...newScreening, role });
      showToast(`Сеанс ${res.screening.id} додано (${res.screening.show_date} ${res.screening.show_time}).`);
      setCuratorDateFilter(res.screening.show_date);
      setShowAddScreening(false);
      await loadCuratorPanel();
      loadMovies();
    } catch (err) {
      showToast(err.message);
    } finally {
      setAddingScreening(false);
    }
  };

  useEffect(() => {
    if (tab === "bookings") loadBookings();
    if (tab === "curator") loadCuratorPanel();
  }, [tab, role]);

  useEffect(() => {
    if (tab === "critic") {
      globalChatEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [globalChat, globalBusy, tab]);

  useEffect(() => {
    if (selectedMovieId && modalTab === "critic" && movieChat.length > 0) {
      movieChatEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [movieChat, movieBusy, selectedMovieId, modalTab]);

  const handleClearGlobalChat = () => {
    setGlobalChat([INITIAL_GLOBAL_MESSAGE]);
    setGlobalInput("");
    showToast("Чат очищено.");
  };

  const openMovie = async (movieId, initialTab = "critic", preselectScreeningId = null) => {
    setSelectedMovieId(movieId);
    setModalTab(initialTab);
    setMovieChat([]);
    setMovieMode("no_spoilers");
    setSelectedSeats([]);
    try {
      const data = await api.getMovie(movieId);
      setMovieDetail(data.movie);
      setMovieScreenings(data.screenings || []);
      const preferred =
        preselectScreeningId &&
        data.screenings.some((s) => s.id === preselectScreeningId)
          ? preselectScreeningId
          : data.screenings.find((s) => s.status === "scheduled")?.id ||
            data.screenings[0]?.id ||
            null;
      setActiveScreeningId(preferred);
    } catch (e) {
      showToast(e.message);
    }
  };

  useEffect(() => {
    if (!activeScreeningId || !selectedMovieId) return;
    let cancelled = false;
    api
      .getSeats(activeScreeningId, partySize)
      .then((data) => {
        if (!cancelled) {
          setSeatMap(data);
          setSelectedSeats([]);
        }
      })
      .catch(() => {
        if (!cancelled) setSeatMap(null);
      });
    return () => {
      cancelled = true;
    };
  }, [activeScreeningId, partySize, selectedMovieId]);

  const toggleSeat = (seat) => {
    if (seat.occupied || seatMap?.screening?.status !== "scheduled") return;
    setSelectedSeats((prev) => {
      if (prev.includes(seat.code)) return prev.filter((c) => c !== seat.code);
      if (prev.length >= 6) {
        showToast("Максимум 6 місць за одне бронювання.");
        return prev;
      }
      return [...prev, seat.code].sort();
    });
  };

  const applyRecommendedSeats = () => {
    if (seatMap?.recommended_seats?.length) {
      setSelectedSeats([...seatMap.recommended_seats]);
    }
  };

  const sendMovieQuestion = async (textOverride) => {
    const text = (textOverride ?? movieInput).trim();
    if (!text || !movieDetail || movieBusy) return;
    setMovieInput("");
    const nextHistory = [...movieChat, { role: "user", text }];
    setMovieChat(nextHistory);
    setMovieBusy(true);
    try {
      const apiHist = movieChat.slice(-6).map((m) => ({
        role: m.role,
        content: m.text,
      }));
      const res = await api.askCritic({
        message: text,
        mode: movieMode,
        movieId: movieDetail.id,
        history: apiHist,
        role,
      });
      setMovieChat((prev) => [
        ...prev,
        { role: "assistant", text: res.reply, meta: res },
      ]);
    } catch (e) {
      setMovieChat((prev) => [
        ...prev,
        { role: "assistant", text: `⚠️ Помилка: ${e.message}`, meta: { degraded: true } },
      ]);
    } finally {
      setMovieBusy(false);
    }
  };

  const sendGlobalQuestion = async (textOverride) => {
    const text = (textOverride ?? globalInput).trim();
    if (!text || globalBusy) return;
    setGlobalInput("");
    const prevTurns = globalChat.slice(-6).map((m) => ({
      role: m.role,
      content: m.text,
    }));
    setGlobalChat((prev) => [...prev, { role: "user", text }]);
    setGlobalBusy(true);
    try {
      const res = await api.askCritic({
        message: text,
        mode: globalMode,
        history: prevTurns,
        role,
      });
      setGlobalChat((prev) => [
        ...prev,
        { role: "assistant", text: res.reply, meta: res },
      ]);
    } catch (e) {
      setGlobalChat((prev) => [
        ...prev,
        { role: "assistant", text: `⚠️ Помилка: ${e.message}`, meta: { degraded: true } },
      ]);
    } finally {
      setGlobalBusy(false);
    }
  };

  const handleHeroAsk = (e) => {
    e.preventDefault();
    const text = heroPrompt.trim();
    if (!text) return;
    setHeroPrompt("");
    setTab("critic");
    setTimeout(() => sendGlobalQuestion(text), 40);
  };

  const handlePrepareBooking = async () => {
    if (!activeScreeningId || !selectedSeats.length) return;
    try {
      const pending = await api.prepareBooking({
        screeningId: activeScreeningId,
        seats: selectedSeats,
        role,
      });
      setPendingAction(pending);
      setConfirmResult(null);
    } catch (e) {
      showToast(e.message);
    }
  };

  const handleConfirmBooking = async () => {
    if (!pendingAction) return;
    setConfirmBusy(true);
    try {
      const res = await api.confirmBooking({
        actionId: pendingAction.action_id,
        role,
      });
      setConfirmResult(res);
      showToast(
        res.replayed
          ? "Ідемпотентний повтор: дубль не створено!"
          : "Бронювання підтверджено!"
      );
      if (activeScreeningId) {
        const refreshed = await api.getSeats(activeScreeningId, partySize);
        setSeatMap(refreshed);
        setSelectedSeats([]);
      }
      loadMovies();
    } catch (e) {
      showToast(e.message);
    } finally {
      setConfirmBusy(false);
    }
  };

  const handleCancelBooking = async (bookingId) => {
    try {
      await api.cancelBooking({ bookingId, role });
      showToast("Бронювання скасовано.");
      loadBookings();
      loadMovies();
    } catch (e) {
      showToast(e.message);
    }
  };

  const handleToggleScreening = async (screening) => {
    const nextStatus = screening.status === "scheduled" ? "cancelled" : "scheduled";
    try {
      await api.updateScreeningStatus({
        screeningId: screening.id,
        status: nextStatus,
        role,
      });
      showToast(
        nextStatus === "cancelled"
          ? `Сеанс ${screening.id} скасовано.`
          : `Сеанс ${screening.id} відновлено.`
      );
      loadCuratorPanel();
      loadMovies();
    } catch (e) {
      showToast(e.message);
    }
  };

  const isLiveLLM = useMemo(() => {
    return health && String(health.llm_mode || "").startsWith("live_");
  }, [health]);

  const handleHideBooking = (bookingId) => {
    setHiddenBookingIds((prev) => {
      const next = prev.includes(bookingId) ? prev : [...prev, bookingId];
      try {
        localStorage.setItem("cineclub_hidden_bookings", JSON.stringify(next));
      } catch {

      }
      return next;
    });
    showToast("Картку приховано зі списку (запис лишився в БД для аудиту).");
  };

  const handleRestoreHiddenBookings = () => {
    setHiddenBookingIds([]);
    try {
      localStorage.removeItem("cineclub_hidden_bookings");
    } catch {

    }
    showToast("Приховані картки знову показано.");
  };

  const visibleBookings = useMemo(
    () => bookings.filter((b) => !hiddenBookingIds.includes(b.id)),
    [bookings, hiddenBookingIds]
  );

  const bookingCounts = useMemo(() => {
    const active = visibleBookings.filter((b) => b.status === "confirmed").length;
    const cancelled = visibleBookings.filter((b) => b.status !== "confirmed").length;
    return { all: visibleBookings.length, active, cancelled };
  }, [visibleBookings]);

  const filteredBookings = useMemo(() => {
    if (bookingStatusFilter === "active") {
      return visibleBookings.filter((b) => b.status === "confirmed");
    }
    if (bookingStatusFilter === "cancelled") {
      return visibleBookings.filter((b) => b.status !== "confirmed");
    }
    return visibleBookings;
  }, [visibleBookings, bookingStatusFilter]);

  const hiddenPresentCount = useMemo(
    () => bookings.filter((b) => hiddenBookingIds.includes(b.id)).length,
    [bookings, hiddenBookingIds]
  );

  const curatorDates = useMemo(() => {
    const counts = {};
    for (const s of curatorScreenings) {
      counts[s.show_date] = (counts[s.show_date] || 0) + 1;
    }
    return Object.entries(counts).sort(([a], [b]) => a.localeCompare(b));
  }, [curatorScreenings]);

  const filteredCuratorScreenings = useMemo(() => {
    if (curatorDateFilter === "all") return curatorScreenings;
    return curatorScreenings.filter((s) => s.show_date === curatorDateFilter);
  }, [curatorScreenings, curatorDateFilter]);

  const totalSelectedPrice = useMemo(() => {
    if (!seatMap?.screening) return 0;
    return selectedSeats.length * seatMap.screening.price_uah;
  }, [selectedSeats, seatMap]);

  return (
    <div className="app-root">

      <header className="navbar">
        <div className="navbar-inner">
          <div className="brand" onClick={() => setTab("catalog")}>
            <div className="brand-mark">
              <Film size={20} />
            </div>
            <div>
              <span className="brand-title">CineClub Studio</span>
              <span className="brand-sub">AI-кінотеатр & кіноман</span>
            </div>
          </div>

          <nav className="nav-tabs">
            <button
              className={`nav-tab ${tab === "catalog" ? "active" : ""}`}
              onClick={() => setTab("catalog")}
            >
              <Film size={15} /> Афіша
            </button>
            <button
              className={`nav-tab ${tab === "critic" ? "active" : ""}`}
              onClick={() => setTab("critic")}
            >
              <Sparkles size={15} /> AI-Кіноман
            </button>
            <button
              className={`nav-tab ${tab === "bookings" ? "active" : ""}`}
              onClick={() => setTab("bookings")}
            >
              <Ticket size={15} /> Бронювання
            </button>
            <button
              className={`nav-tab ${tab === "curator" ? "active" : ""}`}
              onClick={() => setTab("curator")}
            >
              <Shield size={15} /> Куратор
            </button>
          </nav>

          <div className="nav-right">
            <span
              className={`status-pill ${isLiveLLM ? "live" : "degraded"}`}
              title={`Режим LLM: ${health?.llm_mode || "..."}`}
            >
              {isLiveLLM ? <ShieldCheck size={13} /> : <AlertTriangle size={13} />}
              {isLiveLLM ? "AI Live" : "Fallback"}
            </span>

            <div
              className="role-switch"
              title="Навчальний перемикач ролі (заміна JWT-сесії для демонстрації безпеки)"
            >
              <button
                className={`role-btn ${role === "viewer" ? "active" : ""}`}
                onClick={() => setRole("viewer")}
              >
                Глядач
              </button>
              <button
                className={`role-btn ${role === "curator" ? "active" : ""}`}
                onClick={() => setRole("curator")}
              >
                Куратор
              </button>
            </div>
          </div>
        </div>
      </header>

      <div className="app-shell">

      {toast && (
        <div className="alert info" style={{ position: "fixed", bottom: 20, right: 20, zIndex: 90, maxWidth: 380 }}>
          <Sparkles size={16} />
          <span>{toast}</span>
        </div>
      )}

      {globalError && (
        <div className="alert warn">
          <AlertTriangle size={16} />
          <span>{globalError}</span>
        </div>
      )}

      {tab === "catalog" && (
        <main>
          <section className="hero">
            <div className="hero-content">
              <div className="hero-badge">
                <Sparkles size={14} /> Розумний кіноман + живий розклад залів
              </div>
              <h1>
                Обирай фільм без спойлерів.
                <br />
                Обговорюй фінал після титрів.
              </h1>
              <p>
                Спитай AI про будь-яке кіно, настрій чи порівняння — а система одразу
                звірить реальні сеанси, ціни та вільні місця у CineClub Studio.
              </p>
              <form className="hero-ask" onSubmit={handleHeroAsk}>
                <input
                  value={heroPrompt}
                  onChange={(e) => setHeroPrompt(e.target.value)}
                  placeholder="Наприклад: щось затишне для побачення без жахів..."
                />
                <button className="btn-primary" type="submit">
                  <Sparkles size={16} /> Спитати AI
                </button>
              </form>
            </div>
            <div className="hero-prompts">
              <span className="hero-prompts-label">Спробуй запитати:</span>
              {GLOBAL_STARTERS.slice(0, 3).map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  className="hero-prompt-chip"
                  onClick={() => {
                    setTab("critic");
                    setTimeout(() => sendGlobalQuestion(prompt), 40);
                  }}
                >
                  <Sparkles size={13} />
                  <span>{prompt}</span>
                </button>
              ))}
            </div>
          </section>

          <div className="filters-bar">
            <div className="chips">
              {GENRES.map((g) => (
                <button
                  key={g}
                  className={`chip ${genre === g ? "active" : ""}`}
                  onClick={() => setGenre(g)}
                >
                  {g === "all" ? "Усі жанри" : g}
                </button>
              ))}
            </div>
            <div className="search-box">
              <Search size={15} color="#9ca3af" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Назва або режисер..."
              />
            </div>
          </div>

          {loadingMovies ? (
            <div className="empty-state">Завантаження афіші...</div>
          ) : movies.length === 0 ? (
            <div className="empty-state">
              За цим фільтром фільмів не знайдено. Спробуй інший жанр або запитай AI-кіномана.
            </div>
          ) : (
            <div className="movies-grid">
              {movies.map((m) => (
                <article
                  key={m.id}
                  className="movie-card"
                  onClick={() => openMovie(m.id, "critic")}
                >
                  <div className="poster" style={{ background: m.poster_gradient }}>
                    <img
                      className="poster-img"
                      src={`/posters/${m.id}.jpg`}
                      alt={m.title}
                      loading="lazy"
                      onError={(e) => {
                        e.currentTarget.style.display = "none";
                      }}
                    />
                    <div className="poster-overlay" />
                    <div className="poster-top">
                      <span className="rating-badge">
                        <Star size={12} fill="#f5c542" /> {m.rating}
                      </span>
                      <span className="age-badge">{m.age_rating}</span>
                    </div>
                    <div className="poster-title">
                      <h3>{m.title}</h3>
                      <span>{m.original_title}</span>
                    </div>
                  </div>
                  <div className="card-body">
                    <div className="meta-row">
                      <span className="meta-nowrap">{m.year}</span>
                      <span>•</span>
                      <span className="meta-nowrap">
                        <Clock size={12} style={{ verticalAlign: "-2px" }} /> {m.duration_min} хв
                      </span>
                      <span>•</span>
                      <span className="meta-director" title={m.director}>
                        {m.director}
                      </span>
                    </div>
                    <p className="pitch-clamp">{m.no_spoiler_pitch}</p>
                    <div className="tag-row">
                      {m.genres.slice(0, 3).map((g) => (
                        <span key={g} className="tag">
                          {g}
                        </span>
                      ))}
                    </div>
                    <div className="card-footer">
                      <span>
                        {m.active_screenings_count > 0
                          ? `${m.active_screenings_count} актив. сеанси`
                          : "Немає активних сеансів"}
                      </span>
                      <span className="price-highlight">
                        {m.min_price_uah ? `від ${m.min_price_uah} грн` : "—"}
                      </span>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
        </main>
      )}

      {tab === "critic" && (
        <main>
          <div className="chat-card tall">
            <div className="chat-header">
              <div>
                <h2 style={{ margin: 0, fontSize: "1.6rem" }}>AI-Кіноман CineClub</h2>
                <p style={{ margin: "4px 0 0", color: "var(--text-muted)", fontSize: "0.88rem" }}>
                  Жива розмова про кінематограф, поради під настрій і перевірка реального розкладу з БД
                </p>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <div className="mode-toggle">
                  <button
                    className={`mode-btn safe ${globalMode === "no_spoilers" ? "active" : ""}`}
                    onClick={() => setGlobalMode("no_spoilers")}
                  >
                    <ShieldCheck size={15} /> Без спойлерів
                  </button>
                  <button
                    className={`mode-btn spoiler ${globalMode === "spoilers" ? "active" : ""}`}
                    onClick={() => setGlobalMode("spoilers")}
                  >
                    <ShieldAlert size={15} /> Після перегляду
                  </button>
                </div>
                <button
                  className="btn-secondary"
                  style={{ padding: "8px 12px", fontSize: "0.82rem" }}
                  disabled={globalChat.length <= 1 || globalBusy}
                  onClick={handleClearGlobalChat}
                  title="Почати нову розмову"
                >
                  <Trash2 size={14} /> Очистити
                </button>
              </div>
            </div>

            {globalMode === "spoilers" && (
              <div className="alert warn" style={{ marginBottom: 0 }}>
                <AlertTriangle size={16} />
                <span>Увімкнено режим зі спойлерами: AI може обговорювати фінали та сюжетні твісти.</span>
              </div>
            )}

            <div className="chips">
              {GLOBAL_STARTERS.map((s) => (
                <button
                  key={s}
                  className="chip"
                  onClick={() => sendGlobalQuestion(s)}
                >
                  {s}
                </button>
              ))}
            </div>

            <div className="chat-messages">
              {globalChat.map((m, idx) => (
                <CriticMessage
                  key={idx}
                  message={m}
                  mode={globalMode}
                  onFollowUp={(f) => sendGlobalQuestion(f)}
                  onOpenMovie={(movieId, targetTab, scrId) => openMovie(movieId, targetTab, scrId)}
                />
              ))}
              {globalBusy && (
                <div className="msg assistant typing">
                  <span className="typing-dot" />
                  <span className="typing-dot" />
                  <span className="typing-dot" />
                  <span>Підбираю як справжній кіноман...</span>
                </div>
              )}
              <div ref={globalChatEndRef} />
            </div>

            <form
              className="chat-input-row"
              onSubmit={(e) => {
                e.preventDefault();
                sendGlobalQuestion();
              }}
            >
              <input
                value={globalInput}
                onChange={(e) => setGlobalInput(e.target.value)}
                placeholder="Запитай про фільм, режисера, настрій або сеанси на сьогодні..."
              />
              <button className="btn-primary" type="submit" disabled={globalBusy}>
                <Send size={15} /> Надіслати
              </button>
            </form>
          </div>
        </main>
      )}

      {tab === "bookings" && (
        <main>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 16 }}>
            <div>
              <h2 style={{ margin: 0 }}>
                {role === "curator" ? "Усі бронювання кінотеатру" : "Мої бронювання"}
              </h2>
              <p style={{ margin: "4px 0 0", color: "var(--text-muted)", fontSize: "0.86rem" }}>
                Записи зберігаються в SQLite з унікальним захистом від double-booking та idempotency key.
              </p>
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              {hiddenPresentCount > 0 && (
                <button className="btn-secondary" onClick={handleRestoreHiddenBookings}>
                  Показати приховані ({hiddenPresentCount})
                </button>
              )}
              <button className="btn-secondary" onClick={loadBookings}>
                <RefreshCw size={14} /> Оновити
              </button>
            </div>
          </div>

          {visibleBookings.length > 0 && (
            <div className="chips" style={{ marginBottom: 16 }}>
              <button
                className={`chip ${bookingStatusFilter === "all" ? "active" : ""}`}
                onClick={() => setBookingStatusFilter("all")}
              >
                Усі ({bookingCounts.all})
              </button>
              <button
                className={`chip ${bookingStatusFilter === "active" ? "active" : ""}`}
                onClick={() => setBookingStatusFilter("active")}
              >
                Активні ({bookingCounts.active})
              </button>
              <button
                className={`chip ${bookingStatusFilter === "cancelled" ? "active" : ""}`}
                onClick={() => setBookingStatusFilter("cancelled")}
              >
                Скасовані ({bookingCounts.cancelled})
              </button>
            </div>
          )}

          {filteredBookings.length === 0 ? (
            <div className="empty-state">
              {bookings.length === 0
                ? "Поки немає бронювань. Відкрий будь-який фільм на афіші й обери місця на схемі залу!"
                : bookingStatusFilter === "active"
                ? "Немає активних бронювань. Перемкни на «Скасовані» або «Усі», щоб переглянути історію."
                : "Список порожній. Можеш відновити приховані картки кнопкою вище або створити нове бронювання."}
            </div>
          ) : (
            <div className="ticket-list">
              {filteredBookings.map((b) => (
                <div
                  key={b.id}
                  className={`ticket-card ${b.status !== "confirmed" ? "cancelled" : ""}`}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <strong style={{ fontSize: "1.05rem" }}>{b.movie_title}</strong>
                    <span className={`mini-badge ${b.status === "confirmed" ? "ok" : "warn"}`}>
                      {b.status === "confirmed" ? "Підтверджено" : "Скасовано"}
                    </span>
                  </div>
                  <div className="meta-row">
                    <Calendar size={13} /> {b.show_date} {b.show_time} • {b.hall_name} ({b.format})
                  </div>
                  <div style={{ fontSize: "0.9rem" }}>
                    Місця: <strong style={{ color: "var(--gold)" }}>{b.seats.join(", ")}</strong> •{" "}
                    <strong>{b.total_price_uah} грн</strong>
                  </div>
                  <div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                    ID: <code>{b.id}</code> • Action: <code>{b.action_id}</code>
                  </div>
                  {b.status === "confirmed" ? (
                    <div style={{ marginTop: 4 }}>
                      <button
                        className="btn-danger"
                        onClick={() => handleCancelBooking(b.id)}
                      >
                        <Trash2 size={14} /> Скасувати квитки
                      </button>
                    </div>
                  ) : (
                    <div style={{ marginTop: 4 }}>
                      <button
                        className="btn-secondary"
                        style={{ padding: "6px 12px", fontSize: "0.8rem" }}
                        onClick={() => handleHideBooking(b.id)}
                      >
                        <X size={13} /> Прибрати зі списку
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </main>
      )}

      {tab === "curator" && (
        <main>
          <div style={{ marginBottom: 20 }}>
            <h2 style={{ margin: 0 }}>Панель куратора й аудит</h2>
            <p style={{ margin: "4px 0 0", color: "var(--text-muted)", fontSize: "0.86rem" }}>
              Доступна лише ролі <code>curator</code>. Тут можна змінити статус сеансу (1 факт у БД) та побачити маскований слід дій.
            </p>
          </div>

          {curatorError ? (
            <div className="empty-state" style={{ borderColor: "rgba(251, 113, 133, 0.45)" }}>
              <Lock size={34} color="#fb7185" style={{ marginBottom: 10 }} />
              <h3 style={{ margin: "0 0 8px", color: "#fecdd3" }}>
                HTTP {curatorError.status} — Доступ заборонено
              </h3>
              <p style={{ maxWidth: 480, margin: "0 auto 14px" }}>{curatorError.message}</p>
              <p style={{ fontSize: "0.82rem", color: "var(--text-muted)" }}>
                Перемкни роль у верхньому правому куті на <strong>«Куратор»</strong>, щоб відкрити керування сеансами та маскований журнал аудиту.
              </p>
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
              <section>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10, marginBottom: 12 }}>
                  <h3 style={{ margin: 0 }}>Управління сеансами</h3>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <button
                      className="btn-secondary"
                      style={{ padding: "7px 14px", fontSize: "0.83rem" }}
                      onClick={() => {
                        setShowAddMovie((v) => !v);
                        if (!showAddMovie) setShowAddScreening(false);
                      }}
                    >
                      {showAddMovie ? <X size={14} /> : <Film size={14} />}
                      {showAddMovie ? "Закрити" : "Новий фільм"}
                    </button>
                    <button
                      className={showAddScreening ? "btn-secondary" : "btn-primary"}
                      style={{ padding: "7px 14px", fontSize: "0.83rem" }}
                      onClick={() => {
                        setShowAddScreening((v) => !v);
                        if (!showAddScreening) setShowAddMovie(false);
                      }}
                    >
                      {showAddScreening ? <X size={14} /> : <Plus size={14} />}
                      {showAddScreening ? "Закрити форму" : "Додати сеанс"}
                    </button>
                  </div>
                </div>

                {showAddMovie && (
                  <form className="curator-form-card" onSubmit={handleCreateMovie}>
                    <div className="curator-form-grid">
                      <label className="curator-field">
                        <span>Назва фільму *</span>
                        <input
                          type="text"
                          value={newMovie.title}
                          onChange={(e) => setNewMovie((p) => ({ ...p, title: e.target.value }))}
                          placeholder="Напр.: Оппенгеймер"
                          required
                        />
                      </label>
                      <label className="curator-field">
                        <span>Оригінальна назва</span>
                        <input
                          type="text"
                          value={newMovie.originalTitle}
                          onChange={(e) => setNewMovie((p) => ({ ...p, originalTitle: e.target.value }))}
                          placeholder="Oppenheimer"
                        />
                      </label>
                      <label className="curator-field">
                        <span>Режисер</span>
                        <input
                          type="text"
                          value={newMovie.director}
                          onChange={(e) => setNewMovie((p) => ({ ...p, director: e.target.value }))}
                          placeholder="Крістофер Нолан"
                        />
                      </label>
                      <label className="curator-field">
                        <span>Рік</span>
                        <input
                          type="number"
                          min={1900}
                          max={2035}
                          value={newMovie.year}
                          onChange={(e) => setNewMovie((p) => ({ ...p, year: e.target.value }))}
                        />
                      </label>
                      <label className="curator-field">
                        <span>Тривалість (хв)</span>
                        <input
                          type="number"
                          min={30}
                          max={420}
                          value={newMovie.durationMin}
                          onChange={(e) => setNewMovie((p) => ({ ...p, durationMin: e.target.value }))}
                        />
                      </label>
                      <label className="curator-field">
                        <span>Рейтинг (1–10)</span>
                        <input
                          type="number"
                          step="0.1"
                          min={1}
                          max={10}
                          value={newMovie.rating}
                          onChange={(e) => setNewMovie((p) => ({ ...p, rating: e.target.value }))}
                        />
                      </label>
                      <label className="curator-field">
                        <span>Віковий рейтинг</span>
                        <select
                          value={newMovie.ageRating}
                          onChange={(e) => setNewMovie((p) => ({ ...p, ageRating: e.target.value }))}
                        >
                          <option value="0+">0+</option>
                          <option value="6+">6+</option>
                          <option value="12+">12+</option>
                          <option value="16+">16+</option>
                          <option value="18+">18+</option>
                        </select>
                      </label>
                      <label className="curator-field">
                        <span>Жанри (через кому)</span>
                        <input
                          type="text"
                          value={newMovie.genresText}
                          onChange={(e) => setNewMovie((p) => ({ ...p, genresText: e.target.value }))}
                          placeholder="Драма, Фантастика"
                        />
                      </label>
                    </div>
                    <div className="curator-field" style={{ marginTop: 12 }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                        <span>Короткий опис (без спойлерів)</span>
                        <button
                          type="button"
                          className="btn-secondary"
                          style={{ padding: "4px 10px", fontSize: "0.75rem" }}
                          disabled={generatingPitch}
                          onClick={handleGenerateMoviePitch}
                        >
                          <Sparkles size={12} color="#f5c542" />
                          {generatingPitch ? "Генерую..." : "Згенерувати AI"}
                        </button>
                      </div>
                      <input
                        type="text"
                        value={newMovie.pitch}
                        onChange={(e) => setNewMovie((p) => ({ ...p, pitch: e.target.value }))}
                        placeholder="Залиш порожнім — AI згенерує автоматично при збереженні..."
                        maxLength={600}
                      />
                    </div>
                    <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 12 }}>
                      <button
                        type="button"
                        className="btn-secondary"
                        onClick={() => setShowAddMovie(false)}
                      >
                        Скасувати
                      </button>
                      <button type="submit" className="btn-primary" disabled={addingMovie}>
                        <Film size={14} /> {addingMovie ? "Додаю..." : "Зберегти фільм"}
                      </button>
                    </div>
                  </form>
                )}

                {showAddScreening && (
                  <form className="curator-form-card" onSubmit={handleCreateScreening}>
                    <div className="curator-form-grid">
                      <label className="curator-field">
                        <span>Фільм</span>
                        <select
                          value={newScreening.movieId}
                          onChange={(e) => setNewScreening((p) => ({ ...p, movieId: e.target.value }))}
                          required
                        >
                          {movies.map((m) => (
                            <option key={m.id} value={m.id}>
                              {m.title} ({m.year})
                            </option>
                          ))}
                        </select>
                      </label>
                      <label className="curator-field">
                        <span>Зал</span>
                        <select
                          value={newScreening.hallId}
                          onChange={(e) => {
                            const hId = e.target.value;
                            const chosen = curatorHalls.find((h) => h.id === hId);
                            setNewScreening((p) => ({
                              ...p,
                              hallId: hId,
                              format: chosen?.hall_type === "IMAX" ? "IMAX" : p.format === "IMAX" ? "2D" : p.format,
                            }));
                          }}
                          required
                        >
                          {curatorHalls.map((h) => (
                            <option key={h.id} value={h.id}>
                              {h.name} ({h.total_seats} місць)
                            </option>
                          ))}
                        </select>
                      </label>
                      <label className="curator-field">
                        <span>Дата</span>
                        <input
                          type="date"
                          value={newScreening.showDate}
                          onChange={(e) => setNewScreening((p) => ({ ...p, showDate: e.target.value }))}
                          required
                        />
                      </label>
                      <label className="curator-field">
                        <span>Час</span>
                        <input
                          type="time"
                          value={newScreening.showTime}
                          onChange={(e) => setNewScreening((p) => ({ ...p, showTime: e.target.value }))}
                          required
                        />
                      </label>
                      <label className="curator-field">
                        <span>Формат</span>
                        <select
                          value={newScreening.format}
                          onChange={(e) => setNewScreening((p) => ({ ...p, format: e.target.value }))}
                        >
                          <option value="2D">2D</option>
                          <option value="3D">3D</option>
                          <option value="IMAX">IMAX</option>
                        </select>
                      </label>
                      <label className="curator-field">
                        <span>Мова</span>
                        <input
                          type="text"
                          value={newScreening.language}
                          onChange={(e) => setNewScreening((p) => ({ ...p, language: e.target.value }))}
                          maxLength={24}
                          placeholder="UKR"
                        />
                      </label>
                      <label className="curator-field">
                        <span>Ціна (грн)</span>
                        <input
                          type="number"
                          min={1}
                          max={5000}
                          value={newScreening.priceUah}
                          onChange={(e) => setNewScreening((p) => ({ ...p, priceUah: e.target.value }))}
                          required
                        />
                      </label>
                    </div>
                    <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 12 }}>
                      <button
                        type="button"
                        className="btn-secondary"
                        onClick={() => setShowAddScreening(false)}
                      >
                        Скасувати
                      </button>
                      <button type="submit" className="btn-primary" disabled={addingScreening}>
                        <Plus size={14} /> {addingScreening ? "Зберігаю..." : "Створити сеанс"}
                      </button>
                    </div>
                  </form>
                )}

                {curatorDates.length > 0 && (
                  <div className="chips" style={{ marginBottom: 12 }}>
                    <button
                      className={`chip ${curatorDateFilter === "all" ? "active" : ""}`}
                      onClick={() => setCuratorDateFilter("all")}
                    >
                      Усі дати ({curatorScreenings.length})
                    </button>
                    {curatorDates.map(([dateStr, count]) => (
                      <button
                        key={dateStr}
                        className={`chip ${curatorDateFilter === dateStr ? "active" : ""}`}
                        onClick={() => setCuratorDateFilter(dateStr)}
                      >
                        {dateStr} ({count})
                      </button>
                    ))}
                  </div>
                )}
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>ID</th>
                        <th>Фільм</th>
                        <th>Дата / час</th>
                        <th>Зал</th>
                        <th>Вільно</th>
                        <th>Статус</th>
                        <th>Дія</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredCuratorScreenings.map((s) => (
                        <tr key={s.id}>
                          <td><code>{s.id}</code></td>
                          <td>{s.movie_title}</td>
                          <td>{s.show_date} {s.show_time}</td>
                          <td>{s.hall_name} ({s.format})</td>
                          <td>{s.available_seats} / {s.total_seats}</td>
                          <td>
                            <span className={`mini-badge ${s.status === "scheduled" ? "ok" : "warn"}`}>
                              {s.status === "scheduled" ? "Активний" : "Скасований"}
                            </span>
                          </td>
                          <td>
                            <button
                              className={s.status === "scheduled" ? "btn-danger" : "btn-secondary"}
                              onClick={() => handleToggleScreening(s)}
                            >
                              {s.status === "scheduled" ? "Скасувати" : "Відновити"}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>

              <section>
                <h3 style={{ margin: "0 0 12px" }}>Маскований журнал аудиту</h3>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Trace ID</th>
                        <th>Актор</th>
                        <th>Роль</th>
                        <th>Подія</th>
                        <th>Результат</th>
                        <th>Деталі</th>
                        <th>Час</th>
                      </tr>
                    </thead>
                    <tbody>
                      {auditLogs.map((log) => (
                        <tr key={log.id}>
                          <td><code>{log.trace_id}</code></td>
                          <td>{log.actor_masked}</td>
                          <td>{log.role}</td>
                          <td>{log.event}</td>
                          <td>
                            <span className={`mini-badge ${log.outcome.includes("blocked") || log.outcome === "degraded" ? "warn" : "ok"}`}>
                              {log.outcome}
                            </span>
                          </td>
                          <td style={{ maxWidth: 280, fontSize: "0.78rem", color: "var(--text-muted)" }}>
                            {log.details}
                          </td>
                          <td style={{ fontSize: "0.75rem", whiteSpace: "nowrap" }}>{log.created_at}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </div>
          )}
        </main>
      )}

      {selectedMovieId && movieDetail && (
        <div className="modal-backdrop" onClick={() => setSelectedMovieId(null)}>
          <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
            <div className="modal-hero" style={{ background: movieDetail.poster_gradient }}>
              <img
                className="poster-img"
                src={`/posters/${movieDetail.id}.jpg`}
                alt={movieDetail.title}
                onError={(e) => {
                  e.currentTarget.style.display = "none";
                }}
              />
              <div className="poster-overlay modal" />
              <div className="modal-hero-content">
                <div style={{ display: "flex", gap: 8, marginBottom: 8 }}>
                  <span className="rating-badge">
                    <Star size={12} fill="#f5c542" /> {movieDetail.rating}
                  </span>
                  <span className="age-badge">{movieDetail.age_rating}</span>
                  <span className="age-badge">{movieDetail.duration_min} хв</span>
                </div>
                <h2 style={{ margin: 0, fontSize: "2rem" }}>{movieDetail.title}</h2>
                <p style={{ margin: "4px 0 0", opacity: 0.9 }}>
                  {movieDetail.original_title} • {movieDetail.year} • Реж. {movieDetail.director}
                </p>
              </div>
              <button className="icon-btn" onClick={() => setSelectedMovieId(null)}>
                <X size={18} />
              </button>
            </div>

            <div className="modal-content">
              <p style={{ marginTop: 0, color: "#d1d5db", lineHeight: 1.55 }}>
                {movieDetail.no_spoiler_pitch}
              </p>

              <div className="sub-tabs">
                <button
                  className={`sub-tab ${modalTab === "critic" ? "active" : ""}`}
                  onClick={() => setModalTab("critic")}
                >
                  <MessageSquare size={15} /> AI-Кіноман
                </button>
                <button
                  className={`sub-tab ${modalTab === "seats" ? "active" : ""}`}
                  onClick={() => setModalTab("seats")}
                >
                  <Ticket size={15} /> Сеанси й місця ({movieScreenings.length})
                </button>
              </div>

              {modalTab === "critic" ? (
                <div className="chat-card">
                  <div className="chat-header">
                    <span style={{ fontSize: "0.86rem", color: "var(--text-muted)" }}>
                      Обговорення фільму «{movieDetail.title}»
                    </span>
                    <div className="mode-toggle">
                      <button
                        className={`mode-btn safe ${movieMode === "no_spoilers" ? "active" : ""}`}
                        onClick={() => setMovieMode("no_spoilers")}
                      >
                        <ShieldCheck size={14} /> Без спойлерів
                      </button>
                      <button
                        className={`mode-btn spoiler ${movieMode === "spoilers" ? "active" : ""}`}
                        onClick={() => setMovieMode("spoilers")}
                      >
                        <ShieldAlert size={14} /> Після перегляду
                      </button>
                    </div>
                  </div>

                  {movieMode === "spoilers" && (
                    <div className="alert warn" style={{ marginBottom: 0 }}>
                      <AlertTriangle size={15} />
                      <span>Обережно: у цьому режимі AI може розкрити фінал та ключові повороти сюжету!</span>
                    </div>
                  )}

                  <div className="chips">
                    {(movieMode === "spoilers"
                      ? ["Поясни фінал цього фільму", "Які приховані символи тут є?", "Що подивитися після цього?"]
                      : ["Чи підійде цей фільм для побачення?", "Кому він точно сподобається?", "Чому варто подивитися на великому екрані?"]
                    ).map((q) => (
                      <button key={q} className="chip" onClick={() => sendMovieQuestion(q)}>
                        {q}
                      </button>
                    ))}
                  </div>

                  <div className="chat-messages" style={{ maxHeight: 300 }}>
                    {movieChat.length === 0 ? (
                      <div style={{ color: "var(--text-muted)", fontSize: "0.88rem", padding: "12px 4px" }}>
                        Натисни підказку вище або напиши своє запитання — AI відповість у вибраному режимі.
                      </div>
                    ) : (
                      movieChat.map((m, i) => (
                        <CriticMessage
                          key={i}
                          message={m}
                          mode={movieMode}
                          onFollowUp={(f) => sendMovieQuestion(f)}
                          onOpenMovie={(movieId, targetTab, scrId) => {
                            if (movieId === movieDetail.id && targetTab === "seats") {
                              if (scrId) setActiveScreeningId(scrId);
                              setModalTab("seats");
                              return;
                            }
                            openMovie(movieId, targetTab, scrId);
                          }}
                          showScreenings={true}
                          hideCatalogCards={true}
                        />
                      ))
                    )}
                    {movieBusy && (
                      <div className="msg assistant typing">
                        <span className="typing-dot" />
                        <span className="typing-dot" />
                        <span className="typing-dot" />
                        <span>Формую відповідь...</span>
                      </div>
                    )}
                    <div ref={movieChatEndRef} />
                  </div>

                  <form
                    className="chat-input-row"
                    onSubmit={(e) => {
                      e.preventDefault();
                      sendMovieQuestion();
                    }}
                  >
                    <input
                      value={movieInput}
                      onChange={(e) => setMovieInput(e.target.value)}
                      placeholder="Спитай про атмосферу, фінал, порівняння з іншими фільмами..."
                    />
                    <button className="btn-primary" type="submit" disabled={movieBusy}>
                      <Send size={15} />
                    </button>
                  </form>
                </div>
              ) : (
                <div>
                  <div className="screening-list">
                    {movieScreenings.map((s) => (
                      <button
                        key={s.id}
                        className={`screening-chip ${activeScreeningId === s.id ? "active" : ""} ${s.status === "cancelled" ? "cancelled" : ""}`}
                        onClick={() => setActiveScreeningId(s.id)}
                      >
                        <strong>
                          {s.show_date} • {s.show_time}
                        </strong>
                        <div style={{ fontSize: "0.75rem", opacity: 0.85 }}>
                          {s.hall_name} • {s.format} • {s.price_uah} грн
                        </div>
                        <div style={{ fontSize: "0.72rem" }}>
                          {s.status === "cancelled" ? "СКАСОВАНО" : `Вільно: ${s.available_seats}`}
                        </div>
                      </button>
                    ))}
                  </div>

                  {seatMap && (
                    <>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.86rem" }}>
                          <Users size={15} color="#f5c542" />
                          <span>Кількість людей для автопідбору:</span>
                          {[1, 2, 3, 4].map((n) => (
                            <button
                              key={n}
                              className={`chip ${partySize === n ? "active" : ""}`}
                              style={{ padding: "4px 10px" }}
                              onClick={() => setPartySize(n)}
                            >
                              {n}
                            </button>
                          ))}
                        </div>
                        {seatMap.recommended_seats?.length > 0 && seatMap.screening.status === "scheduled" && (
                          <button className="btn-secondary" onClick={applyRecommendedSeats}>
                            <Sparkles size={14} color="#f5c542" /> Обрати найкращі:{" "}
                            {seatMap.recommended_seats.join(", ")}
                          </button>
                        )}
                      </div>

                      {seatMap.screening.status === "cancelled" && (
                        <div className="alert warn" style={{ marginTop: 12 }}>
                          <AlertTriangle size={16} />
                          <span>Цей сеанс скасовано куратором. Бронювання заблоковано.</span>
                        </div>
                      )}

                      <div className="screen-curve">ЕКРАН</div>
                      <div className="seat-grid">
                        {seatMap.rows.map((row, idx) => (
                          <div key={idx} className="seat-row">
                            <span className="row-label">{row[0]?.row}</span>
                            {row.map((seat) => (
                              <button
                                key={seat.code}
                                disabled={seat.occupied || seatMap.screening.status !== "scheduled"}
                                className={`seat ${seat.occupied ? "occupied" : ""} ${seat.recommended ? "recommended" : ""} ${selectedSeats.includes(seat.code) ? "selected" : ""}`}
                                onClick={() => toggleSeat(seat)}
                                title={seat.code}
                              >
                                {seat.number}
                              </button>
                            ))}
                            <span className="row-label">{row[0]?.row}</span>
                          </div>
                        ))}
                      </div>

                      <div className="legend">
                        <span><i className="dot" style={{ background: "#1a1f2e", border: "1px solid #444" }} /> Вільне</span>
                        <span><i className="dot" style={{ background: "rgba(245,197,66,0.22)", border: "1px solid #f5c542" }} /> Рекомендоване</span>
                        <span><i className="dot" style={{ background: "#f5c542" }} /> Обране</span>
                        <span><i className="dot" style={{ background: "#22151a", border: "1px solid #553" }} /> Зайняте</span>
                      </div>

                      <div className="summary-bar">
                        <div>
                          <div style={{ fontSize: "0.86rem", color: "var(--text-muted)" }}>
                            Обрані місця:{" "}
                            <strong style={{ color: "var(--text)" }}>
                              {selectedSeats.length ? selectedSeats.join(", ") : "ще не обрано"}
                            </strong>
                          </div>
                          <div style={{ fontSize: "1.1rem", fontWeight: 700, color: "var(--gold)" }}>
                            До сплати: {totalSelectedPrice} грн
                          </div>
                        </div>
                        <button
                          className="btn-primary"
                          disabled={!selectedSeats.length || seatMap.screening.status !== "scheduled"}
                          onClick={handlePrepareBooking}
                        >
                          <Ticket size={16} /> Підготувати бронювання
                        </button>
                      </div>
                    </>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {pendingAction && (
        <div className="modal-backdrop" onClick={() => setPendingAction(null)}>
          <div className="modal-panel narrow" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
              <h3 style={{ margin: 0, fontSize: "1.4rem" }}>Підтвердження бронювання</h3>
              <button className="icon-btn" onClick={() => setPendingAction(null)}>
                <X size={16} />
              </button>
            </div>

            {!confirmResult ? (
              <>
                <div className="alert info">
                  <ShieldCheck size={16} />
                  <span>Місця ще не заброньовані в базі до натискання кнопки «Підтвердити».</span>
                </div>
                <div style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 18, fontSize: "0.92rem" }}>
                  <div>Фільм: <strong>{pendingAction.movie_title}</strong></div>
                  <div>Сеанс: <strong>{pendingAction.show_date} о {pendingAction.show_time}</strong></div>
                  <div>Зал: <strong>{pendingAction.hall_name}</strong></div>
                  <div>Місця: <strong style={{ color: "var(--gold)" }}>{pendingAction.seats.join(", ")}</strong></div>
                  <div>Сума: <strong style={{ color: "var(--gold)" }}>{pendingAction.total_price_uah} грн</strong></div>
                  <div style={{ fontSize: "0.76rem", color: "var(--text-muted)", marginTop: 4 }}>
                    Action: <code>{pendingAction.action_id}</code> • Fingerprint: <code>{pendingAction.fingerprint}</code>
                  </div>
                </div>
                <div style={{ display: "flex", gap: 10 }}>
                  <button
                    className="btn-primary"
                    style={{ flex: 1 }}
                    disabled={confirmBusy}
                    onClick={handleConfirmBooking}
                  >
                    <CheckCircle2 size={16} /> {confirmBusy ? "Підтверджую..." : "Підтвердити бронювання"}
                  </button>
                  <button className="btn-secondary" onClick={() => setPendingAction(null)}>
                    Скасувати
                  </button>
                </div>
              </>
            ) : (
              <>
                <div className="alert success">
                  <CheckCircle2 size={18} />
                  <span>
                    {confirmResult.replayed
                      ? "Ідемпотентний повтор! Новий дубль НЕ створено."
                      : "Квитки успішно заброньовано!"}
                  </span>
                </div>
                <div style={{ fontSize: "0.88rem", color: "var(--text-muted)", marginBottom: 18 }}>
                  Booking ID: <code>{confirmResult.booking.id}</code> • Місця:{" "}
                  <strong style={{ color: "var(--gold)" }}>{confirmResult.booking.seats.join(", ")}</strong>
                </div>
                <div style={{ display: "flex", gap: 10 }}>
                  <button className="btn-secondary" onClick={handleConfirmBooking} disabled={confirmBusy}>
                    Повторити confirm (перевірка ідемпотентності)
                  </button>
                  <button
                    className="btn-primary"
                    onClick={() => {
                      setPendingAction(null);
                      setConfirmResult(null);
                    }}
                  >
                    Готово
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
      </div>
    </div>
  );
}
