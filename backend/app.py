"""ProofHire web back end (Flask).  Run:  python -m backend.app   (serves API + web front end on :5000)."""
from __future__ import annotations

import logging
import os

from flask import Flask, g, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

from .config import Config
from .db import Database
from .errors import ApiError
from .events import EventBus
from .scoring.client import HttpProofScoreClient, MockProofScoreClient
from .scoring.queue import ScoringQueue
from .security import LoginThrottle, TokenService
from .services import AppContext, Services
from .services.notifications import register_handlers

log = logging.getLogger("proofhire")
STATIC = os.path.join(os.path.dirname(__file__), "static")

CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; script-src 'self'; "
       "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


def create_app(config: Config | None = None, scorer=None) -> Flask:
    cfg = (config or Config.from_env()).finalize()
    app = Flask(__name__, static_folder=STATIC, static_url_path="")
    app.secret_key = cfg.secret
    production = os.environ.get("PROOFHIRE_ENV", "development").lower() == "production"
    secure_cookies = production or os.environ.get("PROOFHIRE_COOKIE_SECURE", "0") == "1"
    # Apple returns its authorization response with a cross-site form POST. The
    # state cookie therefore needs SameSite=None and Secure on HTTPS deployments.
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="None" if secure_cookies else "Lax",
                      SESSION_COOKIE_SECURE=secure_cookies,
                      PERMANENT_SESSION_LIFETIME=600,
                      PUBLIC_BASE_URL=os.environ.get("PUBLIC_BASE_URL", "").rstrip("/"))
    app.config["MAX_CONTENT_LENGTH"] = (cfg.max_upload_mb * 6 + 1) * 1024 * 1024

    # Providers are registered only when their credentials exist. Authlib
    # handles OIDC state, nonce and signed ID-token validation for both services.
    from authlib.integrations.flask_client import OAuth
    oauth = OAuth(app)
    providers = {
        "google": ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "https://accounts.google.com/.well-known/openid-configuration", "openid email profile"),
        "apple": ("APPLE_CLIENT_ID", "APPLE_CLIENT_SECRET", "https://appleid.apple.com/.well-known/openid-configuration", "openid email name"),
    }
    enabled_oauth = {}
    for provider, (client_id_key, secret_key, metadata_url, scopes) in providers.items():
        client_id, client_secret = os.environ.get(client_id_key), os.environ.get(secret_key)
        enabled_oauth[provider] = bool(client_id and client_secret)
        if enabled_oauth[provider]:
            oauth.register(provider, client_id=client_id, client_secret=client_secret,
                           server_metadata_url=metadata_url, client_kwargs={"scope": scopes})
    app.extensions["proofhire_oauth"] = {"client": oauth, "enabled": enabled_oauth}

    db = Database(cfg.db_path, url=cfg.database_url)
    db.init_schema()
    events = EventBus()
    register_handlers(events)
    if scorer is None:
        scorer = MockProofScoreClient() if cfg.scorer == "mock" else HttpProofScoreClient(cfg.engine_url, cfg.engine_key, cfg.engine_timeout_s)
    ctx = AppContext(config=cfg, db=db, events=events, throttle=LoginThrottle(cfg.login_max_failures, cfg.login_window_s),
                     tokens=TokenService(cfg.secret, cfg.token_ttl_min, cfg.file_url_ttl_s), scorer=scorer)

    def handle_job(sid: str):
        with db.session(write=True) as s:
            Services(s, ctx).scoring.process(sid)

    ctx.queue = ScoringQueue(handle_job, start=cfg.start_worker)
    app.extensions["proofhire"] = ctx

    with db.session(write=True) as s:
        sv = Services(s, ctx)
        if sv.cfg_repo.get("MAX_RESUBMISSIONS") is None:
            sv.cfg_repo.set("MAX_RESUBMISSIONS", cfg.default_max_resubmissions)
    if cfg.start_worker:  # durability: re-enqueue everything that was waiting when the process stopped
        with db.session(write=False) as s:
            for r in Services(s, ctx).subs.pending():
                ctx.queue.enqueue(r["id"])

    # ------------------------------------------------------------------ request lifecycle
    @app.before_request
    def open_session():
        if request.path.startswith("/api/"):
            oauth_callback = request.path.startswith("/api/auth/oauth/") and request.path.endswith("/callback")
            g.session = db.session(write=request.method not in ("GET", "HEAD", "OPTIONS") or oauth_callback)
            g.svc = Services(g.session, ctx)

    @app.after_request
    def finish(resp):
        s = getattr(g, "session", None)
        if s is not None and not s.closed:
            try:
                s.commit() if resp.status_code < 400 else s.rollback()
            except Exception:
                log.exception("commit failed")
                s.rollback()
                return _json_error(ApiError("SERVER_ERROR", "Something went wrong. Please try again.", 500))
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault("Content-Security-Policy", CSP)
        if request.path.startswith("/api/"):
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    @app.teardown_request
    def cleanup(exc):
        s = getattr(g, "session", None)
        if s is not None and not s.closed:
            s.rollback()

    # ------------------------------------------------------------------ errors (one format)
    def _json_error(err: ApiError):
        resp = jsonify(err.to_dict())
        resp.status_code = err.status
        return resp

    @app.errorhandler(ApiError)
    def api_error(err):
        return _json_error(err)

    @app.errorhandler(HTTPException)
    def http_error(err):
        if request.path.startswith("/api/"):
            code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 413: "PAYLOAD_TOO_LARGE"}.get(err.code, "HTTP_ERROR")
            return _json_error(ApiError(code, err.description if err.code != 404 else "Not found.", err.code))
        return err

    @app.errorhandler(Exception)
    def crash(err):
        log.exception("unhandled error")
        return _json_error(ApiError("SERVER_ERROR", "Something went wrong. Please try again.", 500))

    # ------------------------------------------------------------------ routes
    from .controllers import admin, candidate, common, recruiter
    for mod in (common, candidate, recruiter, admin):
        app.register_blueprint(mod.bp)

    @app.get("/")
    def index():
        return send_from_directory(STATIC, "index.html")

    return app


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    app = create_app()
    port = int(os.environ.get("PORT", "5000"))
    print(f"ProofHire running on http://127.0.0.1:{port}")
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=port, threaded=True)


if __name__ == "__main__":
    main()
