# Deploy Cheltope Company Research

This deploys the API and the built web UI together so they can be served at
[research.cheltope.online](https://research.cheltope.online). No secrets belong
in the image or in git. Put keys in a `.env` file on the server, created from
[`.env.example`](.env.example).

## What you need

- Docker with Compose v2 on the host that will run the container (linux/arm64 for a t4g.small)
- A host that can reach the LLM and search providers
- A Cloudflare Tunnel on that host, aimed at `http://127.0.0.1:8000`
- About 2 GB of RAM for the image build. Add swap if the build is killed (see below)

An LLM key is required from one of these places:

| Variable | Required | Purpose |
| --- | --- | --- |
| `OPENROUTER_API_KEY` | One LLM key is required | All research steps. Visitors can instead paste a key in Settings. |
| `OPENAI_API_KEY` | One LLM key is required | Used when no OpenRouter key is available |
| `GEMINI_API_KEY` | No | Briefings when OpenRouter is not configured |
| `OPENROUTER_MODEL` | No | Default model. The UI can still pick another. |
| `TAVILY_API_KEY` | Recommended for the demo | Server search key. When it is set, visitors can submit the form without pasting a key. `GET /config` and `GET /health` report `server_tavily: true` and never return the key. |
| `MONGODB_URI` | No | Persist jobs and reports |
| `MONGODB_DB` | No | Database name. Defaults to `cheltope_research`. |
| `CORS_ORIGINS` | No | Comma-separated browser origins. `.env.example` sets `https://research.cheltope.online`. If the variable is unset, the API allows `PUBLIC_APP_URL` only. Use `*` or `http://localhost:5174` when the Vite dev server is on another origin. |
| `PUBLIC_APP_URL` | No | Sent to OpenRouter as the app URL, and the CORS default when `CORS_ORIGINS` is unset. Default `https://research.cheltope.online`. |
| `RATE_LIMIT_PER_IP_HOUR` | No | Research jobs per visitor IP per hour. Default `3`. |
| `RATE_LIMIT_GLOBAL_DAY` | No | Research jobs per day for this process. Default `40`. |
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

The image is `cheltope-company-research`. Compose publishes it only on
`127.0.0.1:8000`, so it is not reachable from the public network except through
the tunnel on this machine. The process serves both the UI and the API. Check it
with:

```bash
curl -fsS http://127.0.0.1:8000/health
```

The health payload includes `server_tavily` and `server_llm`. Both are booleans.

Same-origin requests do not need a special `VITE_API_URL`. With the UI and API
on `https://research.cheltope.online`, leave `VITE_API_URL` empty at build time.
If the UI is later hosted on a different origin, rebuild with that API URL and
set `CORS_ORIGINS` to that origin:

```bash
VITE_API_URL=https://research.cheltope.online docker compose -f docker-compose.prod.yml up --build -d
```

`VITE_*` values are baked in when the image is built. Changing them requires a
rebuild.

## Cloudflare Tunnel

The container binds to loopback. `cloudflared` on the same host should target
`http://127.0.0.1:8000`. A minimal ingress, with the tunnel id and credentials
kept outside git:

```yaml
ingress:
  - hostname: research.cheltope.online
    service: http://127.0.0.1:8000
  - service: http_status:404
```

Cloudflare sets `CF-Connecting-IP`. The research rate limit uses that header
first, then the first `X-Forwarded-For` address, then the socket address.
`POST /research` is limited to `RATE_LIMIT_PER_IP_HOUR` (default 3) jobs per IP
each hour and `RATE_LIMIT_GLOBAL_DAY` (default 40) jobs per day for the whole
process. The counters live in memory and reset when the container restarts.
A refused job returns HTTP 429 with a `message` the page shows. PDF export does
not call Tavily or an LLM, so it is not counted.

Set `TAVILY_API_KEY` and `OPENROUTER_API_KEY` (or `OPENAI_API_KEY`) in `.env`
for the public demo. Visitors can then start research without pasting keys.
The form marks the Tavily field optional when `server_tavily` is true, and
Settings marks the OpenRouter field optional when `server_llm` is true.

## ARM64 and a 2 GB host

`node:20-slim` and `python:3.11-slim` publish `linux/arm64` images, and the
Python dependencies install from arm64 wheels. Build on the t4g.small itself:

```bash
docker compose -f docker-compose.prod.yml build
```

Do not set `--platform linux/amd64`. That forces emulation and will not fit
comfortably in 2 GB.

The Dockerfile caps Node at 768 MB and finishes the UI build before `pip install`,
so the two installs do not run together. If the kernel still kills the build,
add swap and retry:

```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
```

To keep the swap file after a reboot, add this line to `/etc/fstab`:

```
/swapfile none swap sw 0 0
```

## TLS

With the tunnel, Cloudflare terminates TLS and the container keeps serving HTTP
on loopback. A reverse proxy on the same host is optional. Point it at
`127.0.0.1:8000`.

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
