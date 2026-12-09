# Cheltope Company Research

Cheltope Company Research turns a company, issuer, sector, or crypto project into a sourced briefing. The FastAPI backend runs a LangGraph research pipeline. The React interface picks a report template, follows the job, and exports the finished report as a PDF.

This product is a modified distribution of [Company Research Agent](https://github.com/guy-hartstein/company-research-agent) by guy-hartstein, licensed under Apache-2.0. See [NOTICE](NOTICE). The [LICENSE](LICENSE) file is the original Apache license, unchanged.

Deployment for [research.cheltope.online](https://research.cheltope.online) is described in [DEPLOY.md](DEPLOY.md).

## What it does

- Researches a subject with Tavily search and writes a structured briefing.
- Offers four report templates:
  - **Company briefing** (default): business, industry, financial context, and recent news.
  - **Earnings & filings**: recent results, filings, guidance, and peer context.
  - **Macro & sector**: sector structure, macro drivers, regulation, and recent developments.
  - **Crypto due diligence**: project overview, tokenomics, team and ecosystem, plus market data, on-chain sources, and risks.
- Runs on any model available through [OpenRouter](https://openrouter.ai), or on direct OpenAI and Gemini keys.
- Streams progress to the browser and supports PDF export.
- Shows an investment-advice disclaimer in the interface and appends it to reports and PDFs. The briefings are not investment advice / không phải lời khuyên đầu tư.
- Optionally persists jobs and reports in MongoDB.

## Architecture

```text
React + Vite UI
      │  POST /research  (includes report_template)
      ▼
FastAPI application
      │
      ▼
Research graph
  grounding → analysts → collector → curator → enricher → briefing → editor
      │
      ├── Tavily: research and relevance scoring
      └── LLM: query generation, briefings, final editing
```

The template changes the search queries, the briefing prompts, and the section headings. The graph shape stays the same, so the default company briefing still uses the original prompts. If the editor model drops a required heading, the API rebuilds the report from the section briefings so the template outline is still present.

The UI connects with `VITE_API_URL` and receives updates from `GET /research/{job_id}/stream`. An empty `VITE_API_URL` in a production build uses the same origin as the page.

## Prerequisites

- Python 3.11 or later
- Node.js 18 or later
- An [OpenRouter API key](https://openrouter.ai/keys), set in the backend `.env` or pasted into Settings (or an OpenAI key, plus an optional Gemini key)
- A Tavily API key entered in the app for each research session, or a backend fallback key
- A Google Maps API key only if you want location autocomplete
- MongoDB only if you want persistent jobs and reports

## Run locally

1. Create a virtual environment and install the backend dependencies:

   ```bash
   python -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```

2. Create `.env` from the example and set the required backend keys:

   ```bash
   cp .env.example .env
   ```

   ```env
   OPENROUTER_API_KEY=your_openrouter_key
   # Optional. Defaults to OpenRouter. Example for another OpenAI-compatible endpoint:
   # LLM_BASE_URL=https://api.experientiallabs.ai/v1
   # OPENROUTER_MODEL=gpt-6-luna:free
   TAVILY_API_KEY=your_tavily_key
   # Vite runs on another origin. The public demo uses https://research.cheltope.online instead.
   CORS_ORIGINS=http://localhost:5174
   PUBLIC_APP_URL=https://research.cheltope.online
   ```

3. Configure the frontend:

   ```bash
   cp ui/.env.development.example ui/.env.development.local
   cd ui && npm install && cd ..
   ```

   Set `VITE_API_URL=http://localhost:8000` in `ui/.env.development.local`. Add `VITE_GOOGLE_MAPS_API_KEY` only when location autocomplete is needed.

4. Start the API:

   ```bash
   .venv/bin/uvicorn application:app --reload --port 8000
   ```

5. Start the UI:

   ```bash
   cd ui
   npm run dev
   ```

Open [http://localhost:5174](http://localhost:5174). The API docs are at [http://localhost:8000/docs](http://localhost:8000/docs). `./setup.sh` installs dependencies and writes `.env`.

### Choosing a model

Click the model button in the header to open **Settings**. An OpenRouter key stored there stays in the browser and is sent with each research request. If no OpenRouter key is available, the backend uses `OPENAI_API_KEY`, and Gemini for briefings when `GEMINI_API_KEY` is set.

## Docker

Development, with the API on port `8000` and the Vite UI on port `5174`:

```bash
docker compose up --build
```

Production image `cheltope-company-research`, serving the built UI and the API on one port:

```bash
docker compose -f docker-compose.prod.yml up --build -d
```

See [DEPLOY.md](DEPLOY.md) for the reverse proxy in front of `research.cheltope.online`.

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/research` | Start a job. Accepts `report_template` (`company`, `earnings`, `macro`, `crypto`) plus optional `openrouter_api_key` and `model`. |
| `GET` | `/templates` | List report templates and their section labels. |
| `GET` | `/models` | List text models available on OpenRouter (cached for an hour). |
| `GET` | `/config` | Report which LLM keys the server has configured and the default model. |
| `GET` | `/health` | Liveness check. |
| `GET` | `/research/{job_id}/stream` | Server-sent progress and completion events. |
| `GET` | `/research/{job_id}/report` | Retrieve a completed report. |
| `POST` | `/generate-pdf` | Generate a PDF from report Markdown. The disclaimer is appended. |
| `GET` | `/research/pdf/{filename}` | Download a generated PDF. |

Example request:

```bash
curl -X POST http://localhost:8000/research \
  -H 'Content-Type: application/json' \
  -d '{
    "company": "Example",
    "company_url": "https://example.com",
    "industry": "Software",
    "hq_location": "Remote",
    "report_template": "earnings"
  }'
```

`model` and `openrouter_api_key` are optional. When `openrouter_api_key` is omitted, the backend uses `OPENROUTER_API_KEY`. When neither is set, it falls back to OpenAI or Gemini and ignores `model`.

## Configuration reference

| Variable | Required | Used by |
| --- | --- | --- |
| `TAVILY_API_KEY` | No | Server search key. When set, the form can be submitted without a visitor key. |
| `OPENROUTER_API_KEY` | No* | All LLM steps via OpenRouter. Users can supply a key in Settings instead. |
| `OPENROUTER_MODEL` | No | Default model (`google/gemini-3.8-flash` if unset). With a custom base URL, use that endpoint's model id, for example `gpt-6-luna:free`. |
| `LLM_BASE_URL` | No | OpenAI-compatible API base. Defaults to OpenRouter (`https://openrouter.ai/api/v1`). Example: `https://api.experientiallabs.ai/v1`. |
| `OPENAI_API_KEY` | No* | Research and editing when no OpenRouter key is available. |
| `GEMINI_API_KEY` | No | Briefing synthesis when no OpenRouter key is available. |
| `MONGODB_URI` | No | Job and report persistence. |
| `MONGODB_DB` | No | MongoDB database name (`cheltope_research` if unset). |
| `CORS_ORIGINS` | No | Comma-separated browser origins. Unset allows `PUBLIC_APP_URL` only. Use `*` or `http://localhost:5174` for local Vite. |
| `RATE_LIMIT_PER_IP_HOUR` | No | Research jobs per IP per hour. Default `3`. |
| `RATE_LIMIT_GLOBAL_DAY` | No | Research jobs per day for the whole process. Default `40`. |
| `PUBLIC_APP_URL` | No | OpenRouter app URL. Default `https://research.cheltope.online`. |
| `SERVE_UI` | No | Serve `ui/dist` from the API when set to `1`. |
| `VITE_API_URL` | Yes for local dev | Frontend API origin. Empty in a same-origin production build. |
| `VITE_GOOGLE_MAPS_API_KEY` | No | Frontend location autocomplete. |

\* An LLM key is needed from somewhere: `OPENROUTER_API_KEY`, `OPENAI_API_KEY`, or an OpenRouter key entered in Settings.

## Tests

```bash
python -m unittest discover -s tests
```

The tests check template prompts, report headings, the disclaimer, PDF generation, and the `/templates` API. They do not call Tavily or an LLM.

## License

[Apache License 2.0](LICENSE). Attribution for the upstream project is in [NOTICE](NOTICE).
