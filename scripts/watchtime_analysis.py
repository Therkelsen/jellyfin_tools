#!/usr/bin/env python3

import json
import os
import sys

from datetime import datetime, timezone
from common import DATA_DIR, fmt_size
from pathlib import Path

INPUT_FILE = Path(os.environ.get("WATCHTIME_FILE", DATA_DIR / "watchtime_dump.json"))

TOP_X = 25  # Number of rows to display per table

# ANSI Color codes
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
CYAN = "\033[36m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"
MAGENTA = "\033[35m"
WHITE = "\033[37m"


def parse_iso(date_str: str) -> datetime:
    # Jellyfin returns ISO timestamps with trailing Z and sometimes >6 fractional digits
    cleaned = date_str.rstrip("Z")
    if "." in cleaned:
        main, frac = cleaned.split(".", 1)
        cleaned = f"{main}.{frac[:6].ljust(6, '0')}"
    return datetime.fromisoformat(cleaned).replace(tzinfo=timezone.utc)


def truncate(text: str, max_len: int) -> str:
    return text if len(text) <= max_len else text[: max_len - 3] + "..."


def color_for_size(gb: float) -> str:
    if gb >= 30:
        return RED
    if gb >= 10:
        return YELLOW
    return WHITE


def color_for_age(days: int | None) -> str:
    if days is None:
        return RED
    if days >= 365:
        return RED
    if days >= 180:
        return YELLOW
    return GREEN


def print_header(title: str, subtitle: str):
    line = "=" * 96
    print(f"\n{BOLD}{CYAN}{line}{RESET}")
    print(f"{BOLD}{WHITE}{title}{RESET}  {DIM}{subtitle}{RESET}")
    print(f"{BOLD}{CYAN}{line}{RESET}")


def print_table(rows: list[tuple], headers: list[tuple[str, int, str]]):
    # headers: list of (label, width, align '<' or '>')
    header_line = "  ".join(
        f"{label:{align}{width}}" for label, width, align in headers
    )
    print(f"{BOLD}{WHITE}{header_line}{RESET}")
    print(f"{DIM}{'-' * len(header_line)}{RESET}")
    for row in rows:
        print("  ".join(row))


def main():
    if not INPUT_FILE.is_file():
        print(
            f"Error: {INPUT_FILE} not found.\n"
            "Run watchtime_fetch.py first to generate it.",
            file=sys.stderr,
        )
        sys.exit(1)

    payload = json.loads(INPUT_FILE.read_text(encoding="utf-8"))
    media = payload.get("watch_stats", {})
    if not media:
        print(f"Error: No 'watch_stats' found in {INPUT_FILE}.", file=sys.stderr)
        sys.exit(1)

    now = datetime.now(timezone.utc)
    fetched_at = payload.get("fetched_at", "unknown")
    total_users = payload.get("total_users", "?")
    print(f"{DIM}Loaded {len(media)} items ({total_users} users) from {INPUT_FILE} (fetched {fetched_at}){RESET}")

    # Enrich with days_ago and cleanup_score
    for m in media.values():
        m["size_gb"] = m["size_bytes"] / (1024 ** 3)
        if m["last_played"]:
            dt = parse_iso(m["last_played"])
            m["days_ago"] = (now - dt).days
            m["last_played_str"] = m["last_played"][:10]
            # Weight from 0.3 (watched today) up to 1.5 (watched 2+ years ago)
            if m["days_ago"] < 90:
                age_weight = 0.05  # Effectively bury actively watched shows
            else:
                age_weight = 0.3 + min(m["days_ago"] / 730.0, 1.0) * 1.2
        else:
            m["days_ago"] = None
            m["last_played_str"] = "Never"
            # Never watched weighs significantly more than even very old watches
            age_weight = 2.0

        m["score"] = m["size_gb"] * age_weight

    never_watched = sorted(
        [m for m in media.values() if m["total_plays"] == 0 and m["last_played"] is None],
        key=lambda x: x["size_bytes"],
        reverse=True,
    )

    previously_watched = sorted(
        [m for m in media.values() if m["last_played"] is not None],
        key=lambda x: x["last_played"],
    )

    ranked_mixed = sorted(
        media.values(),
        key=lambda x: x["score"],
        reverse=True,
    )

    total_unwatched_bytes = sum(m["size_bytes"] for m in never_watched)

    # 1. Never watched, sorted by filesize
    print_header(
        f"1. NEVER WATCHED BY ANYONE (Top {TOP_X} of {len(never_watched)})",
        f"Sorted by size  |  Total unwatched: {fmt_size(total_unwatched_bytes)}",
    )
    rows_1 = []
    for i, m in enumerate(never_watched[:TOP_X], 1):
        t_col = MAGENTA if m["type"] == "Series" else CYAN
        s_col = color_for_size(m["size_gb"])
        rows_1.append((
            f"{DIM}{i:>3}{RESET}",
            f"{t_col}{m['type']:<6}{RESET}",
            f"{s_col}{fmt_size(m['size_bytes']):>10}{RESET}",
            f"{WHITE}{truncate(m['name'], 68):<68}{RESET}",
        ))
    print_table(rows_1, [("#", 3, ">"), ("TYPE", 6, "<"), ("SIZE", 10, ">"), ("TITLE", 68, "<")])

    # 2. Last watched furthest ago
    print_header(
        f"2. LAST WATCHED FURTHEST AGO (Top {TOP_X} of {len(previously_watched)})",
        "Sorted oldest first across all users",
    )
    rows_2 = []
    for i, m in enumerate(previously_watched[:TOP_X], 1):
        t_col = MAGENTA if m["type"] == "Series" else CYAN
        a_col = color_for_age(m["days_ago"])
        s_col = color_for_size(m["size_gb"])
        rows_2.append((
            f"{DIM}{i:>3}{RESET}",
            f"{t_col}{m['type']:<6}{RESET}",
            f"{a_col}{m['last_played_str']:<10}{RESET}",
            f"{a_col}{m['days_ago']:>4}d{RESET}",
            f"{DIM}{m['total_plays']:>5}{RESET}",
            f"{s_col}{fmt_size(m['size_bytes']):>10}{RESET}",
            f"{WHITE}{truncate(m['name'], 46):<46}{RESET}",
        ))
    print_table(
        rows_2,
        [
            ("#", 3, ">"),
            ("TYPE", 6, "<"),
            ("LAST PLAY", 10, "<"),
            ("AGE", 5, ">"),
            ("PLAYS", 5, ">"),
            ("SIZE", 10, ">"),
            ("TITLE", 46, "<"),
        ],
    )

    # 3. Mixed cleanup ranking
    print_header(
        f"3. CLEANUP CANDIDATES (Top {TOP_X} Combined Score)",
        "Score = Size (GB) x Weight (Never=2.0 | Oldest=up to 1.5 | Recent=0.05)",
    )
    rows_3 = []
    for i, m in enumerate(ranked_mixed[:TOP_X], 1):
        t_col = MAGENTA if m["type"] == "Series" else CYAN
        a_col = color_for_age(m["days_ago"])
        s_col = color_for_size(m["size_gb"])
        age_label = "Never" if m["days_ago"] is None else f"{m['days_ago']}d"
        rows_3.append((
            f"{DIM}{i:>3}{RESET}",
            f"{BOLD}{RED if m['score'] >= 40 else YELLOW if m['score'] >= 15 else GREEN}{m['score']:>6.1f}{RESET}",
            f"{t_col}{m['type']:<6}{RESET}",
            f"{s_col}{fmt_size(m['size_bytes']):>10}{RESET}",
            f"{a_col}{age_label:>7}{RESET}",
            f"{WHITE}{truncate(m['name'], 52):<52}{RESET}",
        ))
    print_table(
        rows_3,
        [
            ("#", 3, ">"),
            ("SCORE", 6, ">"),
            ("TYPE", 6, "<"),
            ("SIZE", 10, ">"),
            ("LAST", 7, ">"),
            ("TITLE", 52, "<"),
        ],
    )
    print()


if __name__ == "__main__":
    main()