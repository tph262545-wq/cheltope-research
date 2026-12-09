# Deploy Cheltope Company Research

This deploys the API and the built web UI together so they can be served at
[research.cheltope.online](https://research.cheltope.online). No secrets belong
in the image or in git. Put keys in a `.env` file on the server, created from
[`.env.example`](.env.example).

## What you need

- Docker with Compose v2
- A host that can reach the LLM and search providers
- DNS for `research.cheltope.online` pointing at that host
- TLS in front of the container (Caddy and nginx examples are below)

An LLM key is required from one of these places:

| Variable | Required | Purpose |
| --- | --- | --- |
| `OPENROUTER_API_KEY` | One LLM key is required | All research steps. Visitors can instead paste a key in Settings. |
| `OPENAI_API_KEY` | One LLM key is required | Used when no OpenRouter key is available |
| `GEMINI_API_KEY` | No | Briefings when OpenRouter is not configured |
| `OPENROUTER_MODEL` | No | Default model. The UI can still pick another. |
| `TAVILY_API_KEY` | No | Server fallback. The form asks for a key per session when this is empty. |
| `MONGODB_URI` | No | Persist jobs and reports |
| `MONGODB_DB` | No | Database name. Defaults to `cheltope_research`. |
| `CORS_ORIGINS` | No | Comma-separated browser origins. Use `*` only for local development. |
| `PUBLIC_APP_URL` | No | Sent to OpenRouter as the app URL. Default `https://research.cheltope.online`. |
| `SERVE_UI` | No | `1` serves the built UI from the API process. The production Compose file sets this. |
| `PORT` | No | API port inside the container. Default `8000`. |
| `VITE_API_URL` | At image build | Browser API origin. Leave empty when the UI and API share `research.cheltope.online`. |
| `VITE_GOOGLE_MAPS_API_KEY` | No | Build-time key for headquarters autocomplete. Omit it to type locations manually. |

## Production container

From a checkout that contains `.env`:

```bash
cp .env.example .env
# edit .env and set at least one LLM key

docker compose -f docker-compose.prod.yml up --build -d
```

The image is `cheltope-company-research`. It listens on port `8000` and serves
both the UI and the API. Check it with:

```bash
curl -fsS http://127.0.0.1:8000/health
```

Same-origin requests do not need a special `VITE_API_URL`. Set
`CORS_ORIGINS=https://research.cheltope.online` so a browser on that host is
explicitly allowed. If the UI is later hosted on a different origin, rebuild
with that API URL:

```bash
VITE_API_URL=https://research.cheltope.online docker compose -f docker-compose.prod.yml up --build -d
```

`VITE_*` values are baked in when the image is built. Changing them requires a
rebuild.

## TLS

Point the proxy at `127.0.0.1:8000` and let the container keep serving HTTP.

Caddy:

```caddy
research.cheltope.online {
    reverse_proxy 127.0.0.1:8000
}
```

nginx:

```nginx
server {
    listen 443 ssl;
    server_name research.cheltope.online;

    # ssl_certificate and ssl_certificate_key go here

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
        proxy_read_timeout 3600s;
    }
}
```

`proxy_buffering off` matters for the research progress stream.

## Local Docker development

`docker-compose.yml` runs the API from source and the Vite dev server on port
`5174`. It expects a root `.env` and uses `VITE_API_URL=http://localhost:8000`
in the browser.

```bash
docker compose up --build
```

The dev services are `cheltope-research-api` and `cheltope-research-ui`.

## PDF text

Generated PDFs include the investment-advice disclaimer, including the
Vietnamese line. The image installs DejaVu so those characters render. On a
host install without Docker, install `fonts-dejavu-core` (the files
`/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf` and `DejaVuSans-Bold.ttf`).
