const API_BASE = "";

async function request(path, { method = "GET", body, role = "viewer", userId } = {}) {
  const headers = {
    "X-Demo-Role": role,
    "X-Demo-User": userId || (role === "curator" ? "demo-curator" : "demo-viewer"),
  };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }

  if (!res.ok) {
    const err = new Error(
      (data && (data.detail || data.message)) || `Помилка запиту (${res.status})`
    );
    err.status = res.status;
    err.payload = data;
    throw err;
  }
  return data;
}

export const api = {
  health: () => request("/api/health"),
  listMovies: ({ genre, q } = {}) => {
    const params = new URLSearchParams();
    if (genre && genre !== "all") params.set("genre", genre);
    if (q && q.trim()) params.set("q", q.trim());
    const qs = params.toString();
    return request(`/api/movies${qs ? `?${qs}` : ""}`);
  },
  getMovie: (movieId) => request(`/api/movies/${encodeURIComponent(movieId)}`),
  listScreenings: () => request("/api/screenings"),
  listHalls: () => request("/api/halls"),
  generateMoviePitch: ({ title, originalTitle, director, year, genres, role }) =>
    request("/api/curator/movies/generate-pitch", {
      method: "POST",
      role,
      body: {
        title,
        original_title: originalTitle || "",
        director: director || "",
        year: year ? Number(year) : null,
        genres: genres || [],
      },
    }),
  createMovie: ({ title, originalTitle, director, year, durationMin, rating, ageRating, genres, pitch, role }) =>
    request("/api/curator/movies", {
      method: "POST",
      role,
      body: {
        title,
        original_title: originalTitle,
        director,
        year: Number(year),
        duration_min: Number(durationMin),
        rating: Number(rating),
        age_rating: ageRating,
        genres,
        no_spoiler_pitch: pitch,
      },
    }),
  createScreening: ({ movieId, hallId, showDate, showTime, format, language, priceUah, role }) =>
    request("/api/curator/screenings", {
      method: "POST",
      role,
      body: {
        movie_id: movieId,
        hall_id: hallId,
        show_date: showDate,
        show_time: showTime,
        format,
        language,
        price_uah: Number(priceUah),
      },
    }),
  getSeats: (screeningId, partySize = 2) =>
    request(`/api/screenings/${encodeURIComponent(screeningId)}/seats?party_size=${partySize}`),
  askCritic: ({ message, mode, movieId, history, role }) =>
    request("/api/critic", {
      method: "POST",
      role,
      body: { message, mode, movie_id: movieId || null, history: history || [] },
    }),
  prepareBooking: ({ screeningId, seats, role }) =>
    request("/api/bookings/prepare", {
      method: "POST",
      role,
      body: { screening_id: screeningId, seats },
    }),
  confirmBooking: ({ actionId, role }) =>
    request("/api/bookings/confirm", {
      method: "POST",
      role,
      body: { action_id: actionId },
    }),
  listBookings: ({ role }) => request("/api/bookings", { role }),
  cancelBooking: ({ bookingId, role }) =>
    request(`/api/bookings/${encodeURIComponent(bookingId)}`, { method: "DELETE", role }),
  updateScreeningStatus: ({ screeningId, status, role }) =>
    request(`/api/curator/screenings/${encodeURIComponent(screeningId)}`, {
      method: "PATCH",
      role,
      body: { status },
    }),
  getAuditLogs: ({ role }) => request("/api/curator/audit?limit=40", { role }),
};
