# UpTimer

A Python-based website uptime monitoring tool with HTTP/SSL checks, latency tracking, and Telegram notifications. Designed to wake up sleeping services (like Render free tier) on configurable schedules.

## Features

- **HTTP/HTTPS Monitoring**: Check website availability with customizable status codes
- **SSL Certificate Monitoring**: Track certificate expiry with configurable warning thresholds
- **Latency Tracking**: Monitor response times with alert thresholds
- **Telegram Notifications**: Real-time alerts via Telegram Bot API
- **Historical Data**: SQLite storage with uptime statistics
- **Flexible Configuration**: YAML-based config with multiple targets
- **Scheduled Wakeups**: Human-readable schedules ("every 2 days", "daily", "weekly") mapped to cron
- **Render Deployment**: Ready-to-use `render.yaml` for Cron Jobs with persistent disk
- **Web Config Generator**: Static frontend to generate config files visually

## Installation

```bash
# Clone or navigate to the project
cd UpTimer_Google

# Install dependencies
pip install -r requirements.txt
```

## Quick Start

### 1. Generate Configuration (Web UI)

Open `frontend/index.html` in a browser, or serve it:

```bash
cd frontend && python -m http.server 8080
# Open http://localhost:8080
```

Add your service URLs, choose wakeup schedules, then download `config.yaml` and `render.yaml`.

### 2. Or Use CLI

```bash
# Create sample config
python -m uptimer init config.yaml

# Add targets with schedules
python -m uptimer add https://mon-app.onrender.com --schedule "every 2 days" --name "Mon App"
python -m uptimer add https://api.exemple.com --schedule daily
python -m uptimer add https://autre.com  # continuous (every 30 min)

# List targets
python -m uptimer list

# Run single check (all targets)
python -m uptimer once -c config.yaml

# Run only targets with specific schedule
python -m uptimer once -c config.yaml --schedule "every 2 days"
```

### 3. Deploy to Render

1. Push your repo (with `config.yaml`, `render.yaml`, `requirements.txt`) to GitHub/GitLab
2. On Render: **New +** → **Blueprint** → Connect repo
3. Render detects `render.yaml` and creates Cron Jobs for each schedule
4. In each Cron Job's **Environment Variables**, add:
   - `TELEGRAM_BOT_TOKEN` (from [@BotFather](https://t.me/BotFather))
   - `TELEGRAM_CHAT_ID` (from [@userinfobot](https://t.me/userinfobot))
5. Deploy → Cron Jobs run on their schedules automatically

## Configuration

### Targets

Each target supports:

| Field | Description | Default |
|-------|-------------|---------|
| `name` | Display name | Auto from URL |
| `url` | Full URL to monitor | Required |
| `check_type` | `http`, `https`, `ssl` | `https` |
| `interval_seconds` | Check interval (daemon mode) | `60` |
| `timeout_seconds` | Request timeout | `10` |
| `expected_status_codes` | Acceptable HTTP codes | `[200, 201, 202, 204, 301, 302, 304, 307, 308]` |
| `ssl_check_days_before_expiry` | Days before expiry to warn | `30` |
| `latency_threshold_ms` | Alert threshold for response time | `5000` |
| `schedule` | Wakeup schedule (human-readable) | Continuous |
| `cron_schedule` | Auto-generated cron expression | Auto |

### Schedule Formats

| Human Format | Cron Expression | Render Cron Job |
|--------------|-----------------|-----------------|
| *(empty)* | `*/30 * * * *` | `uptimer-frequent` (every 30 min) |
| `daily` / `every day` | `0 6 * * *` | `uptimer-daily` (6 AM daily) |
| `every 2 days` | `0 6 */2 * *` | `uptimer-every-2-days` |
| `every 3 days` | `0 6 */3 * *` | `uptimer-every-3-days` |
| `every 5 days` | `0 6 */5 * *` | `uptimer-every-5-days` |
| `weekly` | `0 6 * * 0` | `uptimer-weekly` (Sunday 6 AM) |
| `monthly` | `0 6 1 * *` | `uptimer-monthly` (1st of month 6 AM) |
| `every 6 hours` | `0 */6 * * *` | Custom |

### Telegram

Configure via **Environment Variables** (recommended for Render) or `config.yaml`:

- `TELEGRAM_BOT_TOKEN` / `bot_token`: From [@BotFather](https://t.me/BotFather)
- `TELEGRAM_CHAT_ID` / `chat_id`: From [@userinfobot](https://t.me/userinfobot)
- `parse_mode`: `HTML` or `Markdown`
- `disable_web_page_preview`: `true`/`false`

### Storage

- `type`: `sqlite`
- `path`: Database file path (default: `data/uptimer.db`)
- `retention_days`: History retention (default: `30`)

## CLI Commands

```bash
# Daemon mode (continuous)
python -m uptimer run -c config.yaml

# Single check cycle
python -m uptimer once -c config.yaml
python -m uptimer once -c config.yaml --schedule "every 2 days"  # Filter by schedule

# Statistics
python -m uptimer stats -c config.yaml --hours 24

# Config management
python -m uptimer init [path]           # Create sample config
python -m uptimer add <url> [options]   # Add target
python -m uptimer list                  # List targets
python -m uptimer remove <name>         # Remove target
```

### Add Options

```bash
python -m uptimer add https://example.com \
  -n "Mon Service" \          # Custom name
  -s "every 2 days" \         # Schedule
  -t https \                  # Check type (http, https, ssl)
  --timeout 15                # Timeout seconds
```

## Render Deployment Details

The `render.yaml` creates multiple **Cron Jobs** sharing a **persistent disk** (`uptimer-data`) for the SQLite database:

| Cron Job | Schedule | Targets |
|----------|----------|---------|
| `uptimer-frequent` | Every 30 min | No schedule / "continuous" |
| `uptimer-daily` | Daily 6 AM | `daily`, `every day` |
| `uptimer-every-2-days` | Every 2 days 6 AM | `every 2 days` |
| `uptimer-every-3-days` | Every 3 days 6 AM | `every 3 days` |
| `uptimer-every-5-days` | Every 5 days 6 AM | `every 5 days` |
| `uptimer-weekly` | Sunday 6 AM | `weekly` |
| `uptimer-monthly` | 1st of month 6 AM | `monthly` |

**Secrets**: Never put `TELEGRAM_BOT_TOKEN` or `TELEGRAM_CHAT_ID` in `config.yaml`. Use Render's Environment Variables (they're mounted as files at `/etc/secrets/<KEY>` and auto-detected).

## Project Structure

```
UpTimer_Google/
├── config.yaml              # Your configuration
├── render.yaml              # Render Blueprint (Cron Jobs)
├── requirements.txt         # Python dependencies
├── README.md               # This file
├── frontend/               # Static config generator UI
│   ├── index.html
│   └── app.js
├── uptimer/
│   ├── __init__.py
│   ├── __main__.py         # Entry point
│   ├── config/
│   │   ├── schema.py       # Dataclasses
│   │   └── loader.py       # Config + env var loading
│   ├── core/
│   │   ├── checker.py      # HTTP/SSL checks
│   │   └── app.py          # Orchestrator
│   ├── notifiers/
│   │   └── telegram.py     # Telegram bot
│   ├── storage/
│   │   └── sqlite.py       # SQLite backend
│   ├── utils/
│   │   └── schedule.py     # Human→cron parser
│   └── cli/
│       └── main.py         # CLI commands
└── tests/
    └── (test files)
```

## Running Locally as Service

### Systemd (Linux)

```ini
# /etc/systemd/system/uptimer.service
[Unit]
Description=UpTimer Website Monitor
After=network.target

[Service]
Type=simple
User=youruser
WorkingDirectory=/path/to/UpTimer_Google
ExecStart=/usr/bin/python -m uptimer run -c config.yaml
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

### Docker

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["python", "-m", "uptimer", "run", "-c", "config.yaml"]
```

## License

MIT License