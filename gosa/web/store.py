"""Account sessions and versioned, owner-scoped exam drafts."""

import hashlib
import json
import re
import secrets
import sqlite3
import time
from pathlib import Path

from flask import Blueprint, abort, current_app, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from .i18n import GUEST_LANGUAGE_COOKIE, KOREAN, LANGUAGES, language_settings, t
from ..bank import ExamError
from ..style import resolve_style
from .workspace import project_data


api = Blueprint("account", __name__, url_prefix="/api")
COOKIE = "exam_session"
LIFETIME = 7 * 86400


def db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"], timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


def init_db(app):
    path = Path(app.config["DATABASE"])
    path.parent.mkdir(parents=True, exist_ok=True)
    with app.app_context():
        db().executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, username TEXT NOT NULL, login TEXT NOT NULL UNIQUE, hash TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS language_preferences (
                user_id INTEGER PRIMARY KEY REFERENCES users(id), language TEXT NOT NULL CHECK(language IN ('en','ko'))
            );
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY, owner INTEGER NOT NULL REFERENCES users(id), title TEXT NOT NULL,
                body TEXT NOT NULL, revision INTEGER NOT NULL, updated INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS by_owner ON projects(owner, updated DESC);
            CREATE TABLE IF NOT EXISTS style_templates (
                id TEXT PRIMARY KEY, owner INTEGER NOT NULL REFERENCES users(id),
                name TEXT NOT NULL COLLATE NOCASE, style TEXT NOT NULL, revision INTEGER NOT NULL,
                UNIQUE(owner, name)
            );
            CREATE TABLE IF NOT EXISTS attempts (address TEXT PRIMARY KEY, count INTEGER NOT NULL, until INTEGER NOT NULL);
        """)


def close_db(_error):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def user(required=True):
    if "account" not in g:
        token = request.cookies.get(COOKIE)
        g.account = db().execute(
            "SELECT u.id,u.username,p.language FROM users u JOIN sessions s ON u.id=s.user_id "
            "LEFT JOIN language_preferences p ON p.user_id=u.id WHERE s.token=? AND s.expires>?",
            (digest(token), time.time()),
        ).fetchone() if token else None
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
        with db() as con:
            if preference is None:
                con.execute("DELETE FROM language_preferences WHERE user_id=?", (account["id"],))
            else:
                con.execute("INSERT INTO language_preferences VALUES(?,?) ON CONFLICT(user_id) "
                            "DO UPDATE SET language=excluded.language", (account["id"], preference))
    elif preference is None:
        response.delete_cookie(GUEST_LANGUAGE_COOKIE, path="/")
    else:
        response.set_cookie(GUEST_LANGUAGE_COOKIE, preference, max_age=365 * 86400, httponly=True,
                            samesite="Lax", secure=current_app.config["COOKIE_SECURE"], path="/")
    return response


@api.post("/auth/<action>")
def auth(action):
    con = db()
    token = digest(request.cookies.get(COOKIE, ""))
    if action == "logout":
        with con:
            con.execute("DELETE FROM sessions WHERE token=?", (token,))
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
    with con:
        con.execute("DELETE FROM attempts WHERE until<=?", (now,))
        con.execute("INSERT INTO attempts VALUES(?,1,?) ON CONFLICT(address) DO UPDATE SET count=count+1",
                    (address, now + 300))
        attempts = con.execute("SELECT count FROM attempts WHERE address=?", (address,)).fetchone()[0]
    if attempts > 24:
        abort(429, t("Please try again later."))
    if action == "register":
        expected_code = current_app.config["INVITE_CODE"]
        if expected_code:
            code = body.get("invite_code")
            if not isinstance(code, str) or not code.isascii() or not secrets.compare_digest(code, expected_code):
                abort(403, t("Enter a valid invitation code."))
        if not re.fullmatch(r"[\w.@+-]{2,60}", username) or len(password) < 8:
            abort(400, t("Use 2–60 letters or digits for your username and at least 8 characters for your password."))
        try:
            with con:
                account_id = con.execute("INSERT INTO users(username,login,hash) VALUES(?,?,?)",
                                         (username, login, generate_password_hash(password))).lastrowid
        except sqlite3.IntegrityError:
            abort(409, t("That username is unavailable."))
    else:
        row = con.execute("SELECT * FROM users WHERE login=?", (login,)).fetchone()
        valid = check_password_hash(row["hash"] if row else current_app.config["DUMMY_HASH"], password)
        if not row or not valid:
            abort(401, t("Check your username or password."))
        account_id, username = row["id"], row["username"]
    secret = secrets.token_urlsafe(32)
    with con:
        con.execute("DELETE FROM sessions WHERE expires<=? OR token=?", (now, token))
        con.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(secret), account_id, now + LIFETIME))
        con.execute("DELETE FROM attempts WHERE address=?", (address,))
    pref = con.execute("SELECT language FROM language_preferences WHERE user_id=?", (account_id,)).fetchone()
    response = jsonify(user=username, **language_settings(pref["language"] if pref else None))
    response.set_cookie(COOKIE, secret, max_age=LIFETIME, httponly=True, samesite="Lax",
                        secure=current_app.config["COOKIE_SECURE"], path="/")
    return response


@api.get("/projects")
def list_projects():
    owner = user()["id"]
    rows = db().execute("SELECT id, CASE WHEN title = ? THEN json_extract(body, '$.metadata.title') ELSE title END AS title, "
                        "revision,updated FROM projects WHERE owner=? ORDER BY updated DESC,id",
                        (KOREAN["Untitled exam"], owner))
    return jsonify(projects=[dict(row, title=(row["title"] or "").strip() or t("Untitled exam")) for row in rows])


@api.route("/projects", methods=["POST"])
@api.route("/projects/<project_id>", methods=["GET", "PUT", "DELETE"])
def project(project_id=None):
    owner = user()["id"]
    con = db()
    if request.method == "GET":
        row = con.execute("SELECT body,revision FROM projects WHERE id=? AND owner=?", (project_id, owner)).fetchone()
        if not row:
            abort(404, t("Project not found."))
        return jsonify(id=project_id, revision=row["revision"], project=json.loads(row["body"]))

    payload = request.get_json()
    if request.method != "DELETE":
        data = project_data(payload.get("project"))
        body = json.dumps(data, ensure_ascii=False, allow_nan=False)
        title = (data["metadata"].get("title") or "").strip()
    with con:
        if project_id is None:
            project_id = secrets.token_hex(12)
            con.execute("INSERT INTO projects VALUES(?,?,?,?,1,?)", (project_id, owner, title, body, time.time_ns()//1_000_000))
            return jsonify(id=project_id, revision=1), 201
        revision = payload.get("revision")
        if type(revision) is not int:
            abort(400, t("A saved revision is required."))
        if request.method == "DELETE":
            changed = con.execute("DELETE FROM projects WHERE id=? AND owner=? AND revision=?",
                                  (project_id, owner, revision))
        else:
            changed = con.execute("UPDATE projects SET title=?,body=?,updated=?,revision=revision+1 "
                                  "WHERE id=? AND owner=? AND revision=?",
                                  (title, body, time.time_ns()//1_000_000, project_id, owner, revision))
        if not changed.rowcount:
            if not con.execute("SELECT 1 FROM projects WHERE id=? AND owner=?", (project_id, owner)).fetchone():
                abort(404, t("Project not found."))
            abort(409, t("Another window changed this project. Export your draft and reopen the saved project."))
    return jsonify(id=project_id, revision=revision + 1)


def template_style(payload):
    style = payload.get("style")
    try:
        resolve_style(style, t("Style"))
    except ExamError as exc:
        abort(400, str(exc))
    return json.dumps(style, ensure_ascii=False, allow_nan=False)


@api.route("/style-templates", methods=["GET", "POST"])
def style_templates():
    owner = user()["id"]
    con = db()
    if request.method == "GET":
        rows = con.execute("SELECT id,name,revision FROM style_templates WHERE owner=? ORDER BY name", (owner,))
        return jsonify(templates=[dict(row) for row in rows])
    payload = request.get_json()
    name = payload.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
        abort(400, t("Enter a template name between 1 and 80 characters."))
    style = template_style(payload)
    template_id = secrets.token_hex(12)
    try:
        with con:
            con.execute("INSERT INTO style_templates(id,owner,name,style,revision) VALUES(?,?,?,?,1)",
                        (template_id, owner, name.strip(), style))
    except sqlite3.IntegrityError:
        abort(409, t("That template name already exists. Use another name or update the existing template."))
    return jsonify(id=template_id, name=name.strip(), revision=1), 201


@api.route("/style-templates/<template_id>", methods=["GET", "PUT", "DELETE"])
def style_template(template_id):
    owner = user()["id"]
    con = db()
    row = con.execute("SELECT name,style,revision FROM style_templates WHERE id=? AND owner=?",
                      (template_id, owner)).fetchone()
    if row is None:
        abort(404, t("Style template not found."))
    if request.method == "GET":
        return jsonify(id=template_id, name=row["name"], style=json.loads(row["style"]), revision=row["revision"])
    payload = request.get_json()
    revision = payload.get("revision")
    if type(revision) is not int:
        abort(400, t("A saved revision is required."))
    key = (template_id, owner, revision)
    with con:
        if request.method == "DELETE":
            result = con.execute("DELETE FROM style_templates WHERE id=? AND owner=? AND revision=?", key)
        else:
            result = con.execute("UPDATE style_templates SET style=?, revision=revision+1 "
                                 "WHERE id=? AND owner=? AND revision=?", (template_style(payload), *key))
        if not result.rowcount:
            abort(409, t("Another window changed this template. Reopen the template list."))
    return jsonify(id=template_id, revision=revision + 1)
