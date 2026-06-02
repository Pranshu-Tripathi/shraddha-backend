# Shraddha Backend — Architecture

## 1. Goals

- Serve mobile clients three things today: images, audio (ringtones), and a face-swap merge of (template, user selfie).
- Run on **Cloud Run** as a single FastAPI container — stateless, scale-to-zero, fast cold start.
- Be easy to extend: adding a new blob type, a new processing pipeline, or a new persistence layer (CloudSQL user profiles, IP-based prioritization) should slot in without touching unrelated code.
- Keep heavy/optional dependencies (e.g. face-swap ML stack) out of the request-serving container so cold starts stay fast and the bill stays small.

## 2. Non-goals

- No multi-region active-active. Single Cloud Run region with GCS multi-region bucket is fine for v1.
- No on-device ML. All merges happen server-side.
- No long-running background workers in v1 (face swap is synchronous request/response). Async pipeline is a later option (§10).

## 3. High-level diagram

```
                    ┌────────────────┐
                    │   Mobile App   │
                    └───────┬────────┘
                            │ HTTPS (JSON + signed URLs)
                            ▼
                ┌───────────────────────┐
                │  FastAPI on Cloud Run │  ← this repo
                │  ─────────────────── │
                │   api/    (routers)  │
                │   services/ (logic)  │
                │   adapters/ (I/O)    │
                └──┬────────┬────────┬─┘
       signed URL  │        │        │  HTTP
                   ▼        ▼        ▼
            ┌──────────┐ ┌──────┐ ┌──────────────────────┐
            │ GCS:     │ │ GCS: │ │ Face-Swap service    │
            │ images   │ │audio │ │ (separate Cloud Run, │
            │templates │ │      │ │  reuse of            │
            │ uploads  │ │      │ │ face-swapper-backend)│
            │ merges   │ │      │ └──────────────────────┘
            └──────────┘ └──────┘
                                   ┌──────────────────┐
                                   │ CloudSQL (future)│
                                   └──────────────────┘
```

The mobile app talks **only** to this FastAPI service. Bulk bytes (selfie upload, image/audio download, merged-image download) flow directly between the mobile app and GCS via short-lived **signed URLs** so Cloud Run doesn't pay egress or proxy bandwidth.

## 4. Layering

Three layers, strict one-way dependency (api → services → adapters):

| Layer | Responsibility | What it knows |
|---|---|---|
| **api/** (routers) | HTTP shape: paths, status codes, request/response schemas, auth dependency | FastAPI, pydantic models |
| **services/** | Business rules: "give me a signed URL for image X", "merge template T with selfie S" | Domain types only — no FastAPI, no GCS SDK |
| **adapters/** | Talk to the outside world: GCS, face-swap HTTP client, CloudSQL | The actual SDKs |

Adapters are exposed to services via **Protocol** interfaces (`ObjectStorage`, `FaceSwapper`, `UserRepository`). Services depend on the protocol, not the concrete class. This is what makes swapping GCS for a fake in tests, or swapping the face-swap HTTP client for an in-process call later, a one-line change.

## 5. Directory layout

```
shraddha-backend/
├── app/
│   ├── main.py                  # FastAPI app factory, router wiring, middleware
│   ├── config.py                # pydantic-settings: env-driven config
│   ├── dependencies.py          # FastAPI Depends providers (storage, services, auth)
│   │
│   ├── api/
│   │   └── v1/
│   │       ├── router.py        # aggregates v1 routers under /v1
│   │       ├── images.py        # GET /v1/images, /v1/images/{id}
│   │       ├── audio.py         # GET /v1/audio, /v1/audio/{id}
│   │       ├── face_swap.py     # POST /v1/face-swap/upload-url,
│   │       │                    # POST /v1/face-swap/merge
│   │       └── health.py        # GET /healthz, /readyz
│   │
│   ├── services/
│   │   ├── blob_service.py      # list/get for images & audio (generic over bucket)
│   │   ├── face_swap_service.py # orchestrates upload-url → call processor → return merge URL
│   │   └── user_service.py      # (future) profile CRUD
│   │
│   ├── adapters/
│   │   ├── storage/
│   │   │   ├── base.py          # class ObjectStorage(Protocol): list, signed_get_url, signed_put_url, exists
│   │   │   ├── gcs.py           # GCSObjectStorage — google-cloud-storage impl
│   │   │   └── memory.py        # InMemoryObjectStorage — for tests
│   │   ├── face_swap/
│   │   │   ├── base.py          # class FaceSwapper(Protocol): merge(template_id, selfie_uri) -> merge_uri
│   │   │   └── http_client.py   # HTTPFaceSwapper — calls the separate Cloud Run service
│   │   └── db/                  # (future) CloudSQL via SQLAlchemy + asyncpg
│   │
│   ├── schemas/                 # pydantic request/response models (the API contract)
│   │   ├── images.py
│   │   ├── audio.py
│   │   └── face_swap.py
│   │
│   └── core/
│       ├── logging.py           # structured JSON logging compatible with Cloud Logging
│       ├── errors.py            # AppError hierarchy + exception handlers
│       └── middleware.py        # request-id, timing, CORS
│
├── tests/
│   ├── unit/                    # services with fake adapters
│   ├── api/                     # FastAPI TestClient against the app with fakes wired
│   └── integration/             # opt-in tests against a real GCS bucket
│
├── Dockerfile
├── pyproject.toml               # uv or poetry; pin python 3.12
├── .dockerignore
└── README.md
```

## 6. Endpoints (v1)

| Method | Path | Purpose |
|---|---|---|
| GET | `/healthz` | liveness — always 200 |
| GET | `/readyz` | readiness — checks GCS reachability |
| GET | `/v1/images` | list image metadata (id, category, thumbnail signed URL) |
| GET | `/v1/images/{id}` | signed GET URL for one image |
| GET | `/v1/audio` | list ringtones (id, name, duration, signed URL) |
| GET | `/v1/audio/{id}` | signed GET URL for one audio file |
| POST | `/v1/face-swap/upload-url` | returns a **signed PUT URL** for the mobile app to upload the selfie directly to GCS; also returns the `selfie_id` to pass to /merge |
| POST | `/v1/face-swap/merge` | body: `{ template_id, selfie_id }`. Calls face-swap service, returns signed GET URL of the merged image |

All list endpoints support `?limit=&cursor=` pagination from the start — listing a bucket grows unbounded otherwise.

## 7. Key request flows

### 7.1 Browse images / audio
```
mobile → GET /v1/images?limit=20            (this service)
mobile ← [{id, signed_get_url, ...}, ...]
mobile → GET <signed_get_url>               (GCS directly)
mobile ← image bytes
```
Signed URLs are short-lived (e.g. 15 min). Cloud Run never sees the bytes.

### 7.2 Face-swap merge
```
1. mobile → POST /v1/face-swap/upload-url
   mobile ← { selfie_id, signed_put_url }

2. mobile → PUT <signed_put_url>            (GCS directly, uploads selfie)

3. mobile → POST /v1/face-swap/merge
            { template_id, selfie_id }
   server → FaceSwapper.merge(template_id, selfie_id)
            (HTTP call to face-swap Cloud Run service;
             that service reads template + selfie from GCS,
             writes merge to GCS, returns object name)
   mobile ← { merge_id, signed_get_url }

4. mobile → GET <signed_get_url>            (GCS directly, downloads merge)
```

Why three round-trips instead of one: keeps the request body small (no base64 selfie through FastAPI), keeps Cloud Run egress near zero, and the face-swap service can read/write GCS itself rather than relaying bytes.

## 8. Storage layout

Single GCS project, two buckets:

```
gs://shraddha-assets/
  images/<category>/<id>.<ext>          ← <category> is the tag (see below)
  audio/<category>/<id>.<ext>

gs://shraddha-face-swap/
  templates/<template_id>.jpg           ← uploaded directly to the bucket; no admin API
  uploads/<yyyy>/<mm>/<dd>/<uuid>.jpg   ← user selfies, lifecycle: delete after 24h
  merges/<yyyy>/<mm>/<dd>/<uuid>.jpg    ← merged outputs, lifecycle: delete after 7d
```

**Folder is the tag.** The first path segment under `images/` or `audio/` is treated as the `category` tag — no separate metadata store. `GET /v1/images?category=festival` filters by prefix; `GET /v1/images` with no filter lists across all categories. Same for audio. Listing returns `{ id, category, signed_get_url, ... }`. Operationally this means **adding a new tag = creating a new folder in the bucket** — no code, no deploy, no admin endpoint.

Templates work the same way: drop a `.jpg` under `templates/` in `shraddha-face-swap` and it's live. `GET /v1/face-swap/templates` lists by enumerating that prefix.

Lifecycle rules on `uploads/` and `merges/` cap storage cost and limit PII retention.

Object IDs in API responses are opaque strings (the object name relative to a known prefix). Never expose full `gs://` URIs.

**Listing latency note.** GCS `list_objects` over a prefix is cheap but not free, and we don't want to hit it on every mobile request. The blob service keeps a small in-memory cache of listings keyed by `(bucket, prefix)` with a short TTL (e.g. 60s). Cloud Run instances live long enough for this to be useful; staleness when ops uploads a new file is bounded by the TTL, which is fine for this use case. Cache is per-instance (no Redis needed).

## 9. The face-swap service

`face-swapper-backend` (heavy ML deps: insightface / onnxruntime / opencv) is deployed as its **own Cloud Run service**, separate from this one. This backend calls it via the `HTTPFaceSwapper` adapter.

- This service stays small + fast cold start; independent scaling; the face-swap repo keeps its own release cadence and Dockerfile.
- Face-swap service is provisioned with higher CPU/memory and lower per-instance concurrency (ML work is CPU-bound).
- Auth between the two: this backend's runtime service account holds `roles/run.invoker` on the face-swap service; the HTTP client attaches a Google-signed identity token per call. No shared secret needed for service-to-service.
- The face-swap service reads templates + selfies from GCS and writes the merge back to GCS itself — bytes never flow through this API.

If/when merges get slow enough that 60s Cloud Run request timeouts hurt, promote the flow to async: enqueue on Cloud Tasks → face-swap worker writes the merge → mobile polls `/v1/face-swap/merge/{id}` for status. The `FaceSwapper` protocol can grow a `submit()` + `status()` pair without disturbing routers or storage code.

## 10. Configuration & secrets

All config via env vars, parsed by `pydantic-settings` into a frozen `Settings` object exposed through `Depends`:

```
ENV=prod|staging|dev
GCS_ASSETS_BUCKET=shraddha-assets
GCS_FACESWAP_BUCKET=shraddha-face-swap
FACE_SWAP_SERVICE_URL=https://face-swapper-xxx.run.app
SIGNED_URL_TTL_SECONDS=900
LOG_LEVEL=INFO
```

- **Auth to GCS / face-swap service:** Cloud Run service account. No key files in the image, no env-var credentials. The runtime service account gets `roles/storage.objectUser` on the buckets and `roles/run.invoker` on the face-swap service.
- **Secrets** (when we add CloudSQL): Secret Manager, mounted as env vars in the Cloud Run revision.

## 11. Auth between mobile and backend

**v1: no auth.** Endpoints are open. CORS locked to the mobile app's expected origins; rate limiting via Cloud Armor or a simple in-process limiter on the merge endpoint to keep abuse cost-bounded.

**Next step: shared API key.** A `require_api_key` FastAPI dependency reads `X-Api-Key` and compares (constant-time) against a value stored in Secret Manager and injected as `API_KEY` env var. Wired in `app/dependencies.py` and applied at the router level via `dependencies=[Depends(require_api_key)]` — flip it on for all routes by adding it to `app.include_router(v1_router, dependencies=[...])`, or per-router if some endpoints stay public. To rotate, write a new secret version and roll the Cloud Run revision; support `API_KEY` + `API_KEY_PREVIOUS` for a grace window.

The seam is the same one user auth will eventually plug into: a single dependency that, when we move to per-user tokens, gets replaced with a token verifier that populates `CurrentUser` in `request.state`. Routers don't change.

## 12. Cloud Run specifics

- **Image:** distroless or `python:3.12-slim` base, install deps with `uv pip install --system`, copy `app/`, expose `$PORT` (Cloud Run sets it), `ENTRYPOINT ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]`.
- **Cold start:** lazy-construct the GCS client inside the dependency provider, not at import time. Avoid eager imports of anything heavy.
- **Concurrency:** start with `--concurrency=80`. All endpoints are I/O bound (GCS + HTTP).
- **Memory:** 512Mi is plenty for the API service (no ML here).
- **Min instances:** 0 in dev, 1 in prod to avoid cold-start latency on the first morning request.
- **Logging:** stdout JSON with `severity` and `trace` fields → Cloud Logging picks them up automatically.

## 13. Where the future requirements plug in

- **(4) User profile on login → CloudSQL.** Add `app/adapters/db/` with SQLAlchemy async + asyncpg, a `UserRepository` protocol, a `users.py` router, a `user_service.py`. The auth dependency from §11 already provides the user identity. No other layer changes.
- **(5) IP-based prioritization of returned data.** Add a `ClientContext` dependency that extracts the IP from `X-Forwarded-For` (Cloud Run sets this) and any other headers. Pass it into `blob_service.list_images(context)` — the service applies ordering. The router and the storage adapter don't change. Add a `RankingStrategy` protocol if more than one rule shows up.

## 14. Testing strategy

- **Unit:** services tested against `InMemoryObjectStorage` and a `FakeFaceSwapper`. Fast, no network.
- **API:** FastAPI `TestClient` with the same fakes wired through `app.dependency_overrides`.
- **Integration (opt-in, CI-tagged):** real GCS bucket in a sandbox project, real face-swap service in staging. Run on merge to main, not on every PR.

## 15. Decisions log

1. **Face-swap** runs as its own Cloud Run service; this backend calls it via `HTTPFaceSwapper` with a Google-signed identity token (§9).
2. **Auth** is none in v1; shared API key via `require_api_key` dependency comes next, with rotation via `API_KEY` / `API_KEY_PREVIOUS` (§11).
3. **Templates** are managed by uploading directly to `gs://shraddha-face-swap/templates/`. No admin API. `GET /v1/face-swap/templates` lists by enumerating that prefix (§8).
4. **Tags** are the GCS folder name. `images/<category>/...` and `audio/<category>/...` — category is the tag, surfaced in list responses and filterable via `?category=`. Adding a tag = creating a folder; no code change (§8).
