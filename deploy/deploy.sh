#!/usr/bin/env bash
# Update the bot to the latest main and restart it. Runs ON THE SERVER as botuser.
#
# Called by GitHub Actions over SSH (see .github/workflows/ci.yml): the CI key
# in ~botuser/.ssh/authorized_keys is pinned to this script with a forced
# command, so that key can only ever trigger a deploy. You can also run it by
# hand:  sudo -iu botuser ~/Discord-Financial-News-Bot/deploy/deploy.sh
#
# Needs a sudoers rule letting botuser restart the service (README → CI/CD).
# .env and bot.db are gitignored, so updates never touch them.
#
# Everything runs inside main(), which bash parses in full before running.
# This matters because `git merge` below rewrites this very file mid-run.
set -euo pipefail

SERVICE=discordbot

main() {
    local repo_dir old_rev new_rev restarts_before restarts_after
    repo_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
    cd "$repo_dir"

    old_rev="$(git rev-parse --short HEAD)"
    git fetch --quiet origin main
    # Fast-forward only: if someone edited files on the server, stop rather
    # than silently overwrite them.
    git merge --ff-only --quiet origin/main
    new_rev="$(git rev-parse --short HEAD)"
    echo "==> Code: $old_rev -> $new_rev"

    echo "==> Installing requirements"
    .venv/bin/pip install --quiet --disable-pip-version-check -r requirements.txt

    restarts_before="$(systemctl show "$SERVICE" -p NRestarts --value)"
    echo "==> Restarting $SERVICE"
    sudo -n /usr/bin/systemctl restart "$SERVICE"

    # A broken release usually crashes within seconds (import error, bad
    # config). systemd would then auto-restart it, so check the restart count
    # too, not just whether it's "active" right now.
    sleep 20
    restarts_after="$(systemctl show "$SERVICE" -p NRestarts --value)"
    if ! systemctl is-active --quiet "$SERVICE" || [ "$restarts_after" != "$restarts_before" ]; then
        echo "!! $SERVICE is not running cleanly after deploy (restarts: $restarts_before -> $restarts_after)"
        journalctl -u "$SERVICE" -n 40 --no-pager || true
        exit 1
    fi
    echo "==> $SERVICE is running at $new_rev"
    journalctl -u "$SERVICE" -n 10 --no-pager || true
}

main "$@"
exit
