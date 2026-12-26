#!/usr/bin/env python3

import os
import re
from common import load_dotenv
from rapidfuzz import fuzz

load_dotenv()

TORRENTS_DIR = os.environ.get("TORRENTS_DIR", "/mnt/storage/torrents")
MEDIA_DIR = os.environ.get("MEDIA_DIR", "/mnt/storage/media")
MEDIA_SUBDIRS = [
    s.strip()
    for s in os.environ.get("MEDIA_SUBDIRS", "Movies,Shows,Anime").split(",")
    if s.strip()
]

MATCH_THRESHOLD = 75  # adjust if needed


# --- Normalization ---

def normalize(name):
    name = name.lower()

    # Remove common release junk
    name = re.sub(
        r"\b(720p|1080p|2160p|4k|x264|x265|h264|h265|bluray|brrip|webrip|web|hdr|aac|dts|proper|repack)\b",
        "",
        name,
    )

    # Remove years
    name = re.sub(r"\b(19|20)\d{2}\b", "", name)

    # Replace separators
    name = re.sub(r"[.\-_\[\]\(\)]", " ", name)

    # Collapse spaces
    name = re.sub(r"\s+", " ", name)

    return name.strip()


# --- Folder collection ---

def get_torrent_folders():
    return {
        d: normalize(d)
        for d in os.listdir(TORRENTS_DIR)
        if os.path.isdir(os.path.join(TORRENTS_DIR, d))
    }


def get_media_folders():
    media = {}

    for sub in MEDIA_SUBDIRS:
        base = os.path.join(MEDIA_DIR, sub)
        if not os.path.exists(base):
            continue

        for d in os.listdir(base):
            full = os.path.join(base, d)
            if os.path.isdir(full):
                media[full] = normalize(d)

    return media


# --- Candidate filter ---

def is_candidate(a, b):
    words_a = set(a.split())
    words_b = set(b.split())

    return len(words_a & words_b) >= 1


# --- Matching helpers ---

def has_match(source_norm, target_map):
    for t_norm in target_map.values():
        if not is_candidate(source_norm, t_norm):
            continue

        score = fuzz.token_set_ratio(source_norm, t_norm)

        if score >= MATCH_THRESHOLD:
            return True

    return False


# --- Main ---

def main():
    print("Scanning folders...")

    torrents = get_torrent_folders()
    media = get_media_folders()

    print("Comparing...\n")

    only_torrents = []
    only_media = []

    # Torrents not in media
    for t_folder, t_norm in torrents.items():
        if not has_match(t_norm, media):
            only_torrents.append(t_folder)

    # Media not in torrents
    for m_path, m_norm in media.items():
        if not has_match(m_norm, torrents):
            only_media.append(m_path)

    # --- Output ---

    print(f"\n=== ONLY IN TORRENTS ({len(only_torrents)}) ===\n")
    for t in only_torrents[:200]:
        print(t)

    print(f"\n=== ONLY IN MEDIA ({len(only_media)}) ===\n")
    for m in only_media[:200]:
        print(m)


if __name__ == "__main__":
    main()
