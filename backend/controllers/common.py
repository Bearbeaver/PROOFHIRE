from __future__ import annotations

import json
import secrets

from flask import Blueprint, current_app, g, jsonify, redirect, request, send_file, url_for
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from ..access_control import require_auth
from ..assessments_bank import FIELDS, ROLE_GROUPS
from ..errors import ApiError

bp = Blueprint("common", __name__, url_prefix="/api")


def body() -> dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ApiError("INVALID_JSON", "Send a JSON object.", 400)
    return data


@bp.get("/meta")
def meta():
    cfg = current_app.extensions["proofhire"].config
    oauth = current_app.extensions["proofhire_oauth"]["enabled"]
    return jsonify({"fields": FIELDS, "role_groups": {k: v["roles"] for k, v in ROLE_GROUPS.items()}, "oauth": oauth, "max_upload_mb": cfg.max_upload_mb,
                    "evidence_types": ["GITHUB", "PORTFOLIO", "CERTIFICATE"]})


@bp.post("/auth/register")
def register():
    d = body()
    return jsonify(g.svc.auth.register(d.get("name"), d.get("email"), d.get("password"), d.get("role"), d.get("company"), d.get("field"))), 201


@bp.post("/auth/login")
def login():
    d = body()
    return jsonify(g.svc.auth.login(d.get("email"), d.get("password"), request.remote_addr or "?"))


@bp.get("/auth/oauth/<provider>")
def oauth_start(provider):
    """Begin a provider flow; OIDC state and nonce are stored in Flask's signed session."""
    settings = current_app.extensions["proofhire_oauth"]
    if provider not in ("google", "apple") or not settings["enabled"].get(provider):
        raise ApiError("OAUTH_UNAVAILABLE", "This sign-in provider is not configured.", 503)
    role = request.args.get("role", "").upper()
    mode = request.args.get("mode", "login")
    if role not in ("CANDIDATE", "RECRUITER") or mode not in ("login", "register"):
        raise ApiError("INVALID_OAUTH_REQUEST", "Choose a valid account type.", 400)
    field = request.args.get("field")
    if field and field not in FIELDS:
        raise ApiError("INVALID_FIELD", "Choose one of the listed fields.", 400)
    # Bind this role choice to a one-time random state, so two sign-in tabs cannot
    # overwrite one another's requested portal in the signed browser session.
    state = secrets.token_urlsafe(32)
    session_key = f"proofhire_oauth_{provider}_{state}"
    from flask import session
    session[session_key] = {"role": role, "mode": mode, "company": request.args.get("company", "")[:80], "field": field}
    callback = (current_app.config["PUBLIC_BASE_URL"] + url_for("common.oauth_callback", provider=provider)
                if current_app.config["PUBLIC_BASE_URL"] else url_for("common.oauth_callback", provider=provider, _external=True))
    kwargs = {"response_mode": "form_post"} if provider == "apple" else {}
    return settings["client"].create_client(provider).authorize_redirect(callback, state=state, **kwargs)


@bp.route("/auth/oauth/<provider>/callback", methods=["GET", "POST"])
def oauth_callback(provider):
    settings = current_app.extensions["proofhire_oauth"]
    from flask import session
    state = request.values.get("state", "")
    context = session.pop(f"proofhire_oauth_{provider}_{state}", None) if provider in ("google", "apple") and state else None
    if not context or not settings["enabled"].get(provider):
        return redirect("/#/")
    try:
        # Authlib validates the returned state, nonce, issuer, audience, expiry and ID-token signature.
        token = settings["client"].create_client(provider).authorize_access_token()
        profile = dict(token.get("userinfo") or {})
        if provider == "apple" and request.form.get("user"):
            apple_user = json.loads(request.form["user"])
            name = apple_user.get("name") or {}
            if isinstance(name, dict):
                profile["name"] = " ".join(part for part in (name.get("firstName"), name.get("lastName")) if part)
        identity = g.svc.auth.social_login(provider, profile, context["role"], context.get("company"), context.get("field"))
    except Exception as err:
        # Provider errors are deliberately reduced to a generic login redirect; raw
        # OAuth responses and token contents should never be reflected to the browser.
        current_app.logger.info("OIDC sign-in failed (%s)", err.__class__.__name__)
        return redirect("/#/login/" + context["role"].lower() + "?oauth_error=1")
    serializer = URLSafeTimedSerializer(current_app.extensions["proofhire"].config.secret, salt="proofhire-oauth-handoff")
    secure = current_app.config["SESSION_COOKIE_SECURE"]
    response = redirect("/#/oauth/complete")
    # Keep the application's own bearer token out of browser history and referrer headers.
    response.set_cookie("proofhire_oauth_handoff", serializer.dumps(identity), max_age=60, httponly=True,
                        secure=secure, samesite="None" if secure else "Lax", path="/api/auth/oauth/complete")
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@bp.post("/auth/oauth/complete")
def oauth_complete():
    cookie = request.cookies.get("proofhire_oauth_handoff")
    serializer = URLSafeTimedSerializer(current_app.extensions["proofhire"].config.secret, salt="proofhire-oauth-handoff")
    response = None
    try:
        identity = serializer.loads(cookie or "", max_age=60)
        response = jsonify(identity)
    except (BadSignature, SignatureExpired):
        response = jsonify({"error": {"code": "OAUTH_HANDOFF_EXPIRED", "message": "Please sign in again."}})
        response.status_code = 401
    response.delete_cookie("proofhire_oauth_handoff", path="/api/auth/oauth/complete",
                           secure=current_app.config["SESSION_COOKIE_SECURE"],
                           samesite="None" if current_app.config["SESSION_COOKIE_SECURE"] else "Lax")
    return response


@bp.get("/auth/me")
@require_auth()
def me():
    from ..services.auth import public_user
    return jsonify({"user": public_user(g.user)})


@bp.get("/notifications")
@require_auth()
def notifications():
    return jsonify(g.svc.notifications.list(g.user["id"]))


@bp.post("/notifications/read")
@require_auth()
def notifications_read():
    ids = request.get_json(silent=True, force=True) or {}
    g.svc.notifications.mark_read(g.user["id"], ids.get("ids") if isinstance(ids, dict) else None)
    return jsonify({"ok": True})


@bp.get("/jobs")
@require_auth()
def jobs():
    mine = request.args.get("mine") == "1" and g.user["role"] == "RECRUITER"
    return jsonify(g.svc.jobs.list(g.user, request.args.get("field") or None, request.args.get("q") or None, mine))


@bp.post("/jobs")
@require_auth("RECRUITER")
def create_job():
    return jsonify(g.svc.jobs.create(g.user["id"], body())), 201


@bp.get("/evidence/<eid>/file-url")
@require_auth()
def file_url(eid):
    return jsonify(g.svc.submissions.file_url(g.user, eid))


@bp.get("/files/<token>")
def serve_file(token):
    claims = current_app.extensions["proofhire"].tokens.verify(token, typ="file")
    data = g.svc.files.read(claims["ref"])
    resp = send_file(data, as_attachment=True, download_name=claims.get("name") or "certificate")
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Cache-Control"] = "private, no-store"
    return resp
