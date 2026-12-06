"""
EmbedTwin AI Web Dashboard

Minimal local dashboard for inspecting simulation and verification results.
Binds to 127.0.0.1 only. No public exposure.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pathlib import Path
import json
import os

from fastapi import FastAPI, Request, HTTPException
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

# Ensure templates and static directories exist
_BASE_DIR = Path(__file__).resolve().parent
_TEMPLATES_DIR = _BASE_DIR / "templates"
_STATIC_DIR = _BASE_DIR / "static"

# Create directories if they don't exist
_TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
_STATIC_DIR.mkdir(parents=True, exist_ok=True)
(_STATIC_DIR / "css").mkdir(parents=True, exist_ok=True)
(_STATIC_DIR / "js").mkdir(parents=True, exist_ok=True)

templates = Jinja2Templates(directory=str(_TEMPLATES_DIR))


def create_app() -> FastAPI:
    """Create the FastAPI application for the local dashboard."""
    app = FastAPI(
        title="EmbedTwin AI Dashboard",
        description="Local dashboard for inspecting simulation and verification results",
        version="1.0.0",
    )

    # Mount static files
    app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")

    # ------------------------------------------------------------------
    # Security: Bind to 127.0.0.1 only (enforced at uvicorn level)
    # No public exposure, no shell endpoints, no permissive CORS
    # ------------------------------------------------------------------

    @app.get("/", response_class=HTMLResponse)
    async def dashboard_overview(request: Request):
        """Overview page with summary statistics."""
        stats = _get_overview_stats()
        return templates.TemplateResponse("dashboard.html", {
            "request": request,
            "stats": stats,
        })

    @app.get("/model/{system_id}", response_class=HTMLResponse)
    async def model_detail(request: Request, system_id: str):
        """Model inspection page."""
        model_data = _load_model_data(system_id)
        if model_data is None:
            raise HTTPException(status_code=404, detail=f"Model '{system_id}' not found")
        return templates.TemplateResponse("model_detail.html", {
            "request": request,
            "system_id": system_id,
            "model": model_data,
        })

    @app.get("/simulation/{run_id}", response_class=HTMLResponse)
    async def simulation_detail(request: Request, run_id: str):
        """Simulation inspection page."""
        sim_data = _load_simulation_data(run_id)
        if sim_data is None:
            raise HTTPException(status_code=404, detail=f"Simulation '{run_id}' not found")
        return templates.TemplateResponse("simulation_detail.html", {
            "request": request,
            "run_id": run_id,
            "simulation": sim_data,
        })

    @app.get("/verification/{run_id}", response_class=HTMLResponse)
    async def verification_detail(request: Request, run_id: str):
        """Verification inspection page."""
        verif_data = _load_verification_data(run_id)
        if verif_data is None:
            raise HTTPException(status_code=404, detail=f"Verification '{run_id}' not found")
        return templates.TemplateResponse("verification_detail.html", {
            "request": request,
            "run_id": run_id,
            "verification": verif_data,
        })

    @app.get("/release/{release_id}", response_class=HTMLResponse)
    async def release_detail(request: Request, release_id: str):
        """Release inspection page."""
        release_data = _load_release_data(release_id)
        if release_data is None:
            raise HTTPException(status_code=404, detail=f"Release '{release_id}' not found")
        return templates.TemplateResponse("release_detail.html", {
            "request": request,
            "release_id": release_id,
            "release": release_data,
        })

    @app.get("/api/stats")
    async def api_stats():
        """API endpoint for overview statistics."""
        return _get_overview_stats()

    @app.get("/api/models")
    async def api_models():
        """API endpoint for listing models."""
        return _list_models()

    @app.get("/api/runs")
    async def api_runs():
        """API endpoint for listing simulation runs."""
        return _list_simulation_runs()

    # Security: No approval endpoints, no shell endpoints, no arbitrary file access
    # All paths are restricted to the artifacts directory

    return app


# ------------------------------------------------------------------
# Data Services
# ------------------------------------------------------------------

ARTIFACTS_DIR = Path("artifacts")


def _get_overview_stats() -> Dict[str, Any]:
    """Get overview statistics for the dashboard."""
    stats = {
        "models": 0,
        "approved_models": 0,
        "simulation_runs": 0,
        "verification_runs": 0,
        "failed_verifications": 0,
        "approved_releases": 0,
        "recent_activity": [],
    }

    # Count models
    models_dir = ARTIFACTS_DIR / "models"
    if models_dir.exists():
        stats["models"] = len([d for d in models_dir.iterdir() if d.is_dir()])

    # Count simulation runs
    sim_dir = ARTIFACTS_DIR / "simulation_runs"
    if sim_dir.exists():
        stats["simulation_runs"] = len([d for d in sim_dir.iterdir() if d.is_dir()])

    # Count verification runs
    verif_dir = ARTIFACTS_DIR / "verification_runs"
    if verif_dir.exists():
        stats["verification_runs"] = len([d for d in verif_dir.iterdir() if d.is_dir()])

    # Count releases
    releases_dir = ARTIFACTS_DIR / "releases"
    if releases_dir.exists():
        for d in releases_dir.iterdir():
            if d.is_dir():
                manifest_path = d / "release_manifest.json"
                if manifest_path.exists():
                    try:
                        import json
                        with open(manifest_path, "r") as f:
                            manifest = json.load(f)
                        if manifest.get("status") == "RELEASED":
                            stats["approved_releases"] += 1
                    except Exception:
                        pass

    return stats


def _list_models() -> List[Dict[str, Any]]:
    """List available models."""
    models = []
    models_dir = ARTIFACTS_DIR / "models"
    if models_dir.exists():
        for d in models_dir.iterdir():
            if d.is_dir():
                models.append({"system_id": d.name})
    return models


def _list_simulation_runs() -> List[Dict[str, Any]]:
    """List simulation runs."""
    runs = []
    sim_dir = ARTIFACTS_DIR / "simulation_runs"
    if sim_dir.exists():
        for d in sim_dir.iterdir():
            if d.is_dir():
                manifest_path = d / "manifest.json"
                if manifest_path.exists():
                    try:
                        import json
                        with open(manifest_path, "r") as f:
                            manifest = json.load(f)
                        runs.append({
                            "run_id": manifest.get("manifest_id", d.name),
                            "model_id": manifest.get("model_id", "unknown"),
                            "status": "completed",
                        })
                    except Exception:
                        pass
    return runs


def _load_model_data(system_id: str) -> Optional[Dict[str, Any]]:
    """Load model data from artifacts."""
    model_path = ARTIFACTS_DIR / "models" / system_id / "model.json"
    if model_path.exists():
        try:
            with open(model_path, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return None


def _load_simulation_data(run_id: str) -> Optional[Dict[str, Any]]:
    """Load simulation data from artifacts."""
    sim_path = ARTIFACTS_DIR / "simulation_runs" / run_id / "manifest.json"
    if sim_path.exists():
        try:
            with open(sim_path, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return None


def _load_verification_data(run_id: str) -> Optional[Dict[str, Any]]:
    """Load verification data from artifacts."""
    verif_path = ARTIFACTS_DIR / "verification_runs" / run_id / "verification_report.json"
    if verif_path.exists():
        try:
            with open(verif_path, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return None


def _load_release_data(release_id: str) -> Optional[Dict[str, Any]]:
    """Load release data from artifacts."""
    manifest_path = ARTIFACTS_DIR / "releases" / release_id / "release_manifest.json"
    if manifest_path.exists():
        try:
            with open(manifest_path, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return None