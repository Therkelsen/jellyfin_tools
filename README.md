# Jellyfin Tools

I created these scripts to streamline managing and updating my personal Jellyfin server. It started with safe backups and updates, and later grew to include metadata auditing, watch-history cleanup, and storage checks. I run Jellyfin as a service on Ubuntu 22.04, so keep that in mind if you use these scripts.

## Repository Structure

```text
jellyfin_tools/
├── .env                  # local config & API key (create this; gitignored)
├── .venv/                # Python virtual environment (created during setup; gitignored)
├── data/                 # generated JSON/CSV outputs (auto-created; gitignored)
├── CONTRIBUTING.md
├── LICENSE
├── README.md
├── requirements.txt
└── scripts/
    ├── backup_create.sh
    ├── backup_restore.sh
    ├── check_hardlinks.py
    ├── common.py
    ├── compare_media.py
    ├── metadata_analysis.py
    ├── metadata_fetch.py
    ├── update.sh
    ├── watchtime_analysis.py
    └── watchtime_fetch.py
```

## Setup & Configuration

1. Clone the repository and make the shell scripts executable:
   ```bash
   chmod +x scripts/*.sh
   ```
2. Set up a Python virtual environment and install dependencies (Python 3.10+):
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
   Optional shell tools: `pigz` and `pv` for faster backups with progress bars (falls back to `gzip`/`tar` if missing).
3. Create a `.env` file in the repo root (already gitignored). Exported shell variables take precedence over `.env`.

```bash
# Required for metadata_fetch.py and watchtime_fetch.py
JELLYFIN_URL="http://localhost:8096"
JELLYFIN_API_KEY="your_api_key_here"

# Optional overrides for storage scripts
TORRENTS_DIR="/mnt/storage/torrents"
MEDIA_DIR="/mnt/storage/media"
MEDIA_DIRS="/mnt/storage/media/Movies,/mnt/storage/media/Shows,/mnt/storage/media/Anime"
MEDIA_SUBDIRS="Movies,Shows,Anime"

# Optional override for backup location (default: ~/Documents)
BACKUP_DIR="$HOME/Documents"

# Optional overrides for JSON/CSV output paths
# OUTPUT_FILE="data/jellyfin_dump.json"
# INPUT_FILE="data/jellyfin_dump.json"
# OUTPUT_CSV="data/jellyfin_audit.csv"
# WATCHTIME_FILE="data/watchtime_dump.json"
```

**Where to find `JELLYFIN_API_KEY`:** Jellyfin Dashboard > **Advanced** > **API Keys** > **`+`**.

## Scripts

### 1. Backups & Updates
Scripts that help you safely backup and update your Jellyfin service. The order below reflects the recommended sequence. Ideally, you will never need to run `backup_restore.sh`.

#### **backup_create.sh**
Creates a timestamped `zstd`-compressed tarball (`jellyfin_backup_YYYYMMDD_HHMMSS.tar.zst`) containing your Jellyfin data (`/var/lib/jellyfin`) and config (`/etc/jellyfin`) directories, while excluding disposable folders (`.aspnet/DataProtection-Keys`, `temp`, `transcodes`, and `cache`). Requires `zstd` (`sudo apt install zstd`).
```bash
./scripts/backup_create.sh --dry-run   # preview what will be copied
./scripts/backup_create.sh             # create backup archive
```
Keep in mind: because metadata and images are kept, backups can take a while and produce large archives. Stopping Jellyfin before running gives the safest SQLite database backup.

#### **update.sh**
Updates Jellyfin via `apt` and optionally installs service-management aliases in `~/.bashrc` (safe to re-run; it won't add duplicates):
* `restart_jellyfin`: Restarts the Jellyfin service.
* `start_jellyfin`: Starts the Jellyfin service.
* `stop_jellyfin`: Stops the Jellyfin service.
* `status_jellyfin`: Provides the current status of the Jellyfin service.

```bash
./scripts/update.sh
```
Keep in mind: updates can occasionally break your install or plugins, so always run `backup_create.sh` first. If you install the aliases, run `source ~/.bashrc` (or open a new terminal) afterward.

#### **backup_restore.sh**
In case of emergencies, install the previous version of Jellyfin, stop the service, and restore your backup archive. Extracts the `.tar.zst` archive, restores `/var/lib/jellyfin` and `/etc/jellyfin`, and resets ownership to `jellyfin:`. Requires `zstd` (`sudo apt install zstd`).
```bash
./scripts/backup_restore.sh                         # auto-selects newest backup in BACKUP_DIR
./scripts/backup_restore.sh /path/to/backup.tar.zst # restore a specific archive
```
Keep in mind: stop Jellyfin before running (the script will prompt you to confirm).

### 2. Metadata Audit (Run in order)
Scores your Jellyfin library on metadata completeness, image and video resolution, and title cleanliness so you can spot the worst items first.

#### **metadata_fetch.py**
**`scripts/metadata_fetch.py`**: Fetches metadata and per-item image dimensions for Movies and Series into `data/jellyfin_dump.json` (usually fast).
   ```bash
   python scripts/metadata_fetch.py
   ```
#### **metadata_analysis.py**
**`scripts/metadata_analysis.py`**: Reads `data/jellyfin_dump.json`, prints the 30 lowest-scoring items in a color-coded table, and exports the full audit to `data/jellyfin_audit.csv` (instant; no API calls).
   ```bash
   python scripts/metadata_analysis.py
   ```

### 3. Watch History & Cleanup Report (Run in order)
#### **watchtime_fetch.py**
Loops through every Jellyfin user to aggregate play counts, last-played dates, and file sizes (uses the first admin user for sizes to avoid restricted-library gaps), saving to `data/watchtime_dump.json`.
   ```bash
   python scripts/watchtime_fetch.py
   ```
   Keep in mind: this can take a long time on large libraries with many users because it fetches Movies, Series, and Episodes per user.

#### **watchtime_analysis.py**
Reads `data/watchtime_dump.json` and prints three tables: Never Watched (by size), Last Watched Furthest Ago, and Cleanup Candidates (combined score). Instant; adjust `TOP_X` at the top of the file to change row counts.
   ```bash
   python scripts/watchtime_analysis.py
   ```

### 4. Storage Checks (Standalone)
#### **scripts/check_hardlinks.py**
Compares `TORRENTS_DIR` and `MEDIA_DIRS` by inode to find copied (un-hardlinked) files wasting disk space, orphaned media files, and unimported torrents.
  ```bash
  python scripts/check_hardlinks.py
  ```
#### **scripts/compare_media.py**
Compares folder names between `TORRENTS_DIR` and `MEDIA_DIR` (using fuzzy matching to ignore release tags and formatting differences) to spot downloads you forgot to import into Jellyfin or media folders whose source torrent is gone.
  ```bash
  python scripts/compare_media.py
  ```

### Shared Helper
#### **`scripts/common.py`**: Shared `load_dotenv()`, `DATA_DIR` setup, `get_jellyfin_config()`, and `fmt_size()` utilities imported by the Python scripts. Not meant to be run directly.
