import json
import os
import re
import secrets
from functools import cache
from pathlib import Path

import typst
from flask import Flask, abort, g, jsonify, render_template, request
from werkzeug.exceptions import HTTPException
from werkzeug.security import generate_password_hash

from gosa import __version__
from gosa.style import DEFAULT_STYLE
from .i18n import GUEST_LANGUAGE_COOKIE, KOREAN, language_settings, t
from . import store
from .workspace import run_project


@cache
def print_fonts():
    return typst.Fonts().families()


def project_limit(name):
    value = os.environ.get(name, "0")
    if not value.isascii() or not value.isdecimal():
        raise ValueError(f"{name} must be a nonnegative integer")
    return int(value)


def create_app(config=None):
    app = Flask(__name__, static_url_path="/assets")
    on_cloud_run = bool(os.environ.get("K_SERVICE"))
    data_dir = Path(os.environ.get("GOSA_DATA_DIR") or os.environ.get("EXAM_DATA_DIR") or Path.home() / ".local/share/gosa")
    app.config.from_mapping(DATABASE=str(data_dir / "workspace.sqlite3"), MAX_CONTENT_LENGTH=24 * 1024**2,
                            DB_BACKEND=os.environ.get("GOSA_DB_BACKEND", "sqlite"),
                            CLOUD_RUN_PROXY=on_cloud_run,
                            CLOUD_PROJECT=os.environ.get("GOOGLE_CLOUD_PROJECT"),
                            FIRESTORE_DATABASE=os.environ.get("GOSA_FIRESTORE_DATABASE", "(default)"),
                            STORAGE_BUCKET=os.environ.get("GOSA_STORAGE_BUCKET"),
                            MAX_IMAGES_PER_PROJECT=project_limit("GOSA_MAX_IMAGES_PER_PROJECT"),
                            MAX_QUESTIONS_PER_PROJECT=project_limit("GOSA_MAX_QUESTIONS_PER_PROJECT"),
                            INVITE_CODE=os.environ.get("GOSA_INVITE_CODE", ""),
                            COOKIE_SECURE=os.environ.get("GOSA_COOKIE_SECURE", os.environ.get("EXAM_COOKIE_SECURE")) == "1",
                            DUMMY_HASH=generate_password_hash(os.urandom(24).hex()))
    app.config.update(config or {})
    if app.config["INVITE_CODE"] and not re.fullmatch(r"[A-Za-z0-9]{8}", app.config["INVITE_CODE"]):
        raise ValueError("GOSA_INVITE_CODE must be empty or exactly 8 ASCII letters or digits")
    if app.config["DB_BACKEND"] == "firestore":
        if not all(app.config[key] for key in ("CLOUD_PROJECT", "FIRESTORE_DATABASE", "STORAGE_BUCKET")):
            raise ValueError("Firestore requires GOOGLE_CLOUD_PROJECT, GOSA_FIRESTORE_DATABASE and GOSA_STORAGE_BUCKET")
        from .cloud_store import CloudStore
        app.extensions["gosa_store"] = CloudStore(app.config["CLOUD_PROJECT"], app.config["FIRESTORE_DATABASE"],
                                                  app.config["STORAGE_BUCKET"])
    elif app.config["DB_BACKEND"] == "sqlite" and not on_cloud_run:
        from . import sqlite_store
        app.teardown_appcontext(sqlite_store.close_db)
        sqlite_store.init_db(app)
        app.extensions["gosa_store"] = sqlite_store
    else:
        raise ValueError("Choose sqlite or firestore for GOSA_DB_BACKEND. Cloud Run requires firestore.")
    app.register_blueprint(store.api)

    @app.before_request
    def prepare_request():
        if request.endpoint in ("static", "health"):
            return
        account = store.user(False)
        g.ui = language_settings(account["language"] if account else request.cookies.get(GUEST_LANGUAGE_COOKIE))
        if request.endpoint not in (None, "index", "account.auth", "account.save_language"):
            store.user()
        if request.method in ("POST", "PUT", "DELETE"):
            if request.headers.get("X-Exam-Editor") != "1" or not request.is_json:
                abort(403, t("Send this request from the editor."))
            if not isinstance(request.get_json(), dict):
                abort(400, t("A JSON object is required."))

    @app.after_request
    def headers(response):
        if on_cloud_run and (response.content_length or 0) >= 32 * 1024**2:
            # Gunicorn streams HTTP/1.1 responses without Content-Length on Cloud Run.
            if response.is_sequence:
                body = response.get_data()
                chunk = 256 * 1024
                response.response = (body[i:i + chunk] for i in range(0, len(body), chunk))
            response.headers.pop("Content-Length")
            response.automatically_set_content_length = False
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        nonce = f" 'nonce-{g.style_nonce}'" if "style_nonce" in g else ""
        response.headers["Content-Security-Policy"] = (
            f"default-src 'self'; script-src 'self'; style-src 'self'{nonce}; img-src 'self' data: blob:; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=error.description), error.code

    @app.get("/")
    @app.get("/assets/index.html")
    def index():
        g.style_nonce = secrets.token_urlsafe(24)
        account = store.user(False)
        response = app.make_response(render_template(
            "index.html" if account else "auth.html", account=account, register="register" in request.args,
            invite_required=bool(app.config["INVITE_CODE"]), style_nonce=g.style_nonce, t=t,
            korean=KOREAN, version=__version__, **g.ui))
        response.vary.add("Cookie")
        response.vary.add("Accept-Language")
        response.cache_control.private = True
        response.cache_control.no_store = True
        return response

    @app.get("/health")
    def health():
        if app.config["DB_BACKEND"] == "firestore":
            app.extensions["gosa_store"].check_access()
        return jsonify(status="ok")

    @app.get("/api/start")
    def start():
        sample = json.loads(Path(__file__).with_name("starter.project.json").read_text(encoding="utf-8"))
        limit = app.config["MAX_QUESTIONS_PER_PROJECT"]
        if limit and len(sample["questions"]) > limit:
            sample["questions"] = sample["questions"][:limit]
            # Keep the starter's multiple-choice draw possible even with a small limit.
            choices = sum(bool(q.get("choices")) for q in sample["questions"])
            quota = sample["blueprint"]["quotas"][0]
            quota["count"] = min(quota["count"], choices)
        return jsonify(sample=sample, defaults=DEFAULT_STYLE, fonts=print_fonts(),
                       max_questions_per_project=limit,
                       max_images_per_project=app.config["MAX_IMAGES_PER_PROJECT"],
                       invite_required=bool(app.config["INVITE_CODE"]))

    @app.post("/api/render/<action>")
    def render(action):
        if action not in ("preview", "check", "download"):
            abort(404)
        return run_project(request.get_json(), action)

    return app
