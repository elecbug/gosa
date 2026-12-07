"""Account sessions and versioned, owner-scoped exam drafts."""

import hashlib
import ipaddress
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


def client_address():
    peer = request.remote_addr or "local"
    if current_app.config["CLOUD_RUN_PROXY"]:
        # Direct Cloud Run ingress appends the peer address after any client-supplied entries.
        forwarded = request.headers.get("X-Forwarded-For", "").rsplit(",", 1)[-1].strip()
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            pass
    return peer


def invite_attempt_state(count, locked_until, valid, now):
    if locked_until > now:
        return count, locked_until
    if valid:
        return 0, 0
    count = 1 if locked_until else count + 1
    return count, now + 60 if count >= 5 else 0


def session_response(secret, **body):
    response = jsonify(**body)
    response.set_cookie(COOKIE, secret, max_age=LIFETIME, httponly=True, samesite="Lax",
                        secure=current_app.config["COOKIE_SECURE"], path="/")
    return response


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
    address = client_address()
    expected_code = current_app.config["INVITE_CODE"]
    if action == "register" and expected_code:
        code = body.get("invite_code")
        valid = isinstance(code, str) and code.isascii() and secrets.compare_digest(code, expected_code)
        wait = storage.invite_attempt(digest("invite:" + address), valid, now)
        if wait:
            return jsonify(error=t("Too many incorrect invitation codes. Try registering again in {seconds} seconds.",
                                   seconds=wait)), 429, {"Retry-After": str(wait)}
        if not valid:
            abort(403, t("Enter a valid invitation code."))
    if storage.count_attempt(address, now) > 24:
        abort(429, t("Please try again later."))
    if action == "register":
        if not re.fullmatch(r"[\w.@+-]{2,60}", username) or len(password) < 8:
            abort(400, t("Use 2–60 letters or digits for your username and at least 8 characters for your password."))
        password_hash = generate_password_hash(password)
        account_id = storage.create_user(login, username, password_hash)
    else:
        row = storage.find_user(login)
        valid = check_password_hash(row["hash"] if row else current_app.config["DUMMY_HASH"], password)
        if not row or not valid:
            abort(401, t("Check your username or password."))
        account_id, username = row["id"], row["username"]
        password_hash = row["hash"]
    secret = secrets.token_urlsafe(32)
    language = storage.start_session(account_id, digest(secret), token, address, now, now + LIFETIME, password_hash)
    return session_response(secret, user=username, **language_settings(language))


@api.put("/account/password")
def change_password():
    account = user()
    body = request.get_json()
    current, new = body.get("current_password"), body.get("new_password")
    if not isinstance(new, str) or not 8 <= len(new) <= 256:
        abort(400, t("Use 8–256 characters for your new password."))
    now = int(time.time())
    if storage.count_attempt("password:" + str(account["id"]), now) > 24:
        abort(429, t("Please try again later."))
    row = storage.find_user(account["username"].casefold())
    if not isinstance(current, str) or not 1 <= len(current) <= 256 or not check_password_hash(row["hash"], current):
        abort(403, t("Check your current password."))
    secret = secrets.token_urlsafe(32)
    storage.change_password(account["id"], row["hash"], generate_password_hash(new),
                            digest(request.cookies[COOKIE]), digest(secret), now, now + LIFETIME)
    return session_response(secret, user=account["username"], **g.ui)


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
