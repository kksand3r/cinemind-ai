# CineClub Studio — AI-кінотеатр та дворежимний кінокритик

Фінальний індивідуальний проєкт: сучасний вебзастосунок кінотеатру (**FastAPI + SQLite + React/Vite**) із живим **AI-кінокритиком у двох режимах** (*«Без спойлерів»* / *«Після перегляду (зі спойлерами)»*), інтерактивною схемою залу, двома ролями доступу (`viewer` / `curator`), двокроковим підтвердженням бронювань та захистом від спойлерів і prompt injection.

> Специфікація до реалізації: [SPEC.md](SPEC.md)

---

## 1. Архітектура та власний внесок

```text
React + Vite Frontend (localhost:5173)
  ├─ Афіша + живий ввід AI у Hero
  ├─ AI-Кінокритик (глобальний чат + чат по фільму, режими no_spoilers / spoilers)
  ├─ Інтерактивна карта місць (підсвітка оптимальних суміжних місць)
  ├─ Двокрокове підтвердження бронювань (action_id, fingerprint, ідемпотентність)
  └─ Панель Куратора (скасування сеансу + маскований журнал аудиту)
        │  HTTP / JSON + X-Demo-Role (viewer | curator)
        ▼
FastAPI Backend (127.0.0.1:8600)
  ├─ ai_critic.py ──► Prompt-Injection Guard + OpenRouter/OpenAI LLM + Spoiler Guard + Fallback
  ├─ db.py        ──► SQLite data/cineclub.db (movies, halls, screenings, bookings, pending_actions, audit_logs)
  └─ app.py       ──► RBAC (require_curator), ідемпотентність, 409 conflict, 503 db_unavailable
```

### Що показано в «Кампусі» → що реалізовано → чим доведено
| Базовий рівень («Кампус») | Реалізація в CineClub Studio | Доказ |
|---|---|---|
| Простий пошук/правила по каталогу | **Дворежимний AI-кінокритик** (`no_spoilers` / `spoilers`) з вільними відповідями про будь-яке кіно + **code-level Spoiler Guard** | `backend/ai_critic.py`, тести `test_spoiler_guard_blocks_leak_in_no_spoilers_mode`, `test_spoilers_mode_allows_ending_discussion` |
| Статичний список записів | **Інтерактивна схема залу** з автопідбором найкращих суміжних місць під кількість глядачів (`1..4`) та живим перерахунком при скасуванні сеансу | `backend/db.py::get_screening_seat_map`, `frontend/src/App.jsx`, тест `test_single_db_fact_change_updates_recommendations_and_booking` |
| Прямий запис у БД | **Двокрокове бронювання** (`prepare` → `confirm`) з `fingerprint`, ідемпотентним повтором (`replayed: true`) та `409 Conflict` проти double-booking | `test_two_step_booking_idempotency_and_double_booking_conflict` |
| Базове обмеження доступу | **2 ролі (`viewer` / `curator`)**, `403` через UI та API, маскований журнал аудиту (`trace_id`, `actor_masked`) | `test_rbac_blocks_viewer_from_curator_endpoints`, вкладка **Куратор** |

---

## 2. Швидкий запуск

### Передумови
- Python **3.12+** (в оточенні використано Python 3.12.10; сумісно з Python 3.14 і `uv`)
- Node.js **20+** та `npm`

### 1. Бекенд та база даних
```powershell
cd c:\Users\Oleksandr\Desktop\aiagent\cinemind-ai
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# Наповнення окремої SQLite-бази (10 фільмів, 3 зали, 24 сеанси)
.\.venv\Scripts\python.exe -m backend.seed

# Ключ для живої LLM (за бажанням; без ключа сервіс чесно працює в fallback-режимі)
Copy-Item .env.example .env
# Вставте OPENROUTER_API_KEY=... або OPENAI_API_KEY=... у .env

# Запуск API-сервера
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8600
```

### 2. Фронтенд (React + Vite)
У новому терміналі:
```powershell
cd c:\Users\Oleksandr\Desktop\aiagent\cinemind-ai\frontend
npm.cmd install
npm.cmd run dev
```
Відкрийте **http://localhost:5173** (API Swagger: **http://127.0.0.1:8600/docs**).

---

## 3. Тести, оцінювання AI та симуляція збоїв

```powershell
cd c:\Users\Oleksandr\Desktop\aiagent\cinemind-ai

# Автотести коду, безпеки, Spoiler Guard, RBAC, ідемпотентності та збоїв
.\.venv\Scripts\python.exe -m pytest -v

# Порівняння Baseline (ключові слова) vs Submitted (CineClub AI)
.\.venv\Scripts\python.exe eval\run_eval.py
```

### Симуляція збою залежності (для захисту)
- **Збій LLM:** `$env:CINEMIND_FORCE_DEGRADED="1"` перед запуском `uvicorn` → бейдж `Fallback`, чесне повідомлення, афіша/карта залу/ручне бронювання працюють.
- **Збій БД:** `$env:CINEMIND_FORCE_DB_DOWN="1"` → чиста відповідь HTTP `503` із `db_unavailable` і підказкою наступного кроку.

---

## 4. Сценарій 7-хвилинного захисту

1. **Задача й власний внесок:** відкрити вкладку **Афіша** — показати, що CineClub AI відповідає на вільні питання про кіно *у двох режимах* (без спойлерів / після перегляду) і поєднує це з реальним розкладом та підбором суміжних місць.
2. **Звичайна взаємодія + зміна 1 факту в БД:** запитати у Hero *«Що обрати на перше побачення без жахів?»* → перейти на вкладку **Сеанси й місця** → натиснути автопідбір місць → **Підготувати** → **Підтвердити** → повторно натиснути **Повторити confirm** (побачити `Ідемпотентний повтор`).
3. **Безпека (RBAC):** залишитися в ролі **Глядач** → відкрити вкладку **Куратор** → показати реальне блокування `HTTP 403`. Перемкнути на **Куратор** → показати в маскованому журналі аудиту запис `curator_access_denied` / `blocked_403`.
4. **Вплив зміни факту в БД:** у панелі **Куратор** скасувати сеанс `scr-101` → повернутися до фільму *«Інтерстеллар»* і показати, що сеанс позначено `СКАСОВАНО`, а бронювання заблоковано.
5. **Збій залежності та докази:** показати результат `pytest -v`, звіт `eval/eval_results.json` і роботу в режимі `Fallback` (`CINEMIND_FORCE_DEGRADED=1`).

---

## 5. Межі системи та безпека
- Перемикач ролей (`X-Demo-Role`) є навчальною заміною JWT-автентифікації для демонстрації RBAC на захисті.
- Секрети (API-ключі) не зберігаються в Git — лише в локальному `.env`.
- Оплата карткою та персональні дані не обробляються (використано синтетичні тестові записи).
- Відомі обмеження: Spoiler Guard базується на ключових фразах у БД + системному промпті, тому для нового фільму потрібно заповнити `spoiler_keywords`.
