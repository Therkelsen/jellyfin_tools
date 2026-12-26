#!/bin/bash
set -euo pipefail

# Update Jellyfin
echo "Updating Jellyfin through repository using apt."
sudo apt update && sudo apt install --only-upgrade jellyfin jellyfin-server jellyfin-web

# Prompt user to install aliases
read -rp "Do you want to install aliases to manage the Jellyfin service? (y/n): " install_aliases
if [[ "$install_aliases" == [Yy] ]]; then
    marker="# >>> jellyfin_tools aliases >>>"

    if grep -qF "$marker" "$HOME/.bashrc" 2>/dev/null; then
        echo "Jellyfin aliases are already installed in ~/.bashrc — skipping."
    else
        cat <<'EOF' >> "$HOME/.bashrc"

# >>> jellyfin_tools aliases >>>
alias restart_jellyfin="echo \"Restarting Jellyfin service\" && sudo systemctl restart jellyfin"
alias start_jellyfin="echo \"Starting Jellyfin service\" && sudo systemctl start jellyfin"
alias stop_jellyfin="echo \"Stopping Jellyfin service\" && sudo systemctl stop jellyfin"
alias status_jellyfin="echo \"Jellyfin service status\" && sudo systemctl status jellyfin"
# <<< jellyfin_tools aliases <<<
EOF
        echo "Aliases installed in ~/.bashrc:"
        echo "  restart_jellyfin, start_jellyfin, stop_jellyfin, status_jellyfin"
        echo "Run 'source ~/.bashrc' or open a new terminal to use them."
    fi
fi
