"""Idempotent seed script for CineClub Studio SQLite database."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .db import connect, init_schema

NOW_ISO = datetime.now(timezone.utc).isoformat(timespec="seconds")

HALLS = [
    (
        "hall-imax",
        "IMAX Зал 1",
        "IMAX",
        6,
        10,
        "Великий лазерний екран, об'ємний звук Dolby Atmos — ідеально для видовищного кіно.",
    ),
    (
        "hall-club",
        "Клубний Зал 2",
        "Club",
        5,
        8,
        "Затишний зал із м'якими кріслами та ідеальною акустикою для драм, комедій і обговорень.",
    ),
    (
        "hall-private",
        "Приватний Міні-зал",
        "Private",
        3,
        6,
        "Камерний простір для кіноклубних показів та невеликих компаній.",
    ),
]

MOVIES = [
    {
        "id": "mov-interstellar",
        "title": "Інтерстеллар",
        "original_title": "Interstellar",
        "director": "Крістофер Нолан",
        "year": 2014,
        "duration_min": 169,
        "rating": 8.9,
        "age_rating": "12+",
        "genres": ["Фантастика", "Драма", "Пригоди"],
        "mood_tags": ["масштабно", "емоційно", "розумне кіно", "космос"],
        "format_tags": ["IMAX", "2D"],
        "no_spoiler_pitch": (
            "Епічна наукова фантастика про групу дослідників, які вирушають крізь кротовину "
            "в пошуках нового дому для людства. Потужна музика Ганса Циммера й сильна історія про зв'язок батька та доньки."
        ),
        "spoiler_notes": (
            "Привид у кімнаті Мерф виявляється самим Купером із п'ятивимірного тесеракту всередині чорної діри Ґарґантюа. "
            "Він передає квантові дані через стрілку годинника, що дозволяє Мерф розв'язати рівняння гравітації та врятувати людство."
        ),
        "spoiler_keywords": ["тесеракт", "привид у кімнаті", "квантові дані через стрілку", "сам купер"],
        "similar_titles": ["Прибуття", "Марсіанин", "Контакт"],
        "poster_gradient": "linear-gradient(135deg, #0b132b 0%, #1c2541 52%, #b07d2b 100%)",
        "accent_color": "#f5c542",
    },
    {
        "id": "mov-dune-2",
        "title": "Дюна: Частина друга",
        "original_title": "Dune: Part Two",
        "director": "Дені Вільнев",
        "year": 2024,
        "duration_min": 166,
        "rating": 8.7,
        "age_rating": "12+",
        "genres": ["Фантастика", "Екшн", "Пригоди"],
        "mood_tags": ["епічно", "масштабно", "візуальний шедевр", "напруга"],
        "format_tags": ["IMAX", "2D"],
        "no_spoiler_pitch": (
            "Продовження історії Пола Атріда серед безкраїх пісків Арракіса. "
            "Вільнев створює гіпнотичне видовище про владу, віру та ціну помсти — найкраще розкривається саме в IMAX."
        ),
        "spoiler_notes": (
            "Пол випиває Воду Життя і стає Квізац Хадерахом, дізнаючись, що Джессіка — донька барона Харконнена. "
            "Він перемагає Фейда-Рауту в дуелі, вимагає шлюбу з принцесою Ірулан, але Чані відвертається від нього, а великі доми відмовляються визнавати владу — починається священна війна."
        ),
        "spoiler_keywords": ["воду життя", "донька барона", "фейда-рауту в дуелі", "священна війна"],
        "similar_titles": ["Інтерстеллар", "Той, хто біжить по лезу 2049", "Лоуренс Аравійський"],
        "poster_gradient": "linear-gradient(135deg, #2b1810 0%, #8c4a1d 55%, #e6a95c 100%)",
        "accent_color": "#f59e0b",
    },
    {
        "id": "mov-arrival",
        "title": "Прибуття",
        "original_title": "Arrival",
        "director": "Дені Вільнев",
        "year": 2016,
        "duration_min": 116,
        "rating": 8.4,
        "age_rating": "12+",
        "genres": ["Фантастика", "Драма", "Детектив"],
        "mood_tags": ["спокійно", "глибоко", "розумне кіно", "емоційно"],
        "format_tags": ["2D"],
        "no_spoiler_pitch": (
            "Камерна, надзвичайно інтелектуальна історія про лінгвістку, яка намагається розшифрувати "
            "мову загадкових прибульців. Замість перестрілок — філософія часу, пам'яті та порозуміння."
        ),
        "spoiler_notes": (
            "Усі «флешбеки» Луїзи про хвору доньку насправді є спогадами з майбутнього. "
            "Вивчаючи нелінійну мову гептаподів, вона починає сприймати час одночасно і свідомо обирає народити Ханну попри трагічну долю."
        ),
        "spoiler_keywords": ["флешбеки", "спогадами з майбутнього", "нелінійну мову", "народити ханну"],
        "similar_titles": ["Інтерстеллар", "Вона", "Соляріс"],
        "poster_gradient": "linear-gradient(135deg, #10252b 0%, #2c5364 60%, #9ab3bd 100%)",
        "accent_color": "#38bdf8",
    },
    {
        "id": "mov-parasite",
        "title": "Паразити",
        "original_title": "Parasite",
        "director": "Пон Чжун Хо",
        "year": 2019,
        "duration_min": 132,
        "rating": 8.6,
        "age_rating": "16+",
        "genres": ["Трилер", "Драма", "Комедія"],
        "mood_tags": ["гостро", "непередбачувано", "чорний гумор", "напруга"],
        "format_tags": ["2D"],
        "no_spoiler_pitch": (
            "Дотепна і водночас тривожна соціальна сатира про дві родини з різних світів. "
            "Стрічка віртуозно змінює настрій від легкої афери до напруженого трилера."
        ),
        "spoiler_notes": (
            "Під будинком багатіїв Парків ховається секретний бункер, де роками живе чоловік попередньої економки. "
            "Під час дня народження спалахує різанина: Кі-тек вбиває містера Парка і змушений переховуватися в тому ж бункері, подаючи синові сигнали абеткою Морзе."
        ),
        "spoiler_keywords": ["секретний бункер", "різанина", "вбиває містера парка", "абеткою морзе"],
        "similar_titles": ["Ножі наголо", "Олдбой", "Трикутник смутку"],
        "poster_gradient": "linear-gradient(135deg, #111c17 0%, #1f4037 55%, #8c9e5e 100%)",
        "accent_color": "#84cc16",
    },
    {
        "id": "mov-grand-budapest",
        "title": "Готель «Ґранд Будапешт»",
        "original_title": "The Grand Budapest Hotel",
        "director": "Вес Андерсон",
        "year": 2014,
        "duration_min": 99,
        "rating": 8.3,
        "age_rating": "12+",
        "genres": ["Комедія", "Пригоди", "Детектив"],
        "mood_tags": ["затишно", "естетика", "легко", "для побачення"],
        "format_tags": ["2D"],
        "no_spoiler_pitch": (
            "Яскрава, мов цукерка, комедійна пригода про харизматичного консьєржа та його відданого учня. "
            "Ідеальний фільм для легкого вечора або першого побачення — короткий, дотепний і візуально бездоганний."
        ),
        "spoiler_notes": (
            "Заповіт мадам Д. був сфальсифікований не Густавом, а справжній другий примірник лежав за картиною «Хлопчик з яблуком». "
            "Попри щасливий фінал із порятунком репутації, згодом Густав гине у потязі, захищаючи Зеро."
        ),
        "spoiler_keywords": ["заповіт мадам", "густав гине", "другий примірник"],
        "similar_titles": ["Амелі", "Ножі наголо", "Королівство повного місяця"],
        "poster_gradient": "linear-gradient(135deg, #4a154b 0%, #a23b72 58%, #f18f8e 100%)",
        "accent_color": "#f472b6",
    },
    {
        "id": "mov-la-la-land",
        "title": "Ла-Ла Ленд",
        "original_title": "La La Land",
        "director": "Дем'єн Шазелл",
        "year": 2016,
        "duration_min": 128,
        "rating": 8.2,
        "age_rating": "12+",
        "genres": ["Романтика", "Мюзикл", "Драма"],
        "mood_tags": ["для побачення", "музика", "затишно", "емоційно"],
        "format_tags": ["2D"],
        "no_spoiler_pitch": (
            "Сонячний і водночас ностальгійний романтичний мюзикл про мрії, джаз і кохання в Лос-Анджелесі. "
            "Наповнений джазовою енергією, танцями на заході сонця й щирими емоціями."
        ),
        "spoiler_notes": (
            "Заради кар'єри Міа й Себастьян розходяться. Через п'ять років вона випадково заходить до його джаз-клубу 'Seb's' уже заміжньою за іншим. "
            "Фінальний монтаж показує «альтернативне життя», де вони залишилися разом, після чого вони мовчки усміхаються й прощаються."
        ),
        "spoiler_keywords": ["розходяться", "альтернативне життя", "заміжньою за іншим", "seb's"],
        "similar_titles": ["Опівночі в Парижі", "Вона", "Почати знову"],
        "poster_gradient": "linear-gradient(135deg, #1d1145 0%, #4b2d83 55%, #f6c453 100%)",
        "accent_color": "#a78bfa",
    },
    {
        "id": "mov-spider-verse",
        "title": "Людина-павук: Крізь Всесвіт",
        "original_title": "Spider-Man: Across the Spider-Verse",
        "director": "Жуакін Душ Сантуш",
        "year": 2023,
        "duration_min": 140,
        "rating": 8.7,
        "age_rating": "12+",
        "genres": ["Анімація", "Екшн", "Фантастика"],
        "mood_tags": ["драйв", "яскраво", "для компанії", "візуальний шедевр"],
        "format_tags": ["IMAX", "3D", "2D"],
        "no_spoiler_pitch": (
            "Вибухова, неймовірно стильна анімація з десятками художніх стилів, потужним саундтреком і теплим гумором. "
            "Чудово заходить і для компанії друзів, і для шанувальників візуального мистецтва."
        ),
        "spoiler_notes": (
            "Майлз виявляється «аномалією», бо павук, який його вкусив, прилетів з Землі-42. "
            "Тікаючи від Міґеля О'Гари, він випадково потрапляє на Землю-42, де його альтер-его стало Блукачем, а батько давно загинув."
        ),
        "spoiler_keywords": ["землі-42", "аномалією", "стало блукачем", "батько давно загинув"],
        "similar_titles": ["Людина-павук: Навколо всесвіту", "Аркейн", "Вартові Галактики"],
        "poster_gradient": "linear-gradient(135deg, #190a28 0%, #9b1d42 54%, #2563eb 100%)",
        "accent_color": "#fb7185",
    },
    {
        "id": "mov-knives-out",
        "title": "Ножі наголо",
        "original_title": "Knives Out",
        "director": "Раян Джонсон",
        "year": 2019,
        "duration_min": 130,
        "rating": 8.1,
        "age_rating": "12+",
        "genres": ["Детектив", "Комедія", "Трилер"],
        "mood_tags": ["легко", "для компанії", "загадка", "затишно"],
        "format_tags": ["2D"],
        "no_spoiler_pitch": (
            "Дотепний сучасний детектив у стилі Агати Крісті з Денієлом Крейґом у ролі ексцентричного детектива. "
            "Ідеально, коли хочеться загадки, гумору та затишної осінньої атмосфери без важкої жорстокості."
        ),
        "spoiler_notes": (
            "Марта не отруїла Гарлана — флакони підмінив онук Ренсом, щоб позбавити її спадку. "
            "Письменник сам вкоротив собі віку, щоб урятувати Марту від підозри, а у фіналі Ренсома викриває детектив Бланк."
        ),
        "spoiler_keywords": ["флакони підмінив онук", "ренсом", "сам вкоротив собі віку"],
        "similar_titles": ["Готель «Ґранд Будапешт»", "Убивство у Східному експресі", "Паразити"],
        "poster_gradient": "linear-gradient(135deg, #2c1608 0%, #6b3410 55%, #d99b52 100%)",
        "accent_color": "#eab308",
    },
    {
        "id": "mov-dovbush",
        "title": "Довбуш",
        "original_title": "Dovbush",
        "director": "Олесь Санін",
        "year": 2023,
        "duration_min": 120,
        "rating": 8.0,
        "age_rating": "16+",
        "genres": ["Екшн", "Пригоди", "Історичний"],
        "mood_tags": ["масштабно", "драйв", "атмосферно", "українське кіно"],
        "format_tags": ["2D"],
        "no_spoiler_pitch": (
            "Масштабна українська пригодницька драма про легендарного карпатського опришка. "
            "Неймовірні краєвиди Карпат, сильний акторський склад і видовищні батальні сцени."
        ),
        "spoiler_notes": (
            "Конфлікт між братами Олексою та Іваном доходить до трагічної кульмінації, а Марічку використовують як приманку. "
            "У фіналі Олекса жертвує собою заради порятунку громади, але легенда про нього продовжує надихати людей на опір."
        ),
        "spoiler_keywords": ["олекса жертвує собою", "марічку використовують як приманку"],
        "similar_titles": ["Захар Беркут", "Хоробре серце", "Північанин"],
        "poster_gradient": "linear-gradient(135deg, #0d1b1e 0%, #274c43 56%, #b89b5e 100%)",
        "accent_color": "#10b981",
    },
    {
        "id": "mov-spirited-away",
        "title": "Віднесені привидами",
        "original_title": "Spirited Away",
        "director": "Хаяо Міядзакі",
        "year": 2001,
        "duration_min": 125,
        "rating": 8.8,
        "age_rating": "6+",
        "genres": ["Анімація", "Пригоди", "Фентезі"],
        "mood_tags": ["затишно", "магія", "ностальгія", "спокійно"],
        "format_tags": ["2D"],
        "no_spoiler_pitch": (
            "Магічна подорож дівчинки Тіхіро до світу духів від студії Ghibli. "
            "Теплий, казковий шедевр, який дарує відчуття дива незалежно від віку."
        ),
        "spoiler_notes": (
            "Справжнє ім'я дракона Хаку — дух річки Кохакугава, у якій Тіхіро колись мало не втонула в дитинстві. "
            "Останнє випробування Юбаби — упізнати, що серед свиней немає її батьків, після чого вона повертається у реальний світ."
        ),
        "spoiler_keywords": ["річки кохакугава", "серед свиней немає її батьків"],
        "similar_titles": ["Мандрівний замок Хаула", "Мій сусід Тоторо", "Твоє ім'я"],
        "poster_gradient": "linear-gradient(135deg, #1b2845 0%, #58355e 52%, #e07a5f 100%)",
        "accent_color": "#fb923c",
    },
]

def _build_screenings() -> list[tuple]:
    today = datetime.now().date()
    d0 = today.isoformat()
    d1 = (today + timedelta(days=1)).isoformat()
    d2 = (today + timedelta(days=2)).isoformat()

    schedule = [
        ("scr-101", "mov-interstellar", "hall-imax", d0, "18:30", "IMAX", "UKR/EN", 260),
        ("scr-102", "mov-interstellar", "hall-club", d1, "20:00", "2D", "UKR", 190),
        ("scr-103", "mov-dune-2", "hall-imax", d0, "21:15", "IMAX", "UKR/EN", 270),
        ("scr-104", "mov-dune-2", "hall-imax", d1, "19:00", "IMAX", "UKR", 260),
        ("scr-105", "mov-dune-2", "hall-club", d2, "17:30", "2D", "UKR", 180),
        ("scr-106", "mov-arrival", "hall-club", d0, "19:15", "2D", "UKR/EN", 170),
        ("scr-107", "mov-arrival", "hall-private", d1, "18:00", "2D", "UKR/EN", 220),
        ("scr-108", "mov-parasite", "hall-club", d0, "21:30", "2D", "UKR субт.", 175),
        ("scr-109", "mov-parasite", "hall-private", d2, "20:15", "2D", "UKR/KO", 210),
        ("scr-110", "mov-grand-budapest", "hall-club", d0, "17:00", "2D", "UKR", 160),
        ("scr-111", "mov-grand-budapest", "hall-club", d1, "16:30", "2D", "UKR", 150),
        ("scr-112", "mov-grand-budapest", "hall-private", d2, "18:30", "2D", "UKR", 200),
        ("scr-113", "mov-la-la-land", "hall-club", d0, "19:45", "2D", "UKR/EN", 180),
        ("scr-114", "mov-la-la-land", "hall-private", d1, "20:30", "2D", "UKR/EN", 230),
        ("scr-115", "mov-spider-verse", "hall-imax", d0, "15:45", "3D", "UKR", 230),
        ("scr-116", "mov-spider-verse", "hall-imax", d1, "16:15", "IMAX", "UKR", 240),
        ("scr-117", "mov-spider-verse", "hall-club", d2, "15:00", "2D", "UKR", 165),
        ("scr-118", "mov-knives-out", "hall-club", d1, "18:15", "2D", "UKR", 170),
        ("scr-119", "mov-knives-out", "hall-club", d2, "19:30", "2D", "UKR", 175),
        ("scr-120", "mov-dovbush", "hall-imax", d2, "19:00", "2D", "UKR", 210),
        ("scr-121", "mov-dovbush", "hall-club", d0, "16:15", "2D", "UKR", 160),
        ("scr-122", "mov-spirited-away", "hall-club", d1, "14:00", "2D", "UKR", 145),
        ("scr-123", "mov-spirited-away", "hall-private", d2, "16:00", "2D", "UKR", 180),
        ("scr-124", "mov-interstellar", "hall-private", d2, "20:45", "2D", "UKR/EN", 240),
    ]
    return [(s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7], "scheduled", NOW_ISO) for s in schedule]

SEED_BOOKINGS = [
    ("bk_seed_1", "act_seed_1", "scr-101", "seed-user-1", "viewer", ["D5", "D6"], 520),
    ("bk_seed_2", "act_seed_2", "scr-101", "seed-user-2", "viewer", ["C4", "C5", "C6"], 780),
    ("bk_seed_3", "act_seed_3", "scr-103", "seed-user-3", "viewer", ["D3", "D4"], 540),
    ("bk_seed_4", "act_seed_4", "scr-106", "seed-user-4", "viewer", ["C4", "C5"], 340),
    ("bk_seed_5", "act_seed_5", "scr-113", "seed-user-5", "viewer", ["C3", "C4"], 360),
]

def seed_database(db_path: Path | None = None) -> None:
    init_schema(db_path)
    with connect(db_path) as conn:
        for hall in HALLS:
            conn.execute(
                """
                INSERT OR REPLACE INTO halls (id, name, hall_type, rows_count, seats_per_row, description)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                hall,
            )

        for m in MOVIES:
            conn.execute(
                """
                INSERT OR REPLACE INTO movies (
                    id, title, original_title, director, year, duration_min, rating, age_rating,
                    genres_json, mood_tags_json, format_tags_json,
                    no_spoiler_pitch, spoiler_notes, spoiler_keywords_json, similar_titles_json,
                    poster_gradient, accent_color, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    m["id"],
                    m["title"],
                    m["original_title"],
                    m["director"],
                    m["year"],
                    m["duration_min"],
                    m["rating"],
                    m["age_rating"],
                    json.dumps(m["genres"], ensure_ascii=False),
                    json.dumps(m["mood_tags"], ensure_ascii=False),
                    json.dumps(m["format_tags"], ensure_ascii=False),
                    m["no_spoiler_pitch"],
                    m["spoiler_notes"],
                    json.dumps(m["spoiler_keywords"], ensure_ascii=False),
                    json.dumps(m["similar_titles"], ensure_ascii=False),
                    m["poster_gradient"],
                    m["accent_color"],
                    NOW_ISO,
                ),
            )

        for scr in _build_screenings():
            conn.execute(
                """
                INSERT OR IGNORE INTO screenings (
                    id, movie_id, hall_id, show_date, show_time, format, language, price_uah, status, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                scr,
            )

        for bk_id, act_id, scr_id, user_id, role, seats, total in SEED_BOOKINGS:
            conn.execute(
                """
                INSERT OR IGNORE INTO bookings (
                    id, action_id, screening_id, user_id, role, seats_json, total_price_uah, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'confirmed', ?)
                """,
                (bk_id, act_id, scr_id, user_id, role, json.dumps(seats), total, NOW_ISO),
            )
            for seat in seats:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO booked_seats (screening_id, seat_code, booking_id)
                    VALUES (?, ?, ?)
                    """,
                    (scr_id, seat, bk_id),
                )

if __name__ == "__main__":
    seed_database()
    print("CineClub Studio database seeded successfully.")
