# Google Drive Webhook Service

A production-ready FastAPI service that listens for Google Drive file changes via push notifications and automatically downloads updated files.

## Architecture

```
┌──────────────┐    push notification    ┌──────────────────┐
│ Google Drive  │ ─────────────────────► │  ngrok (HTTPS)   │
│   (changes)   │                        │  public tunnel   │
└──────────────┘                         └────────┬─────────┘
                                                  │
                                                  ▼
                                         ┌──────────────────┐
                                         │  FastAPI Server   │
                                         │  POST /webhook    │
                                         │                   │
                                         │  1. Validate hdrs │
                                         │  2. Return 200    │
                                         │  3. Background:   │
                                         │     - Fetch changes│
                                         │     - Download     │
                                         └──────────────────┘
```

## Project Structure

```
Drive Reader/
├── main.py                 # App entry point + startup lifecycle
├── config.py               # Environment-based settings
├── services/
│   ├── auth.py             # OAuth 2.0 credential management
│   └── drive.py            # Drive API (webhook, changes, download)
├── routes/
│   └── webhook.py          # POST /webhook endpoint
├── .env                    # Your local config (not committed)
├── .env.example            # Config template
├── requirements.txt        # Python dependencies
├── Dockerfile              # Cloud Run container
├── DEPLOY.md               # Cloud Run deployment guide
├── token.pickle            # OAuth user credentials (auto-generated)
├── client_secret.json      # Google OAuth client secret
└── page_token.json         # Persisted Drive change token
```

## Prerequisites

- **Python 3.12+**
- A **Google Cloud project** with the Drive API enabled
- A **client_secret.json** OAuth 2.0 client credential file
- **pyngrok** for local HTTPS tunneling (or deploy to Cloud Run)

## Setup

### 1. Clone and Install Dependencies

```bash
cd "Drive Reader"
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # Windows
pip install -r requirements.txt
pip install pyngrok
```

### 2. Google OAuth Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project → Enable the **Google Drive API**
3. Go to **Credentials** → Create **OAuth 2.0 Client ID** (Desktop app)
4. Download the JSON and save it as `client_secret.json` in the project root

### 3. First-Time Authentication

Run once to generate `token.pickle`:

```bash
python -c "from services.auth import get_credentials; get_credentials()"
```

This opens a browser window for Google OAuth consent. After approving, your credentials are saved to `token.pickle`.

### 4. Configure Environment

Copy the template and fill in your values:

```bash
cp .env.example .env
```

Key settings in `.env`:

| Variable | Description | Default |
|----------|-------------|---------|
| `WEBHOOK_URL` | Public HTTPS URL for webhook | `http://localhost:8001/webhook` |
| `CHANNEL_ID` | UUID for the notification channel | Auto-generated |
| `DOWNLOAD_DIR` | Where files are saved | `downloads` |
| `PORT` | Server port | `8001` |

## Running Locally

### Terminal 1 — Start ngrok tunnel

```powershell
.\.venv\Scripts\Activate.ps1
python -c "from pyngrok import ngrok; tunnel = ngrok.connect(8001); print('URL:', tunnel.public_url); input('Press Enter to stop...')"
```

Copy the printed `https://xxxx.ngrok-free.app` URL into `.env`:

```
WEBHOOK_URL=https://xxxx.ngrok-free.app/webhook
```

> **Note:** The ngrok URL changes each restart on the free plan.

### Terminal 2 — Start the server

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn main:app --reload --port 8001
```

### Verify It Works

1. **Health check:** Open `http://localhost:8001/health` → should return `{"status": "ok"}`
2. **Test webhook:** Modify any file in your Google Drive
3. **Check logs:** The server terminal will show the detected change and file download

### Stopping

Press `Ctrl+C` in both terminals.

## How It Works

### Startup Flow

1. Loads OAuth credentials from `token.pickle` (auto-refreshes if expired)
2. Builds a Google Drive API v3 service
3. Ensures a **page token** exists (used to track which changes have been processed)
4. Registers a **webhook** with Google Drive via `changes.watch()`

### Webhook Flow

When a file changes in Google Drive:

1. Google sends a `POST` request to `/webhook`
2. The server **validates** the `X-Goog-Channel-ID` header
3. **Deduplicates** using `X-Goog-Message-Number`
4. Returns **HTTP 200** immediately
5. In a **background task**:
   - Calls `changes.list()` to get actual file changes
   - Logs file name, ID, and modified time
   - Downloads changed files to the `downloads/` folder
   - Saves the new page token

### Security

- **Header validation**: Rejects requests with an invalid `X-Goog-Channel-ID`
- **Deduplication**: Tracks recent message numbers to avoid processing the same notification twice
- **Token refresh**: Automatically refreshes expired OAuth tokens

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET`  | `/health` | Health check — returns `{"status": "ok"}` |
| `POST` | `/webhook` | Receives Google Drive push notifications |
| `GET`  | `/docs` | Auto-generated Swagger UI (FastAPI built-in) |

## Production Deployment

See [DEPLOY.md](./DEPLOY.md) for full Google Cloud Run deployment instructions.

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `WebHook callback must be HTTPS` | Use ngrok or deploy to Cloud Run — Google requires HTTPS |
| `ERR_NGROK_108` (1 session limit) | Close the old ngrok terminal before starting a new one |
| `ModuleNotFoundError` | Run `pip install -r requirements.txt` in your activated venv |
| `token.pickle` expired | Delete `token.pickle` and re-run the auth step |
| No changes detected | Modify a file in Drive, wait ~10 seconds, check server logs |
