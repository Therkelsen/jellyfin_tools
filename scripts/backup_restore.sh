#!/bin/bash
set -euo pipefail

backup_dir="${BACKUP_DIR:-$HOME/Documents}"
archive="${1:-}"

if [[ -z "$archive" ]]; then
    # Pick the newest timestamped backup in ~/Documents
    archive=$(ls -1t "$backup_dir"/jellyfin_backup_*.tar.zst 2>/dev/null | head -n 1 || true)
fi

if [[ -z "$archive" || ! -f "$archive" ]]; then
    echo "Error: No backup archive found." >&2
    echo "Usage: $0 [path/to/jellyfin_backup_YYYYMMDD_HHMMSS.tar.zst]" >&2
    exit 1
fi

echo "Selected backup: $archive"
read -rp "Please confirm that Jellyfin has been stopped to continue. (y/n): " confirm
if [[ "$confirm" != [Yy] ]]; then
    echo "Aborted."
    exit 0
fi

extract_root="$backup_dir/jellyfin_backup"
data_backup="$extract_root/var/lib/jellyfin"
config_backup="$extract_root/etc/jellyfin"
data_dir="/var/lib/jellyfin"
config_dir="/etc/jellyfin"

# Extract backup
echo "Extracting backup tarball..."
cd "$backup_dir"
if command -v pv >/dev/null 2>&1; then
    pv "$archive" | zstd -dc | tar -x
else
    zstd -dc "$archive" | tar -x
fi

# Restore data directory
echo -e "\nRestoring data directory to $data_dir..."
du -h -d 0 "$data_backup"
sudo rsync -a --info=progress2 "$data_backup/" "$data_dir/"

# Restore config directory
echo -e "\nRestoring config directory to $config_dir..."
du -h -d 0 "$config_backup"
sudo rsync -a --info=progress2 "$config_backup/" "$config_dir/"

# Fix ownership
echo -e "\nChanging ownership of Jellyfin files..."
sudo chown -R jellyfin: "$config_dir" "$data_dir"

rm -rf "$extract_root"
echo -e "\nBackup restoration complete. You can safely start Jellyfin."
