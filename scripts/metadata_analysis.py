#!/usr/bin/env python3

import csv
import json
import os
import re
import sys

from common import DATA_DIR
from pathlib import Path

INPUT_FILE = Path(os.environ.get("INPUT_FILE", DATA_DIR / "jellyfin_dump.json"))
OUTPUT_CSV = Path(os.environ.get("OUTPUT_CSV", DATA_DIR / "jellyfin_audit.csv"))

# Image types Jellyfin supports
MOVIE_IMG_TYPES = ["Primary", "Backdrop", "Logo", "Banner", "Thumb", "Art", "Disc"]
SERIES_IMG_TYPES = ["Primary", "Backdrop", "Logo", "Banner", "Thumb", "Art"]

# Minimum target dimensions (width, height) for a 100% image resolution score
IMG_TARGETS = {
    "Primary": (667, 1000),
    "Backdrop": (1920, 1080),
    "Logo": (800, 0),
    "Thumb": (1000, 562),
    "Banner": (1000, 185),
    "Art": (1000, 562),
    "Disc": (1000, 1000),
}

RELEASE_JUNK_RE = re.compile(
    r"(?:1080p|720p|2160p|4k|uhd|bluray|blu-ray|web-dl|webdl|webrip|hdrip|remux|"
    r"x264|x265|h\.?264|h\.?265|hevc|avc|10bit|ddp?5\.?1|dts|aac|nordic|rarbg|"
    r"yts|viet|hone|gopisahi|nikt0|d3g|rtbytes)",
    re.IGNORECASE,
)


def score_title(name: str) -> tuple[float, list[str]]:
    if not name or not name.strip():
        return 0.0, ["empty title"]
    score = 100.0
    issues = []
    if RELEASE_JUNK_RE.search(name):
        score -= 60
        issues.append("release tags in title")
    # Multiple dots between words like A.Million.Ways.to.Die
    if len(re.findall(r"[A-Za-z0-9]\.[A-Za-z0-9]", name)) >= 2:
        score -= 30
        issues.append("dot-separated words")
    if "_" in name:
        score -= 15
        issues.append("underscores")
    if re.search(r"\b(19|20)\d{2}\b", name) and "(" not in name:
        score -= 10
        issues.append("bare year in title")
    return max(0.0, score), issues


def score_metadata(item: dict) -> tuple[float, list[str]]:
    checks = {
        "Overview": bool(item.get("Overview", "").strip()),
        "Genres": bool(item.get("Genres")),
        "People": bool(item.get("People")),
        "ProviderIds": bool(item.get("ProviderIds")),
        "OfficialRating": bool(item.get("OfficialRating")),
        "CommunityRating": item.get("CommunityRating") is not None,
        "PremiereDate": bool(item.get("PremiereDate")),
        "ProductionYear": item.get("ProductionYear") is not None,
        "Studios": bool(item.get("Studios")),
    }
    missing = [k for k, ok in checks.items() if not ok]
    return (sum(checks.values()) / len(checks)) * 100.0, missing


def score_images_present(item: dict) -> tuple[float, list[str]]:
    expected = MOVIE_IMG_TYPES if item.get("Type") == "Movie" else SERIES_IMG_TYPES
    present = set((item.get("ImageTags") or {}).keys())
    if item.get("BackdropImageTags"):
        present.add("Backdrop")
    missing = [t for t in expected if t not in present]
    return ((len(expected) - len(missing)) / len(expected)) * 100.0, missing


def score_image_resolution(item: dict) -> tuple[float | None, list[str]]:
    images = item.get("ImageInfo") or []
    if not images:
        return None, ["no ImageInfo"]
    scores = []
    issues = []
    for img in images:
        itype = img.get("ImageType")
        if itype not in IMG_TARGETS:
            continue
        w = img.get("Width") or 0
        h = img.get("Height") or 0
        if not w and not h:
            continue
        tw, th = IMG_TARGETS[itype]
        w_ratio = min(1.0, w / tw) if tw else 1.0
        h_ratio = min(1.0, h / th) if th else 1.0
        s = min(w_ratio, h_ratio) * 100.0
        scores.append(s)
        if s < 90:
            issues.append(f"{itype}:{w}x{h}")
    if not scores:
        return None, []
    return sum(scores) / len(scores), issues


def score_video_resolution(item: dict) -> tuple[float | None, str]:
    if item.get("Type") != "Movie":
        return None, "N/A"
    ms = item.get("MediaSources") or []
    if not ms:
        return 0.0, "no MediaSource"
    vstreams = [s for s in ms[0].get("MediaStreams", []) if s.get("Type") == "Video"]
    if not vstreams:
        return 0.0, "no VideoStream"
    w = vstreams[0].get("Width") or 0
    h = vstreams[0].get("Height") or 0
    label = f"{w}x{h}"
    if w >= 3800 or h >= 2100:
        return 100.0, label
    if w >= 1900 or h >= 1000 or (w >= 1900 and h >= 720):
        return 90.0, label
    if w >= 1200 or h >= 700:
        return 65.0, label
    return 35.0, label


def main():
    if not INPUT_FILE.is_file():
        print(
            f"Error: {INPUT_FILE} not found.\n"
            "Run metadata_fetch.py first to generate it.",
            file=sys.stderr,
        )
        sys.exit(1)
    
    data = json.loads(INPUT_FILE.read_text(encoding="utf-8"))
    rows = []

    for item in data["items"]:
        if item.get("Type") == "BoxSet":
            continue
        t_score, t_issues = score_title(item.get("Name", ""))
        m_score, m_missing = score_metadata(item)
        i_score, i_missing = score_images_present(item)
        ir_score, ir_issues = score_image_resolution(item)
        vr_score, vr_label = score_video_resolution(item)

        parts = [t_score, m_score, i_score]
        if ir_score is not None:
            parts.append(ir_score)
        if vr_score is not None:
            parts.append(vr_score)
        total = sum(parts) / len(parts)

        rows.append({
            "Type": item.get("Type", ""),
            "Name": item.get("Name", ""),
            "Total": round(total, 1),
            "Title": round(t_score, 1),
            "Meta": round(m_score, 1),
            "Imgs": round(i_score, 1),
            "ImgRes": round(ir_score, 1) if ir_score is not None else "",
            "VidRes": round(vr_score, 1) if vr_score is not None else "",
            "VideoInfo": vr_label,
            "TitleIssues": "; ".join(t_issues),
            "MissingMeta": "; ".join(m_missing),
            "MissingImgs": "; ".join(i_missing),
            "LowResImgs": "; ".join(ir_issues),
        })

    rows.sort(key=lambda r: r["Total"])

    if not rows:
        print("No Movie or Series items found to analyze.")
        return

    with OUTPUT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    CYAN = "\033[36m"

    def color_pct(val, width: int = 6) -> str:
        if val == "" or val is None:
            return f"{DIM}{'N/A':>{width}}{RESET}"
        text = f"{val:>{width - 1}.1f}%"
        if val >= 90:
            code = "\033[92m"        # bright green
        elif val >= 70:
            code = "\033[93m"        # bright yellow
        elif val >= 50:
            code = "\033[38;5;208m"  # orange
        else:
            code = "\033[1;91m"      # bold bright red
        return f"{code}{text}{RESET}"

    display_rows = rows[:30]
    name_w = max(len("Name"), *(len(r["Name"]) for r in display_rows))

    sep = (
        f"├{'─'*8}┼{'─'*8}┼{'─'*8}┼{'─'*8}┼{'─'*8}┼{'─'*8}┼{'─'*8}┼{'─'*(name_w + 2)}┤"
    )
    top = (
        f"┌{'─'*8}┬{'─'*8}┬{'─'*8}┬{'─'*8}┬{'─'*8}┬{'─'*8}┬{'─'*8}┬{'─'*(name_w + 2)}┐"
    )
    bot = (
        f"└{'─'*8}┴{'─'*8}┴{'─'*8}┴{'─'*8}┴{'─'*8}┴{'─'*8}┴{'─'*8}┴{'─'*(name_w + 2)}┘"
    )

    print(f"{BOLD}Analyzed {len(rows)} items{RESET} -> saved {CYAN}{OUTPUT_CSV.resolve()}{RESET}\n")
    print(top)
    print(
        f"│ {BOLD}{'Total':>6}{RESET} │ {BOLD}{'Title':>6}{RESET} │ {BOLD}{'Meta':>6}{RESET} │ "
        f"{BOLD}{'Imgs':>6}{RESET} │ {BOLD}{'ImgRes':>6}{RESET} │ {BOLD}{'VidRes':>6}{RESET} │ "
        f"{BOLD}{'Type':<6}{RESET} │ {BOLD}{'Name':<{name_w}}{RESET} │"
    )
    print(sep)
    for r in display_rows:
        type_color = "\033[94m" if r["Type"] == "Movie" else "\033[95m"
        print(
            f"│ {color_pct(r['Total'])} │ {color_pct(r['Title'])} │ {color_pct(r['Meta'])} │ "
            f"{color_pct(r['Imgs'])} │ {color_pct(r['ImgRes'])} │ {color_pct(r['VidRes'])} │ "
            f"{type_color}{r['Type']:<6}{RESET} │ {r['Name']:<{name_w}} │"
        )
    print(bot)



if __name__ == "__main__":
    main()
