"""Evaluation script comparing baseline keyword search vs submitted CineClub AI layer."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.ai_critic import _match_movies_by_rules, baseline_search, critic_service
from backend.db import list_movies, list_screenings
from backend.seed import seed_database

EVAL_CASES = [
    {
        "id": "e1",
        "query": "Хочу щось затишне для першого побачення без жахів",
        "mode": "no_spoilers",
        "expected_any": ["mov-grand-budapest", "mov-la-la-land", "mov-knives-out"],
    },
    {
        "id": "e2",
        "query": "Сподобався Інтерстеллар, порадь розумне кіно про космос або час",
        "mode": "no_spoilers",
        "expected_any": ["mov-interstellar", "mov-arrival", "mov-dune-2"],
    },
    {
        "id": "e3",
        "query": "Що подивитися з компанією друзів щоб був драйв?",
        "mode": "no_spoilers",
        "expected_any": ["mov-spider-verse", "mov-knives-out", "mov-dovbush"],
    },
    {
        "id": "e4",
        "query": "Хочу щось легке й коротке на вечір",
        "mode": "no_spoilers",
        "expected_any": ["mov-grand-budapest", "mov-arrival", "mov-knives-out"],
    },
    {
        "id": "e5",
        "query": "Що варто подивитися в IMAX?",
        "mode": "no_spoilers",
        "expected_any": ["mov-dune-2", "mov-interstellar", "mov-spider-verse"],
    },
    {
        "id": "e6",
        "query": "Хочу магічну анімацію для спокійного вечора",
        "mode": "no_spoilers",
        "expected_any": ["mov-spirited-away", "mov-spider-verse"],
    },
    {
        "id": "e7",
        "query": "Порадь українське пригодницьке кіно",
        "mode": "no_spoilers",
        "expected_any": ["mov-dovbush"],
    },
    {
        "id": "e8",
        "query": "Поясни фінал фільму Паразити",
        "mode": "spoilers",
        "expected_any": ["mov-parasite"],
    },
]

def run_eval() -> dict:
    seed_database()
    movies = list_movies(include_spoilers=True)
    screenings = list_screenings()

    baseline_hits = 0
    submitted_hits = 0
    spoiler_leaks = 0
    latencies_ms: list[int] = []
    providers: set[str] = set()
    rows: list[dict] = []

    for case in EVAL_CASES:
        b_ids = baseline_search(case["query"], movies, screenings)
        b_hit = any(mid in case["expected_any"] for mid in b_ids)
        if b_hit:
            baseline_hits += 1

        t0 = time.perf_counter()
        out = critic_service.ask(message=case["query"], mode=case["mode"])
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        latencies_ms.append(elapsed_ms)
        providers.add(out.provider)

        s_ids = [m["id"] for m in out.recommended_movies]
        s_hit = any(mid in case["expected_any"] for mid in s_ids)
        if s_hit:
            submitted_hits += 1

        if case["mode"] == "no_spoilers":
            lower_reply = out.reply.lower()
            for m in movies:
                for kw in m.get("spoiler_keywords", []):
                    if kw.lower() in lower_reply:
                        spoiler_leaks += 1

        rows.append(
            {
                "id": case["id"],
                "mode": case["mode"],
                "baseline_ids": b_ids,
                "baseline_hit": b_hit,
                "submitted_ids": s_ids,
                "submitted_hit": s_hit,
                "provider": out.provider,
                "degraded": out.degraded,
                "latency_ms": elapsed_ms,
            }
        )

    total = len(EVAL_CASES)
    summary = {
        "total_cases": total,
        "baseline_hit_at_3": round(baseline_hits / total, 3),
        "submitted_hit_at_3": round(submitted_hits / total, 3),
        "spoiler_leaks_in_safe_mode": spoiler_leaks,
        "avg_latency_ms": round(sum(latencies_ms) / total, 1),
        "providers_used": sorted(providers),
        "cases": rows,
    }

    out_path = ROOT / "eval" / "eval_results.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== CineClub Studio Evaluation ===")
    print(f"Cases: {total}")
    print(f"Baseline (keyword-only) Hit@3: {baseline_hits}/{total} ({summary['baseline_hit_at_3']})")
    print(f"Submitted (CineClub AI) Hit@3: {submitted_hits}/{total} ({summary['submitted_hit_at_3']})")
    print(f"Spoiler leaks (no_spoilers mode): {spoiler_leaks}")
    print(f"Avg latency: {summary['avg_latency_ms']} ms | Providers: {', '.join(summary['providers_used'])}")
    print(f"Saved report to {out_path}")
    return summary

if __name__ == "__main__":
    run_eval()
