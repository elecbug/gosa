"""Account sessions and versioned, owner-scoped exam drafts."""

import hashlib
import re
import secrets
import time

from flask import Blueprint, abort, current_app, g, jsonify, request
from werkzeug.exceptions import NotFound
from werkzeug.local import LocalProxy
from werkzeug.security import check_password_hash, generate_password_hash

from .i18n import GUEST_LANGUAGE_COOKIE, LANGUAGES, language_settings, t
from ..bank import ExamError
from ..style import resolve_style
from .workspace import project_data


api = Blueprint("account", __name__, url_prefix="/api")
COOKIE = "exam_session"
LIFETIME = 7 * 86400


storage = LocalProxy(lambda: current_app.extensions["gosa_store"])


def missing(kind):
    abort(404, t("Project not found." if kind == "projects" else "Style template not found."))


def stale(kind):
    abort(409, t("Another window changed this project. Export your draft and reopen the saved project."
                 if kind == "projects" else "Another window changed this template. Reopen the template list."))


def duplicate(kind):
    abort(409, t("That username is unavailable." if kind == "users" else
                 "That template name already exists. Use another name or update the existing template."))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def user(required=True):
    if "account" not in g:
        token = request.cookies.get(COOKIE)
        g.account = storage.session_user(digest(token), time.time()) if token else None
    row = g.account
    if row is None and required:
        abort(401, t("Sign in to continue."))
    return row


@api.get("/session")
def session_info():
    account = user(False)
    return jsonify(user=account["username"] if account else None, **g.ui)


@api.put("/preferences/language")
def save_language():
    body = request.get_json()
    preference = body.get("language")
    if "language" not in body or (preference is not None and preference not in LANGUAGES):
        abort(400, t("Choose a supported language."))
    account = user(False)
    response = jsonify(**language_settings(preference))
    if account:
        storage.set_language(account["id"], preference)
    elif preference is None:
        response.delete_cookie(GUEST_LANGUAGE_COOKIE, path="/")
    else:
        response.set_cookie(GUEST_LANGUAGE_COOKIE, preference, max_age=365 * 86400, httponly=True,
                            samesite="Lax", secure=current_app.config["COOKIE_SECURE"], path="/")
    return response


@api.post("/auth/<action>")
def auth(action):
    token = digest(request.cookies.get(COOKIE, ""))
    if action == "logout":
        storage.logout(token)
        response = jsonify(user=None, **language_settings(request.cookies.get(GUEST_LANGUAGE_COOKIE)))
        response.delete_cookie(COOKIE, path="/")
        return response
    if action not in ("login", "register"):
        abort(404)
    body = request.get_json()
    username, password = body.get("username"), body.get("password")
    if not isinstance(username, str) or not isinstance(password, str) or len(password) > 256:
        abort(400, t("Enter your username and password."))
    username = username.strip()
    login = username.casefold()
    now = int(time.time())
    address = request.remote_addr or "local"
    if storage.count_attempt(address, now) > 24:
        abort(429, t("Please try again later."))
    if action == "register":
        expected_code = current_app.config["INVITE_CODE"]
        if expected_code:
            code = body.get("invite_code")
            if not isinstance(code, str) or not code.isascii() or not secrets.compare_digest(code, expected_code):
                abort(403, t("Enter a valid invitation code."))
        if not re.fullmatch(r"[\w.@+-]{2,60}", username) or len(password) < 8:
            abort(400, t("Use 2–60 letters or digits for your username and at least 8 characters for your password."))
        account_id = storage.create_user(login, username, generate_password_hash(password))
    else:
        row = storage.find_user(login)
        valid = check_password_hash(row["hash"] if row else current_app.config["DUMMY_HASH"], password)
        if not row or not valid:
            abort(401, t("Check your username or password."))
        account_id, username = row["id"], row["username"]
    secret = secrets.token_urlsafe(32)
    language = storage.start_session(account_id, digest(secret), token, address, now, now + LIFETIME)
    response = jsonify(user=username, **language_settings(language))
    response.set_cookie(COOKIE, secret, max_age=LIFETIME, httponly=True, samesite="Lax",
                        secure=current_app.config["COOKIE_SECURE"], path="/")
    return response


@api.post("/projects/open")
@api.post("/projects/<project_id>/open")
def open_project(project_id=None):
    owner = user()["id"]
    for _ in range(3):
        target = project_id or storage.recent_project_id(owner)
        if target is None:
            return jsonify(None)
        try:
            saved = storage.get_item("projects", owner, target)
            storage.record_project_open(owner, target)
            return jsonify(saved)
        except NotFound:
            if project_id is not None:
                raise
            # The selected project was deleted while opening it. Try the next one.
    abort(503)


@api.route("/projects", methods=["GET", "POST"])
@api.route("/projects/<project_id>", methods=["GET", "PUT", "DELETE"])
def project(project_id=None):
    owner = user()["id"]
    if request.method == "GET":
        if project_id is not None:
            return jsonify(storage.get_item("projects", owner, project_id))
        rows = storage.list_items("projects", owner)
        for row in rows:
            row["title"] = (row["title"] or "").strip() or t("Untitled exam")
        return jsonify(projects=rows)
    payload = request.get_json()
    data = title = None
    if request.method != "DELETE":
        data = project_data(payload.get("project"))
        title = (data["metadata"].get("title") or "").strip()
    return write_item("projects", owner, project_id, title, data)


def write_item(kind, owner, item_id, name, data):
    if item_id is None:
        item_id = secrets.token_hex(12)
        storage.create_item(kind, owner, item_id, name, data)
        result = {"id": item_id, "revision": 1}
        if kind == "style_templates":
            result["name"] = name
        return jsonify(result), 201
    revision = request.get_json().get("revision")
    if type(revision) is not int:
        abort(400, t("A saved revision is required."))
    storage.change_item(kind, owner, item_id, revision, name, data)
    return jsonify(id=item_id, revision=revision + 1)


@api.route("/style-templates", methods=["GET", "POST"])
@api.route("/style-templates/<template_id>", methods=["GET", "PUT", "DELETE"])
def style_templates(template_id=None):
    owner = user()["id"]
    if request.method == "GET":
        if template_id is not None:
            return jsonify(storage.get_item("style_templates", owner, template_id))
        return jsonify(templates=storage.list_items("style_templates", owner))
    payload = request.get_json()
    name = style = None
    if template_id is None:
        name = payload.get("name")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            abort(400, t("Enter a template name between 1 and 80 characters."))
        name = name.strip()
    if request.method != "DELETE":
        style = payload.get("style")
        try:
            resolve_style(style, t("Style"))
        except ExamError as exc:
            abort(400, str(exc))
    return write_item("style_templates", owner, template_id, name, style)
