# Google Drive Webhook Service — Implementation Document

**Project:** Google Drive Real-Time File Sync Service
**Author:** Suraj Kothule
**Date:** February 23, 2026
**Repository:** [github.com/SurajKothule/Drive-Reader](https://github.com/SurajKothule/Drive-Reader)

---

## 1. Problem Statement

The team needed a service that **automatically detects file changes** in Google Drive and **downloads updated files** in real-time — without manual polling or user intervention.

**Previous approach:** A Python script that had to be run manually each time to check for changes. This was unreliable, required human effort, and had no real-time capability.

---

## 2. Solution Overview

A **FastAPI-based webhook service** that uses Google Drive's push notification API (`changes.watch()`) to receive real-time notifications whenever files are created, modified, or deleted.

### Key Capabilities

| Capability | Description |
|------------|-------------|
| Real-time detection | Google Drive pushes notifications instantly on file changes |
| Automatic download | Changed files are downloaded to a local directory |
| Background processing | Webhook returns HTTP 200 immediately; processing happens async |
| Duplicate handling | Deduplication layer prevents processing the same event twice |
| Token auto-refresh | OAuth credentials refresh automatically when expired |
| Production-ready | Dockerfile and Cloud Run deployment guide included |

---

## 3. Architecture

```
┌──────────────────┐
│   Google Drive    │
│  (file changed)   │
└────────┬─────────┘
         │ HTTPS push notification
         ▼
┌──────────────────┐
│   ngrok / Cloud   │
│   Run (HTTPS)     │
└────────┬─────────┘
         │
         ▼
┌──────────────────────────────────────────┐
│          FastAPI Server                   │
│                                          │
│  POST /webhook                           │
│  ┌─────────────────────────────────────┐ │
│  │ 1. Validate X-Goog-Channel-ID      │ │
│  │ 2. Validate X-Goog-Resource-State  │ │
│  │ 3. Check for duplicate messages     │ │
│  │ 4. Return HTTP 200                  │ │
│  │ 5. Queue background task            │ │
│  └─────────────────────────────────────┘ │
│                                          │
│  Background Task                         │
│  ┌─────────────────────────────────────┐ │
│  │ 1. Call changes.list() API          │ │
│  │ 2. Log file metadata                │ │
│  │ 3. Download changed files           │ │
│  │ 4. Update page token                │ │
│  └─────────────────────────────────────┘ │
│                                          │
│  GET /health  →  {"status": "ok"}        │
│  GET /docs    →  Swagger UI              │
└──────────────────────────────────────────┘
```

---

## 4. Technology Stack

| Component | Technology | Purpose |
|-----------|-----------|---------|
| Web Framework | FastAPI (Python) | Async HTTP server with auto-generated docs |
| Google API | google-api-python-client | Drive v3 API integration |
| Authentication | OAuth 2.0 (user credentials) | Secure access to Drive files |
| Configuration | Pydantic Settings + .env | Environment-based config management |
| Tunneling | pyngrok (ngrok) | Local HTTPS exposure for development |
| Deployment | Docker + Google Cloud Run | Serverless container hosting |

---

## 5. Project Structure

```
Drive Reader/
├── main.py               # App entry point + startup lifecycle
├── config.py             # Environment-based settings
├── services/
│   ├── auth.py           # OAuth 2.0 credential management
│   └── drive.py          # Drive API operations
├── routes/
│   └── webhook.py        # Webhook endpoint
├── .env.example          # Configuration template
├── requirements.txt      # Python dependencies
├── Dockerfile            # Production container
├── DEPLOY.md             # Cloud Run deployment guide
└── README.md             # Developer documentation
```

---

## 6. Implementation Details

### 6.1 Authentication (`services/auth.py`)

- Loads OAuth 2.0 user credentials from `token.pickle`
- Automatically refreshes expired tokens using the refresh token
- Falls back to interactive OAuth flow if no valid credentials exist
- Credentials are persisted to avoid re-authentication

### 6.2 Drive Service (`services/drive.py`)

- **Singleton pattern** for the Drive API client (one instance per process)
- **Page token persistence** via JSON file — tracks which changes have been processed
- **Webhook registration** using `changes.watch()` on startup
- **Change processing** — iterates through `changes.list()`, skips Google Docs native formats, and downloads regular files
- **Error handling** — all API calls wrapped in try/except with structured logging

### 6.3 Webhook Endpoint (`routes/webhook.py`)

- Validates `X-Goog-Channel-ID` header against the configured channel ID (rejects unauthorized requests with HTTP 403)
- Handles Google's `sync` notification (initial channel verification)
- Filters valid resource states: `change`, `update`, `trash`, `untrash`
- **Deduplication** via an LRU cache (OrderedDict, max 1000 entries) tracking message numbers
- Processes changes asynchronously using FastAPI's `BackgroundTasks`

### 6.4 Startup Lifecycle (`main.py`)

On server start (via FastAPI lifespan):
1. Build and cache Drive API service
2. Ensure a page token exists (fetch from API if first run)
3. Register webhook with Google Drive
4. Begin accepting HTTP requests

---

## 7. Security Measures

| Measure | Implementation |
|---------|---------------|
| Channel validation | Rejects webhooks with mismatched `X-Goog-Channel-ID` |
| Credential security | `token.pickle`, `client_secret.json`, `.env` excluded from git |
| Token refresh | Automatic refresh prevents credential expiry failures |
| HTTPS requirement | Google Drive enforces HTTPS for webhook callbacks |
| Non-root container | Dockerfile runs as unprivileged `appuser` |

---

## 8. How to Run

### Local Development

```bash
# Terminal 1: Start HTTPS tunnel
python -c "from pyngrok import ngrok; tunnel = ngrok.connect(8001); \
  print('URL:', tunnel.public_url); input('Press Enter to stop...')"

# Update .env with the ngrok URL
# WEBHOOK_URL=https://xxxx.ngrok-free.app/webhook

# Terminal 2: Start server
uvicorn main:app --reload --port 8001
```

### Production (Google Cloud Run)

```bash
docker build -t gcr.io/PROJECT_ID/drive-webhook .
docker push gcr.io/PROJECT_ID/drive-webhook
gcloud run deploy drive-webhook \
  --image gcr.io/PROJECT_ID/drive-webhook \
  --platform managed --region us-central1 \
  --allow-unauthenticated
```

---

## 9. API Endpoints

| Method | Path | Description | Auth |
|--------|------|-------------|------|
| `POST` | `/webhook` | Receives Drive push notifications | Channel ID validation |
| `GET` | `/health` | Health check | None |
| `GET` | `/docs` | Interactive API documentation (Swagger) | None |

---

## 10. Testing & Verification

| Test | Result |
|------|--------|
| All module imports | ✅ Pass |
| Server startup | ✅ Clean lifecycle logs |
| Health check (`GET /health`) | ✅ Returns `{"status": "ok"}` |
| Webhook registration | ✅ Registered via ngrok HTTPS |
| Live file change detection | ✅ Google Drive push received and processed |
| File download | ✅ Files saved to `downloads/` |
| Graceful shutdown | ✅ Clean shutdown logs |

---

## 11. Future Improvements

| Enhancement | Priority | Description |
|-------------|----------|-------------|
| Cloud Storage integration | High | Write downloads to GCS instead of local disk |
| Webhook auto-renewal | High | Re-register webhook before expiration (~7 days) |
| Database persistence | Medium | Replace JSON file with a database for page tokens |
| Retry logic | Medium | Retry failed downloads with exponential backoff |
| Monitoring & alerting | Medium | Add Prometheus metrics and error alerting |
| Multi-user support | Low | Support multiple Google accounts |
