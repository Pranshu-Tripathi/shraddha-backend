# Deploying shraddha-backend to Cloud Run

This is the one-time setup + the repeatable deploy. Commands assume bash/zsh and a recent `gcloud` SDK. Wherever you see a `$VAR`, set it once at the top of your shell.

## 0. Variables

```bash
export PROJECT_ID="shraddha-prod"           # your GCP project
export REGION="asia-south1"                 # pick the closest region to your users
export SERVICE_NAME="shraddha-backend"
export FACESWAP_SERVICE_NAME="face-swapper-backend"
export AR_REPO="apps"                       # Artifact Registry repo name

export ASSETS_BUCKET="${PROJECT_ID}-assets"
export FACESWAP_BUCKET="${PROJECT_ID}-face-swap"

export RUNTIME_SA="shraddha-backend@${PROJECT_ID}.iam.gserviceaccount.com"
export FACESWAP_SA="face-swapper@${PROJECT_ID}.iam.gserviceaccount.com"

gcloud config set project "$PROJECT_ID"
gcloud config set run/region "$REGION"
```

## 1. One-time project setup

### 1.1 Enable APIs

```bash
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  storage.googleapis.com \
  iamcredentials.googleapis.com \
  secretmanager.googleapis.com
```

`iamcredentials.googleapis.com` is required so the runtime SA can sign GCS URLs without a private key.

### 1.2 Artifact Registry repo

```bash
gcloud artifacts repositories create "$AR_REPO" \
  --repository-format=docker \
  --location="$REGION" \
  --description="App container images"
```

### 1.3 Buckets

```bash
gcloud storage buckets create "gs://${ASSETS_BUCKET}" \
  --location="$REGION" --uniform-bucket-level-access

gcloud storage buckets create "gs://${FACESWAP_BUCKET}" \
  --location="$REGION" --uniform-bucket-level-access
```

Folder structure inside the buckets (just create objects under these prefixes — GCS has no real folders):

```
gs://${ASSETS_BUCKET}/images/<category>/<file>
gs://${ASSETS_BUCKET}/audio/<category>/<file>

gs://${FACESWAP_BUCKET}/templates/<file>
gs://${FACESWAP_BUCKET}/uploads/...    (mobile writes here via signed PUT)
gs://${FACESWAP_BUCKET}/merges/...     (face-swap worker writes here)
```

### 1.4 Lifecycle rules on the face-swap bucket

`uploads/` is PII (selfies); `merges/` is derived data. Cap retention.

```bash
cat > /tmp/lifecycle.json <<'EOF'
{
  "lifecycle": {
    "rule": [
      {
        "action": {"type": "Delete"},
        "condition": {"age": 1, "matchesPrefix": ["uploads/"]}
      },
      {
        "action": {"type": "Delete"},
        "condition": {"age": 7, "matchesPrefix": ["merges/"]}
      }
    ]
  }
}
EOF
gcloud storage buckets update "gs://${FACESWAP_BUCKET}" --lifecycle-file=/tmp/lifecycle.json
```

### 1.5 Runtime service accounts

```bash
gcloud iam service-accounts create shraddha-backend --display-name="shraddha-backend runtime"
gcloud iam service-accounts create face-swapper      --display-name="face-swapper-backend runtime"
```

### 1.6 IAM bindings for `shraddha-backend`

```bash
# Read/write/sign on both buckets
for B in "$ASSETS_BUCKET" "$FACESWAP_BUCKET"; do
  gcloud storage buckets add-iam-policy-binding "gs://${B}" \
    --member="serviceAccount:${RUNTIME_SA}" \
    --role="roles/storage.objectUser"
done

# Sign V4 URLs without a private key (calls IAM signBlob on itself)
gcloud iam service-accounts add-iam-policy-binding "$RUNTIME_SA" \
  --member="serviceAccount:${RUNTIME_SA}" \
  --role="roles/iam.serviceAccountTokenCreator"
```

### 1.7 IAM bindings for `face-swapper`

```bash
# Read templates + selfies, write merges
gcloud storage buckets add-iam-policy-binding "gs://${FACESWAP_BUCKET}" \
  --member="serviceAccount:${FACESWAP_SA}" \
  --role="roles/storage.objectUser"
```

### 1.8 Let `shraddha-backend` invoke `face-swapper`

Run this *after* the face-swap service exists (§3). It grants the backend permission to call the face-swap Cloud Run service with an ID token.

```bash
gcloud run services add-iam-policy-binding "$FACESWAP_SERVICE_NAME" \
  --member="serviceAccount:${RUNTIME_SA}" \
  --role="roles/run.invoker"
```

## 2. Deploy `shraddha-backend`

From this repo root:

```bash
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}/${SERVICE_NAME}:$(git rev-parse --short HEAD)"

gcloud builds submit --tag "$IMAGE"

gcloud run deploy "$SERVICE_NAME" \
  --image "$IMAGE" \
  --service-account "$RUNTIME_SA" \
  --allow-unauthenticated \
  --concurrency 80 \
  --cpu 1 --memory 512Mi \
  --min-instances 0 --max-instances 10 \
  --timeout 60s \
  --set-env-vars "ENV=prod,LOG_LEVEL=INFO" \
  --set-env-vars "GCS_ASSETS_BUCKET=${ASSETS_BUCKET}" \
  --set-env-vars "GCS_FACESWAP_BUCKET=${FACESWAP_BUCKET}" \
  --set-env-vars "SIGNED_URL_TTL_SECONDS=900" \
  --set-env-vars "LISTING_CACHE_TTL_SECONDS=60" \
  --set-env-vars "SERVICE_ACCOUNT_EMAIL=${RUNTIME_SA}" \
  --set-env-vars "FACE_SWAP_SERVICE_URL=https://${FACESWAP_SERVICE_NAME}-xxxxx-${REGION}.run.app"
```

Notes:
- `SERVICE_ACCOUNT_EMAIL` is **required** for V4 URL signing on Cloud Run.
- `FACE_SWAP_SERVICE_URL` is the face-swap service's Cloud Run URL — fill in after §3.
- `--allow-unauthenticated` is fine for v1 (no app-level auth yet). Tighten when you turn on the shared API key (see §5).
- `--min-instances 0` is fine for dev/staging. Set `1` in prod once you want to avoid first-of-day cold starts.

Get the URL:

```bash
gcloud run services describe "$SERVICE_NAME" --format='value(status.url)'
```

## 3. Deploy `face-swapper-backend`

The face-swap service lives in its own repo: <https://github.com/Pranshu-Tripathi/face-swapper-backend>. Clone it and deploy it with **higher resources and lower concurrency** (ML workload).

```bash
git clone https://github.com/Pranshu-Tripathi/face-swapper-backend
cd face-swapper-backend

IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${AR_REPO}/${FACESWAP_SERVICE_NAME}:$(git rev-parse --short HEAD)"

gcloud builds submit --tag "$IMAGE"

gcloud run deploy "$FACESWAP_SERVICE_NAME" \
  --image "$IMAGE" \
  --service-account "$FACESWAP_SA" \
  --no-allow-unauthenticated \
  --concurrency 4 \
  --cpu 2 --memory 4Gi \
  --min-instances 0 --max-instances 5 \
  --timeout 300s
```

`--no-allow-unauthenticated` means only callers with `roles/run.invoker` can reach it — which we granted to `shraddha-backend` in §1.8.

Then **rerun §1.8** so the backend has invoker rights on this service.

Then **update `FACE_SWAP_SERVICE_URL`** on the backend with the URL of this service:

```bash
FACESWAP_URL=$(gcloud run services describe "$FACESWAP_SERVICE_NAME" --format='value(status.url)')
gcloud run services update "$SERVICE_NAME" --update-env-vars "FACE_SWAP_SERVICE_URL=${FACESWAP_URL}"
```

### Face-swap service contract

`shraddha-backend`'s `HTTPFaceSwapper` posts:

```
POST {FACE_SWAP_SERVICE_URL}/merge
Authorization: Bearer <google-id-token, audience = FACE_SWAP_SERVICE_URL>
Content-Type: application/json

{
  "bucket": "<faceswap-bucket>",
  "template_object": "templates/<id>",
  "selfie_object":   "uploads/yyyy/mm/dd/<uuid>.<ext>",
  "output_object":   "merges/yyyy/mm/dd/<uuid>.jpg"
}
```

It expects a 2xx on success; the merge bytes must be written by the worker to `gs://<bucket>/<output_object>`. If the face-swap repo's actual API differs, change only `app/adapters/face_swap/http_client.py` — services and routers don't move.

## 4. Local development

```bash
uv sync                                  # installs runtime + dev deps
cp .env.example .env                     # then edit
uv run uvicorn app.main:app --reload
```

For real GCS calls locally:

```bash
gcloud auth application-default login
gcloud auth application-default set-quota-project "$PROJECT_ID"
# Grant your user roles/storage.objectUser on the buckets, and
# roles/iam.serviceAccountTokenCreator on $RUNTIME_SA (so you can sign as it).
```

Run tests:

```bash
uv run pytest
```

## 5. Turning on the shared API key (when ready)

1. Generate and store the key:

   ```bash
   KEY=$(python -c "import secrets; print(secrets.token_urlsafe(32))")
   printf "%s" "$KEY" | gcloud secrets create shraddha-api-key --data-file=-
   gcloud secrets add-iam-policy-binding shraddha-api-key \
     --member="serviceAccount:${RUNTIME_SA}" --role="roles/secretmanager.secretAccessor"
   ```

2. Implement the `require_api_key` dependency described in architecture §11 and apply it at router level.

3. Mount the secret as an env var and redeploy:

   ```bash
   gcloud run services update "$SERVICE_NAME" \
     --update-secrets "API_KEY=shraddha-api-key:latest"
   ```

4. To rotate: write a new secret version, set `API_KEY_PREVIOUS=shraddha-api-key:<old-version>` for a grace window, then drop it.

## 6. Smoke test the deployment

```bash
URL=$(gcloud run services describe "$SERVICE_NAME" --format='value(status.url)')

curl -fsS "${URL}/healthz"
curl -fsS "${URL}/v1/images" | jq '.categories'
curl -fsS "${URL}/v1/face-swap/templates" | jq '.items[].id'
```

Full face-swap round-trip (run from a machine that can `curl` against signed URLs):

```bash
# 1. Ask backend for an upload URL
TICKET=$(curl -fsS -X POST "${URL}/v1/face-swap/upload-url" \
  -H 'Content-Type: application/json' -d '{"content_type":"image/jpeg"}')
PUT=$(echo "$TICKET" | jq -r .signed_put_url)
SELFIE=$(echo "$TICKET" | jq -r .selfie_id)

# 2. Upload a selfie to GCS directly
curl -fsS -X PUT -H 'Content-Type: image/jpeg' --data-binary @selfie.jpg "$PUT"

# 3. Trigger the merge
curl -fsS -X POST "${URL}/v1/face-swap/merge" \
  -H 'Content-Type: application/json' \
  -d "{\"template_id\":\"festival.jpg\",\"selfie_id\":\"${SELFIE}\"}" \
  | jq .
```

## 7. Common gotchas

- **Signed-URL errors at runtime** (`SERVICE_ACCOUNT_EMAIL must be set...`): the env var is missing or doesn't match the runtime SA. Cloud Run compute credentials have no private key, so the SDK needs the SA email + `iam.serviceAccountTokenCreator` on itself (§1.6).
- **403 from face-swap service**: backend SA missing `roles/run.invoker` on the face-swap service (§1.8), or `FACE_SWAP_SERVICE_URL` doesn't match the audience the ID token was minted for.
- **`storage.objects.list` denied**: the runtime SA doesn't have `roles/storage.objectUser` on the bucket (§1.6).
- **Stale listings after uploading new templates**: the in-process listing cache TTL (default 60s) hasn't expired. Set `LISTING_CACHE_TTL_SECONDS=0` to disable, or wait.
- **Cold start latency**: bump `--min-instances 1` for the production service; the startup itself is fast (no ML deps).
