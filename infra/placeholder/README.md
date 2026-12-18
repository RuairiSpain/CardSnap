# Placeholder artifacts

IMPLEMENTATION_PLAN §0: OPS doesn't wait for BE/FE. Until `backend/function_app.py` and `frontend/package.json`
exist, `cd.yml` packages these instead so infrastructure, deployment and smoke tests can be exercised end to end.

- `backend/`: a minimal Python v2 Functions app serving `GET /api/v1/health` and `GET /api/v1/health/ready`
  (`routePrefix` is empty, as in the real app).
- `frontend/`: a static page; CD adds `config.json` exactly as for the real SPA.

They're never used once the real projects exist.
