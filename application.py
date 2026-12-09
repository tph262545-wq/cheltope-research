import asyncio
import json
import logging
import os
import time
import uuid
from datetime import datetime
from pathlib import Path

import httpx
import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.graph import Graph
from backend.llm import DEFAULT_OPENROUTER_MODEL, OPENROUTER_BASE_URL
from backend.rate_limit import client_ip, rate_limiter, server_has_llm, server_has_tavily
from backend.report_format import append_disclaimer
from backend.services.mongodb import MongoDBService
from backend.services.pdf_service import PDFService
from backend.classes.state import EventQueue, job_status
from backend.templates import UnknownReportTemplate, normalize_template_id, public_templates

# Load environment variables from .env file at startup
env_path = Path(__file__).parent / '.env'
if env_path.exists():
    load_dotenv(dotenv_path=env_path, override=True)

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)
console_handler = logging.StreamHandler()
logger.addHandler(console_handler)

def _public_app_origin() -> str:
    return (os.getenv("PUBLIC_APP_URL") or "https://research.cheltope.online").strip().rstrip("/")


def _parse_cors_origins() -> list[str]:
    """Browser origins allowed to call the API.

    Unset CORS_ORIGINS allows PUBLIC_APP_URL (the public demo). Set CORS_ORIGINS=*
    for local development, or a comma-separated list for extra origins.
    """
    raw = os.getenv("CORS_ORIGINS")
    if raw is None or raw.strip() == "":
        return [_public_app_origin()]
    if raw.strip() == "*":
        return ["*"]
    origins = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    return origins or [_public_app_origin()]


CORS_ORIGINS = _parse_cors_origins()
UI_DIST = Path(__file__).parent / "ui" / "dist"

app = FastAPI(title="Cheltope Company Research API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=CORS_ORIGINS != ["*"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)
pdf_service = PDFService({"pdf_output_dir": "pdfs"})

mongodb = None
if mongo_uri := os.getenv("MONGODB_URI"):
    try:
        mongodb = MongoDBService(mongo_uri)
        logger.info("MongoDB integration enabled")
    except Exception as e:
        logger.warning(f"Failed to initialize MongoDB: {e}. Continuing without persistence.")

class ResearchRequest(BaseModel):
    company: str
    company_url: str | None = None
    industry: str | None = None
    hq_location: str | None = None
    tavily_api_key: str | None = None
    openrouter_api_key: str | None = None
    model: str | None = None
    report_template: str | None = None

class PDFGenerationRequest(BaseModel):
    report_content: str
    company_name: str | None = None

def _serve_ui() -> bool:
    flag = os.getenv("SERVE_UI", "").strip().lower()
    return flag in {"1", "true", "yes"} and (UI_DIST / "index.html").is_file()

@app.options("/research")
async def preflight():
    return JSONResponse(content=None, status_code=200)

def _credential_status() -> dict:
    """Booleans only. Key values never leave the server."""
    return {
        "server_tavily": server_has_tavily(),
        "server_llm": server_has_llm(),
        "openrouter_configured": bool((os.getenv("OPENROUTER_API_KEY") or "").strip()),
        "openai_configured": bool((os.getenv("OPENAI_API_KEY") or "").strip()),
    }

@app.post("/research")
async def research(data: ResearchRequest, request: Request):
    try:
        try:
            template_id = normalize_template_id(data.report_template)
        except UnknownReportTemplate as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        tavily_key = (data.tavily_api_key or "").strip() or None
        openrouter_key = (data.openrouter_api_key or "").strip() or None
        if not tavily_key and not server_has_tavily():
            raise HTTPException(
                status_code=400,
                detail="Add a Tavily API key, or configure TAVILY_API_KEY on the server.",
            )
        if not openrouter_key and not server_has_llm():
            raise HTTPException(
                status_code=400,
                detail="Add an OpenRouter API key in Settings, or configure OPENROUTER_API_KEY or OPENAI_API_KEY on the server.",
            )
        data = data.model_copy(update={
            "tavily_api_key": tavily_key,
            "openrouter_api_key": openrouter_key,
        })

        allowed, limit_message = rate_limiter.allow(client_ip(request))
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": limit_message, "message": limit_message},
            )

        logger.info(f"Received {template_id} research request for {data.company}")
        job_id = str(uuid.uuid4())

        # Create the job before starting the background task. The SSE endpoint
        # begins polling immediately after this response; without this entry it
        # can time out while initial research work is still running.
        job_status[job_id].update({
            "status": "pending",
            "company": data.company,
            "report_template": template_id,
            "last_update": datetime.now().isoformat(),
        })
        asyncio.create_task(process_research(job_id, data, template_id))

        return JSONResponse(content={
            "status": "accepted",
            "job_id": job_id,
            "report_template": template_id,
            "message": "Research started. Connect to /research/{job_id}/stream for updates."
        })

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error initiating research: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

async def process_research(job_id: str, data: ResearchRequest, template_id: str):
    """Process research request asynchronously and store results"""
    try:
        if mongodb:
            mongodb.create_job(job_id, data.model_dump(exclude={"tavily_api_key", "openrouter_api_key"}))
        
        await asyncio.sleep(0.5)  # Brief delay
        
        logger.info(f"Starting research for {data.company}")

        graph = Graph(
            company=data.company,
            url=data.company_url,
            industry=data.industry,
            hq_location=data.hq_location,
            job_id=job_id,
            tavily_api_key=data.tavily_api_key,
            openrouter_api_key=data.openrouter_api_key,
            model=data.model,
            report_template=template_id,
        )

        final_state = {}
        
        # Stream through the graph and update progress
        async for state in graph.run(thread={}):
            final_state.update(state)
            node_name = list(state.keys())[0] if state else 'unknown'
            logger.debug(f"Node completed: {node_name}")
            
            # Update job status with current step
            job_status[job_id].update({
                "status": "processing",
                "current_step": node_name,
                "last_update": datetime.now().isoformat()
            })
        
        # Extract final report
        report_content = final_state.get('report') or (final_state.get('editor') or {}).get('report')
        
        if report_content:
            logger.info(f"Research completed. Report length: {len(report_content)}")
            
            job_status[job_id].update({
                "status": "completed",
                "report": report_content,
                "company": data.company,
                "last_update": datetime.now().isoformat()
            })
            
            if mongodb:
                mongodb.update_job(job_id=job_id, status="completed")
                mongodb.store_report(job_id=job_id, report_data={"report": report_content})
            
            logger.info(f"Research completed successfully for {data.company}")
        else:
            logger.error(f"Research completed without report. State keys: {list(final_state.keys())}")
            job_status[job_id].update({
                "status": "failed",
                "error": "No report generated",
                "last_update": datetime.now().isoformat()
            })

    except Exception as e:
        logger.error(f"Research failed: {str(e)}", exc_info=True)
        job_status[job_id].update({
            "status": "failed",
            "error": str(e),
            "last_update": datetime.now().isoformat()
        })
        
        if mongodb:
            mongodb.update_job(job_id=job_id, status="failed", error=str(e))

@app.get("/health")
async def health():
    return {
        "message": "Alive",
        "product": "Cheltope Company Research",
        **_credential_status(),
    }

@app.get("/")
async def ping():
    if _serve_ui():
        return FileResponse(UI_DIST / "index.html")
    return {"message": "Alive", "product": "Cheltope Company Research"}

@app.get("/templates")
async def list_templates():
    """Report templates the UI can offer. Prompts stay on the server."""
    return {"templates": public_templates()}

@app.get("/config")
async def get_config():
    """Report which LLM credentials the server already has, without exposing them."""
    return {
        **_credential_status(),
        "default_model": os.getenv("OPENROUTER_MODEL") or DEFAULT_OPENROUTER_MODEL,
    }

_models_cache: dict = {"fetched_at": 0.0, "models": []}
MODELS_CACHE_TTL = 3600

def _per_million(price: str | None) -> float | None:
    try:
        value = float(price)
    except (TypeError, ValueError):
        return None
    return round(value * 1_000_000, 4) if value >= 0 else None

@app.get("/models")
async def list_models():
    """List text-generation models available on OpenRouter (cached)."""
    if _models_cache["models"] and time.time() - _models_cache["fetched_at"] < MODELS_CACHE_TTL:
        return {"models": _models_cache["models"]}

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(f"{OPENROUTER_BASE_URL}/models")
            response.raise_for_status()
            raw_models = response.json().get("data", [])
    except Exception as e:
        logger.warning(f"Failed to fetch OpenRouter models: {e}")
        if _models_cache["models"]:
            return {"models": _models_cache["models"]}
        raise HTTPException(status_code=502, detail="Could not load models from OpenRouter")

    models = []
    for m in raw_models:
        model_id = m.get("id", "")
        output_modalities = (m.get("architecture") or {}).get("output_modalities") or ["text"]
        prompt_price = _per_million((m.get("pricing") or {}).get("prompt"))
        if model_id.endswith(":batch") or "text" not in output_modalities or prompt_price is None:
            continue
        name = m.get("name") or model_id
        models.append({
            "id": model_id,
            "name": name.split(": ", 1)[-1],
            "provider": model_id.lstrip("~").split("/", 1)[0],
            "context_length": m.get("context_length"),
            "prompt_price": prompt_price,
            "completion_price": _per_million((m.get("pricing") or {}).get("completion")),
            "created": m.get("created", 0),
        })
    models.sort(key=lambda model: model["created"], reverse=True)

    _models_cache.update(fetched_at=time.time(), models=models)
    return {"models": models}

@app.get("/research/pdf/{filename}")
async def get_pdf(filename: str):
    pdf_path = os.path.join("pdfs", filename)
    if not os.path.exists(pdf_path):
        raise HTTPException(status_code=404, detail="PDF not found")
    return FileResponse(pdf_path, media_type='application/pdf', filename=filename)

@app.get("/research/{job_id}")
async def get_research(job_id: str):
    if not mongodb:
        raise HTTPException(status_code=501, detail="Database persistence not configured")
    job = mongodb.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Research job not found")
    return job

@app.get("/research/{job_id}/stream")
async def stream_research(job_id: str):
    """Stream research progress via SSE"""
    async def event_generator():
        try:
            # Wait for job to exist
            for _ in range(50):
                if job_id in job_status:
                    break
                await asyncio.sleep(0.1)
            
            last_step = None
            
            # Stream status updates
            while job_id in job_status:
                result = job_status[job_id]
                status = result.get("status")
                current_step = result.get("current_step")
                events = result.get("events", [])
                
                # Send node progress updates when step changes
                if status == "processing" and current_step and current_step != last_step:
                    data = json.dumps({"type": "progress", "step": current_step})
                    yield f"data: {data}\n\n"
                    last_step = current_step
                
                # Send all queued events (FIFO - pop from start)
                while events:
                    event = events.pop(0)
                    data = json.dumps(event)
                    yield f"data: {data}\n\n"
                
                if status == "completed" and (report := result.get("report")):
                    data = json.dumps({"type": "complete", "report": report})
                    yield f"data: {data}\n\n"
                    break
                elif status == "failed":
                    data = json.dumps({"type": "error", "error": result.get("error", "Unknown error")})
                    yield f"data: {data}\n\n"
                    break
                
                # Wake immediately on new events; the timeout catches status changes
                if isinstance(events, EventQueue):
                    await events.wait(timeout=0.1)
                else:
                    await asyncio.sleep(0.1)
        except Exception as e:
            data = json.dumps({"type": "error", "error": str(e)})
            yield f"data: {data}\n\n"
    
    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.get("/research/{job_id}/report")
async def get_research_report(job_id: str):
    if not mongodb:
        if job_id in job_status:
            result = job_status[job_id]
            if report := result.get("report"):
                return {"report": report}
            # Job exists but report not ready yet
            return JSONResponse(
                status_code=202,
                content={"status": result.get("status", "pending"), "message": "Report not ready yet"}
            )
        raise HTTPException(status_code=404, detail="Job not found")
    
    report = mongodb.get_report(job_id)
    if not report:
        # Check if job exists
        if job := mongodb.get_job(job_id):
            return JSONResponse(
                status_code=202,
                content={"status": job.get("status", "pending"), "message": "Report not ready yet"}
            )
        raise HTTPException(status_code=404, detail="Job not found")
    return report

@app.post("/generate-pdf")
async def generate_pdf(data: PDFGenerationRequest):
    """Generate a PDF from markdown content and stream it to the client."""
    try:
        report_content = append_disclaimer(data.report_content)
        success, result = pdf_service.generate_pdf_stream(report_content, data.company_name)
        if success:
            pdf_buffer, filename = result
            return StreamingResponse(
                pdf_buffer,
                media_type='application/pdf',
                headers={
                    'Content-Disposition': f'attachment; filename="{filename}"'
                }
            )
        else:
            raise HTTPException(status_code=500, detail=result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if _serve_ui():
    app.mount("/", StaticFiles(directory=UI_DIST, html=True), name="ui")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
