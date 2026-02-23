# Deploying to Google Cloud Run

This guide covers deploying the Drive Webhook Service to Google Cloud Run.

## Prerequisites

1. [Google Cloud SDK](https://cloud.google.com/sdk/docs/install) installed and authenticated
2. A GCP project with billing enabled
3. Docker installed locally (for building the image)
4. Your `token.pickle` and `client_secret.json` files ready

## Step 1: Configure Your Project

```bash
gcloud config set project YOUR_PROJECT_ID
gcloud services enable run.googleapis.com containerregistry.googleapis.com
```

## Step 2: Build and Push the Docker Image

```bash
# Build the image
docker build -t gcr.io/YOUR_PROJECT_ID/drive-webhook .

# Push to Google Container Registry
docker push gcr.io/YOUR_PROJECT_ID/drive-webhook
```

## Step 3: Deploy to Cloud Run

```bash
gcloud run deploy drive-webhook \
  --image gcr.io/YOUR_PROJECT_ID/drive-webhook \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars "WEBHOOK_URL=https://drive-webhook-HASH-uc.a.run.app/webhook" \
  --set-env-vars "CHANNEL_ID=your-uuid-here" \
  --set-env-vars "DOWNLOAD_DIR=downloads" \
  --memory 512Mi \
  --timeout 300
```

> **Note**: After the first deploy, copy the service URL from the output and
> re-deploy with the correct `WEBHOOK_URL`.

## Step 4: Verify Deployment

```bash
# Health check
curl https://drive-webhook-HASH-uc.a.run.app/health
# Expected: {"status":"ok"}
```

## Important Notes

### Credentials on Cloud Run

Since `token.pickle` contains user OAuth credentials, you have two options:

1. **Bundle in the image** (simple, less secure): include `token.pickle` and
   `client_secret.json` in the Docker image. Suitable for personal projects.

2. **Use Secret Manager** (recommended for production):
   ```bash
   # Store secrets
   gcloud secrets create token-pickle --data-file=token.pickle
   gcloud secrets create client-secret --data-file=client_secret.json

   # Mount as volumes in Cloud Run
   gcloud run deploy drive-webhook \
     --image gcr.io/YOUR_PROJECT_ID/drive-webhook \
     --set-secrets "/app/token.pickle=token-pickle:latest" \
     --set-secrets "/app/client_secret.json=client-secret:latest" \
     ...
   ```

### File Persistence

Cloud Run containers are **ephemeral** — downloaded files won't persist across
restarts. For production use, write downloads to **Cloud Storage** instead of
the local filesystem.

### Webhook Expiration

Google Drive webhooks expire (typically after ~1 week). For production, set up
a **Cloud Scheduler** job to periodically re-register the webhook:

```bash
gcloud scheduler jobs create http renew-drive-webhook \
  --schedule "0 0 * * *" \
  --uri "https://drive-webhook-HASH-uc.a.run.app/health" \
  --http-method GET
```

Or add a `/renew` endpoint to the service that re-registers the webhook.
