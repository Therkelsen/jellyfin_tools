#!/usr/bin/env python3
"""
Investigate hardlink status between a torrents folder and one or more
media folders.

For each media file, decide whether it shares an inode with any torrent
file (= hardlinked correctly) or not. For each torrent file, decide
whether it shares an inode with any media file (= imported via hardlink).

Outputs three lists:
  1. Media files NOT hardlinked, but a matching file exists in torrents
     (i.e. it was copied instead of hardlinked - wasted disk space).
  2. Media files NOT hardlinked and NO matching torrent
     (orphan in media; original torrent was deleted, or file came in
     via copy and the source is gone).
  3. Torrent files NOT present in any media folder by inode
     (never imported, OR imported as a copy - sub-tagged accordingly).
"""

from __future__ import annotations

import os
import stat as stat_mod
import sys

from collections import defaultdict
from common import fmt_size, load_dotenv
from pathlib import Path

load_dotenv()

TORRENTS_DIR = os.environ.get("TORRENTS_DIR", "/mnt/storage/torrents")
MEDIA_DIRS = [
    d.strip()
    for d in os.environ.get(
        "MEDIA_DIRS",
        "/mnt/storage/media/Movies,/mnt/storage/media/Shows,/mnt/storage/media/Anime",
    ).split(",")
    if d.strip()
]

VIDEO_EXTS = {
    ".mkv", ".mp4", ".avi", ".m4v", ".mov", ".wmv",
    ".flv", ".ts", ".m2ts", ".webm", ".mpg", ".mpeg",
}

MIN_SIZE_BYTES = 50 * 1024 * 1024  # ignore tiny files (samples, subs, nfo)


def scan(root: str):
    """Yield (Path, os.stat_result) for regular video files under root."""
    root_p = Path(root)
    if not root_p.exists():
        print(f"WARNING: {root_p} does not exist, skipping", file=sys.stderr)
        return
    for dirpath, _dirnames, filenames in os.walk(root_p, followlinks=False):
        for name in filenames:
            if Path(name).suffix.lower() not in VIDEO_EXTS:
                continue
            p = Path(dirpath) / name
            try:
                st = p.stat()
            except OSError:
                continue
            if not stat_mod.S_ISREG(st.st_mode):
                continue
            if st.st_size < MIN_SIZE_BYTES:
                continue
            yield p, st


def main() -> None:
    print(f"Scanning torrents: {TORRENTS_DIR}", file=sys.stderr)
    torrent_files = list(scan(TORRENTS_DIR))
    print(f"  found {len(torrent_files)} video files", file=sys.stderr)

    media_files: list[tuple[Path, os.stat_result]] = []
    for d in MEDIA_DIRS:
        print(f"Scanning media:   {d}", file=sys.stderr)
        files = list(scan(d))
        print(f"  found {len(files)} video files", file=sys.stderr)
        media_files.extend(files)

    torrent_by_inode: dict[tuple[int, int], list[Path]] = defaultdict(list)
    torrent_by_size: dict[int, list[Path]] = defaultdict(list)
    torrent_by_name: dict[str, list[Path]] = defaultdict(list)
    for p, st in torrent_files:
        torrent_by_inode[(st.st_dev, st.st_ino)].append(p)
        torrent_by_size[st.st_size].append(p)
        torrent_by_name[p.name].append(p)

    media_inodes: set[tuple[int, int]] = set()
    media_by_size: dict[int, list[Path]] = defaultdict(list)
    media_by_name: dict[str, list[Path]] = defaultdict(list)
    for p, st in media_files:
        media_inodes.add((st.st_dev, st.st_ino))
        media_by_size[st.st_size].append(p)
        media_by_name[p.name].append(p)

    not_linked_with_torrent: list[tuple[Path, os.stat_result, list[Path]]] = []
    not_linked_no_torrent: list[tuple[Path, os.stat_result]] = []

    for p, st in media_files:
        if (st.st_dev, st.st_ino) in torrent_by_inode:
            continue  # truly hardlinked to a torrent file
        candidates: list[Path] = []
        for c in torrent_by_name.get(p.name, []):
            if c not in candidates:
                candidates.append(c)
        for c in torrent_by_size.get(st.st_size, []):
            if c not in candidates:
                candidates.append(c)
        if candidates:
            not_linked_with_torrent.append((p, st, candidates))
        else:
            not_linked_no_torrent.append((p, st))

    torrents_missing_from_media: list[tuple[Path, os.stat_result, list[Path]]] = []
    for p, st in torrent_files:
        if (st.st_dev, st.st_ino) in media_inodes:
            continue
        copy_candidates: list[Path] = []
        for c in media_by_name.get(p.name, []):
            if c not in copy_candidates:
                copy_candidates.append(c)
        for c in media_by_size.get(st.st_size, []):
            if c not in copy_candidates:
                copy_candidates.append(c)
        torrents_missing_from_media.append((p, st, copy_candidates))

    def header(title: str) -> None:
        bar = "=" * 78
        print()
        print(bar)
        print(title)
        print(bar)

    header("OUTPUT 1: Media files NOT hardlinked, but a matching torrent EXISTS")
    print("(strong sign these were copied instead of hardlinked)")
    if not not_linked_with_torrent:
        print("(none)")
    wasted = 0
    for p, st, candidates in sorted(not_linked_with_torrent):
        wasted += st.st_size
        print(f"\n  MEDIA   : {p}")
        print(f"            {fmt_size(st.st_size)}, nlink={st.st_nlink}")
        for c in candidates:
            try:
                cs = c.stat()
            except OSError:
                continue
            tags = []
            if c.name == p.name:
                tags.append("same-name")
            if cs.st_size == st.st_size:
                tags.append("same-size")
            print(f"  TORRENT : {c}  [{', '.join(tags) or 'candidate'}]")
    if not_linked_with_torrent:
        print(f"\n  -> Wasted disk from these copies: ~{fmt_size(wasted)}")

    header("OUTPUT 2: Media files NOT hardlinked AND no matching torrent")
    print("(orphan in media; the source torrent was likely deleted)")
    if not not_linked_no_torrent:
        print("(none)")
    for p, st in sorted(not_linked_no_torrent):
        print(f"  {p}  ({fmt_size(st.st_size)}, nlink={st.st_nlink})")

    header("OUTPUT 3: Torrent files NOT present in any media folder by inode")
    print("(NOT_IMPORTED = no name/size match in media; "
          "COPIED        = name/size match exists, so it was imported as a copy)")
    if not torrents_missing_from_media:
        print("(none)")
    for p, st, copies in sorted(torrents_missing_from_media):
        kind = "COPIED      " if copies else "NOT_IMPORTED"
        print(f"\n  [{kind}] {p}")
        print(f"               {fmt_size(st.st_size)}, nlink={st.st_nlink}")
        for c in copies:
            try:
                cs = c.stat()
            except OSError:
                continue
            tags = []
            if c.name == p.name:
                tags.append("same-name")
            if cs.st_size == st.st_size:
                tags.append("same-size")
            print(f"               -> media copy: {c}  [{', '.join(tags)}]")

    header("SUMMARY")
    print(f"  Torrent video files scanned : {len(torrent_files)}")
    print(f"  Media   video files scanned : {len(media_files)}")
    print(f"  Media files hardlinked OK   : "
          f"{len(media_files) - len(not_linked_with_torrent) - len(not_linked_no_torrent)}")
    print(f"  Media files copied (#1)     : {len(not_linked_with_torrent)}")
    print(f"  Media files orphaned (#2)   : {len(not_linked_no_torrent)}")
    print(f"  Torrents not in media (#3)  : {len(torrents_missing_from_media)}")


if __name__ == "__main__":
    main()
