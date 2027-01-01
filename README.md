# Discord Financial News Bot

Monitors news impacting **US stocks**, **Indonesian (IDX) stocks**, and **crypto**, uses
Jev (TypeSafe) to judge market impact, and auto-posts only the significant stories to per-market
Discord channels — plus on-demand price and technical-rating commands.

## Features

- **Auto-push news** — polls RSS feeds every N minutes and posts only **high-impact**
  stories (macro data, central-bank decisions, geopolitical shocks, major corporate news)
  as clean embeds, de-duplicated so you never see the same story twice.
- **Multi-stage cost filter** (see below) keeps LLM spend low.
- **Slash commands:**
  - `/ping` — health check
  - `/price <symbol> [market]` — current price (e.g. `AAPL`, `BBCA` + market `id`, `BTC`)
  - `/news <market>` — latest analyzed headlines (`us` / `id` / `crypto`)
  - `/ta <symbol> <exchange> <screener> [interval]` — TradingView technical rating
    (e.g. `AAPL NASDAQ america`, `BBCA IDX indonesia`, `BTCUSDT BINANCE crypto`)
  - `/watch add|remove|list` — manage a watchlist

## How the filtering pipeline works

Each poll runs a funnel designed to spend as little as possible:

```
Fetch RSS  →  Keyword gate  →  Jev: impact + channel  →  Jev: duplicates  →  post
 (free)         (free)           (per article)          (per passing article)
```

1. **Keyword gate** (`services/prefilter.py`) — a local word-boundary match against
   `PREFILTER_KEYWORDS`. Obvious noise is dropped at **zero cost**. Trusted sources skip it.
2. **Jev** (`services/jev.py`) — rates each survivor `high`/`medium`/`low` and picks its
   channel. Only articles meeting `MIN_IMPACT` (`TRUSTED_MIN_IMPACT` for trusted sources)
   continue. If Jev is unavailable, articles wait and are retried next poll.
3. **Duplicates** — Jev compares each passing headline with the stories posted in the last
   48 hours (up to 100) and drops it if one covers the same event, even in the other language.
   Dropped stories go to `duplicates.log` with the story they matched and Jev's confidence.

Each post is the linked headline, with the source and Jev's ratings in the footer.

Articles past `MAX_ARTICLES_PER_POLL` are carried over to the next poll.

Each poll logs the funnel:
```
[scheduler] us: fetched 75, gate-dropped 60, rated 15, passed 2, duplicates 1, posted 1
```

## Data sources

| Concern | Source | Key needed? |
|---|---|---|
| US + IDX prices | yfinance (Yahoo Finance) | No |
| Crypto prices | CoinGecko | No (optional key for higher limits) |
| News | Outlet RSS + **Google News RSS search** (incl. Bloomberg via `site:` filter) | **No** |
| Impact, channel, duplicates | Jev | Yes (TypeSafe) |
| Technical rating | TradingView via `tradingview-ta` (unofficial) | No |

News requires **no API keys** — Google News RSS provides keyword-scoped, real-time results
across many outlets with no rate limits.

## Local setup

1. **Install Python 3.11+**, then install dependencies:
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Create your `.env`** from the template and fill in your keys:
   ```powershell
   copy .env.example .env
   ```
   Required: `DISCORD_BOT_TOKEN`, `TYPESAFE_API_KEY`, and the three `CHANNEL_ID_*` values.

3. **Run the bot:**
   ```powershell
   python bot.py
   ```

On startup it registers the slash commands, does one initial news poll after ~20 seconds,
then polls on the configured interval.

## Configuration (.env)

| Var | Default | Notes |
|---|---|---|
| `POLL_INTERVAL_MINUTES` | 15 | How often to poll for news |
| `MAX_ARTICLES_PER_POLL` | 3 | Max articles **posted** per market per poll |
| `MAX_SCAN_PER_POLL` | 15 | Max articles **rated** per market per poll (bounds cost) |
| `MIN_IMPACT` | `high` | Only post at/above this impact (`high`/`medium`/`low`) |
| `PREFILTER_ENABLED` | `true` | The free keyword gate; `false` = analyze everything |
| `PREFILTER_KEYWORDS` | built-in list | Optional comma-separated override |
| `AUDIT_GATE` | `false` | QA mode — see below |
| `AUDIT_MAX` | 10 | Max gate-dropped articles audited per market per poll |
| `DUPLICATE_MIN_CONFIDENCE` | 0.7 | How sure Jev must be to hide a repeat. Raise it if real news gets hidden, lower it if repeats get through |
| `DB_PATH` | `bot.db` | SQLite file for de-dup + watchlist |

### Tuning the keyword gate (`AUDIT_GATE`)

The gate's one risk is dropping an important article that happens to use none of your
keywords. To find those, set `AUDIT_GATE=true` and restart. Gate-dropped articles then get
classified too, and any that come back high-impact are flagged:

```
[audit] us: gate DROPPED a 'high' article -> Powell signals rate pause
```

They're also appended to `gate_audit.log`. Add the missing word(s) to `PREFILTER_KEYWORDS`,
then set `AUDIT_GATE=false` to stop the extra cost. It's a tuning tool, not a permanent mode.

## Deployment (24/7 on a Linux VPS)

Tested on **Ubuntu 24.04** (DigitalOcean). Runs as a systemd service so it starts on boot
and restarts automatically if it crashes.

### 1. Server prep

```bash
# as root on a fresh droplet
adduser botuser
usermod -aG sudo botuser
rsync --archive --chown=botuser:botuser ~/.ssh /home/botuser
ufw allow OpenSSH
ufw enable
```

Then reconnect as `botuser` and install prerequisites:

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-venv python3-pip git tmux
```

> **Run long commands inside `tmux`.** If SSH drops mid-`apt upgrade`, the work continues
> on the server; reconnect and `tmux attach`. A dropped connection during a package
> configure can leave SSH itself broken.

### 2. Clone and install

```bash
cd ~
git clone https://github.com/Nich728/Discord-Financial-News-Bot.git
cd Discord-Financial-News-Bot
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Create `.env` on the server

`.env` is gitignored, so create it directly on the box:

```bash
nano .env      # paste your real values
chmod 600 .env # readable only by you
```

Test it runs before daemonizing:
```bash
python bot.py    # Ctrl+C once you see it log in
```

### 4. Install the systemd service

A ready-made unit lives at [`deploy/discordbot.service`](deploy/discordbot.service):

```bash
sudo cp deploy/discordbot.service /etc/systemd/system/discordbot.service
sudo systemctl daemon-reload
sudo systemctl enable --now discordbot
sudo systemctl status discordbot     # expect "active (running)"
```

Adjust `User=` and the paths in the unit if you deploy elsewhere.

### 5. Logs and updates

```bash
journalctl -u discordbot -f          # live logs
journalctl -u discordbot -n 100      # recent history

# deploy an update
cd ~/Discord-Financial-News-Bot
git pull
source .venv/bin/activate
pip install -r requirements.txt      # only if requirements changed
sudo systemctl restart discordbot
```

> Only run **one** instance. If the bot is also running on your PC, stop it — two instances
> post duplicate alerts to the same channels.

Once CI/CD is set up (below), merging to `main` does all of this automatically. To update by
hand anyway: `sudo -iu botuser ~/Discord-Financial-News-Bot/deploy/deploy.sh`.

## CI/CD (GitHub Actions)

- **CI** ([`ci.yml`](.github/workflows/ci.yml)) runs on every pull request: `ruff check .`
  (real errors only: syntax, undefined names, unused imports) and `pytest` (no network or API
  keys needed). `main` is protected, so a PR can't be merged until this passes.
- **CD** ([`cd.yml`](.github/workflows/cd.yml)) runs when a PR is merged into `main`. It SSHes
  into the server as `botuser`, which runs [`deploy/deploy.sh`](deploy/deploy.sh):
  fast-forward to `origin/main`, `pip install -r requirements.txt`, restart the service, then
  fail the job if the bot isn't running cleanly 20 seconds later (the job log shows the
  service's last log lines).

A failed deploy leaves the new code in place with the error in the job log. Fix forward, or
revert the commit on GitHub; the revert merges to `main` and redeploys. **Actions → CD →
Run workflow** on `main` redeploys without a new commit.

Run the same checks locally before pushing:
```bash
pip install -r requirements-dev.txt
ruff check .
pytest -q
```

### One-time setup

**1. On your PC**, create a key used only by GitHub Actions. Keep it outside the repo, and
press Enter twice at the passphrase prompt (Actions can't type one):
```bash
ssh-keygen -t ed25519 -C "github-actions-deploy" -f ~/.ssh/github_actions_deploy
```
This makes `github_actions_deploy` (private) and `github_actions_deploy.pub` (public).

**2. On the server, as `ubuntu`** (an admin user), allow `botuser` to restart the service and
read its logs, and nothing else:
```bash
echo 'botuser ALL=(root) NOPASSWD: /usr/bin/systemctl restart discordbot' | sudo tee /etc/sudoers.d/discordbot-deploy
sudo chmod 440 /etc/sudoers.d/discordbot-deploy
sudo visudo -c                                # must print "parsed OK"
sudo usermod -aG systemd-journal botuser
```

**3. On the server**, authorize the key for `botuser`, pinned to the deploy script. `restrict`
turns off port forwarding, shells and PTYs, and `command=` means this key can only ever run
`deploy.sh`, whatever the client asks for:
```bash
sudo -iu botuser
mkdir -p ~/.ssh && chmod 700 ~/.ssh
echo 'restrict,command="/home/botuser/Discord-Financial-News-Bot/deploy/deploy.sh" <PASTE github_actions_deploy.pub HERE>' >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
exit
```

**4. On the server**, print the host key line for GitHub to verify the server with:
```bash
echo "<SERVER_IP> $(cut -d' ' -f1,2 /etc/ssh/ssh_host_ed25519_key.pub)"
```

**5. On GitHub**: **Settings → Environments → New environment** named `production`, then add
three environment secrets:

| Secret | Value |
|---|---|
| `DEPLOY_HOST` | the server's public IP |
| `DEPLOY_SSH_KEY` | the full contents of `github_actions_deploy` (the private key, incl. the BEGIN/END lines) |
| `DEPLOY_KNOWN_HOSTS` | the line printed in step 4 |

Then delete both `github_actions_deploy` files from your PC; GitHub holds the only copy it
needs. If the key ever leaks, remove its line from `~botuser/.ssh/authorized_keys`.

**6. Recommended:** **Settings → Branches → Add rule** for `main` → *Require status checks to
pass before merging* → select **test**, so a PR with failing tests can't be merged.

## Notes

- **First run** posts up to `MAX_ARTICLES_PER_POLL` recent items per market, then only
  brand-new stories after that.
- **Feeds and queries** live at the top of `services/news.py` — add outlets with a
  `site:example.com` Google News query, or drop in more RSS URLs.
- **Cost:** Jev is the only paid service. Watch the `gate-dropped` vs `rated` counts to see
  what the keyword gate saves.
- **Timeouts:** every feed request (15s) and Jev call (15s) is bounded so one dead server
  can't stall the scheduler.

_Informational only — not financial advice._

## Project layout

```
bot.py              # entry point + slash commands
config.py           # env loading + keyword list
scheduler.py        # APScheduler poll job + gate audit
services/
  prices.py         # yfinance + CoinGecko
  news.py           # outlet RSS + Google News RSS aggregation
  prefilter.py      # free keyword gate
  jev.py            # Jev: impact rating, channel, duplicate detection
  technical.py      # TradingView rating (optional)
  publisher.py      # Discord embeds
storage/
  db.py             # SQLite: seen-articles cache + watchlist
deploy/
  discordbot.service  # systemd unit for 24/7 VPS hosting
  deploy.sh           # server-side update + restart (run by CD)
tests/              # pytest suite (no network)
.github/workflows/
  ci.yml            # lint + tests on pull requests
  cd.yml            # deploy when a PR is merged to main
```
