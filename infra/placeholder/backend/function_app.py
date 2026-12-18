"""Placeholder Function App used by CD until backend/function_app.py exists (IMPLEMENTATION_PLAN §0)."""

import json
import os

import azure.functions as func

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)


def _json(body: dict[str, object], status: int = 200) -> func.HttpResponse:
    return func.HttpResponse(json.dumps(body), status_code=status, mimetype="application/json")


@app.route(route="api/v1/health", methods=["GET"])
def health(req: func.HttpRequest) -> func.HttpResponse:
    return _json({"status": "ok", "version": os.environ.get("APP_VERSION", "0.0.0"), "commit": "placeholder"})


@app.route(route="api/v1/health/ready", methods=["GET"])
def health_ready(req: func.HttpRequest) -> func.HttpResponse:
    return _json({"status": "ok", "checks": {"placeholder": "ok"}})
