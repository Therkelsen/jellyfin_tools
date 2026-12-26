#!/bin/bash
set -euo pipefail

if ! command -v zstd >/dev/null 2>&1; then
    echo "Error: zstd is not installed. Run: sudo apt install zstd" >&2
    exit 1
fi

# Define variables
backup_root="${BACKUP_DIR:-$HOME/Documents}"
data_dir="/var/lib/jellyfin"
config_dir="/etc/jellyfin"
timestamp=$(date +"%Y%m%d_%H%M%S")
archive_name="jellyfin_backup_${timestamp}.tar.zst"

# Check for dry-run flag
dry_run=false
if [[ "${1:-}" == "--dry-run" ]]; then
    dry_run=true
    echo "Running in dry-run mode. Listing files that would be archived."
fi

mkdir -p "$backup_root"

# Define excluded directories
exclude_list=(
    ".aspnet/DataProtection-Keys"
    "temp"
    "transcodes"
    "cache"
)

exclude_args=()
for dir in "${exclude_list[@]}"; do
    exclude_args+=(--exclude="$dir")
done

if $dry_run; then
    tar -cf /dev/null --verbose --warning=no-file-changed "${exclude_args[@]}" "$data_dir" "$config_dir"
    echo "Dry-run complete. No archive was created."
    exit 0
fi

echo "Creating compressed archive directly from live directories..."
cd "$backup_root"

# Estimate size for pv progress bar (ignoring excluded dirs)
if command -v pv >/dev/null 2>&1; then
    backup_size=$(du -sb "${exclude_args[@]}" "$data_dir" "$config_dir" | awk '{s+=$1} END {print s}')
    tar cf - --warning=no-file-changed -C / --transform='s|^|jellyfin_backup/|' "${exclude_args[@]}" "$data_dir" "$config_dir" \
        | pv -s "$backup_size" \
        | zstd -T0 -3 -q > "$archive_name"
else
    tar cf - --warning=no-file-changed -C / --transform='s|^|jellyfin_backup/|' "${exclude_args[@]}" "$data_dir" "$config_dir" \
        | zstd -T0 -3 -q > "$archive_name"
fi

echo "Backup complete: $backup_root/$archive_name"
