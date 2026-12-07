"""SQLite storage for local and Compose deployments."""

import json
import sqlite3
import time
from pathlib import Path

from flask import abort, current_app, g

from .i18n import KOREAN, t
from .store import duplicate, invite_attempt_state, missing, stale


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
            CREATE TABLE IF NOT EXISTS project_visits (
                project_id TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE, opened INTEGER NOT NULL
            );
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


def session_user(token, now):
    return db().execute(
        "SELECT u.id,u.username,p.language FROM users u JOIN sessions s ON u.id=s.user_id "
        "LEFT JOIN language_preferences p ON p.user_id=u.id WHERE s.token=? AND s.expires>?",
        (token, now)).fetchone()


def set_language(owner, language):
    with db() as con:
        if language is None:
            con.execute("DELETE FROM language_preferences WHERE user_id=?", (owner,))
        else:
            con.execute("INSERT INTO language_preferences VALUES(?,?) ON CONFLICT(user_id) "
                        "DO UPDATE SET language=excluded.language", (owner, language))


def logout(token):
    with db() as con:
        con.execute("DELETE FROM sessions WHERE token=?", (token,))


def count_attempt(address, now):
    with db() as con:
        con.execute("DELETE FROM attempts WHERE until>0 AND until<=?", (now,))
        con.execute("INSERT INTO attempts VALUES(?,1,?) ON CONFLICT(address) DO UPDATE SET count=count+1",
                    (address, now + 300))
        return con.execute("SELECT count FROM attempts WHERE address=?", (address,)).fetchone()[0]


def invite_attempt(key, valid, now):
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute("SELECT count,until FROM attempts WHERE address=?", (key,)).fetchone()
        previous = tuple(row) if row else (0, 0)
        count, until = invite_attempt_state(*previous, valid, now)
        if (count, until) != previous:
            if count:
                con.execute("INSERT OR REPLACE INTO attempts(address,count,until) VALUES(?,?,?)", (key, count, until))
            else:
                con.execute("DELETE FROM attempts WHERE address=?", (key,))
        return max(0, until - now)


def create_user(login, username, password_hash):
    try:
        with db() as con:
            return con.execute("INSERT INTO users(username,login,hash) VALUES(?,?,?)",
                               (username, login, password_hash)).lastrowid
    except sqlite3.IntegrityError:
        duplicate("users")


def find_user(login):
    return db().execute("SELECT * FROM users WHERE login=?", (login,)).fetchone()


def start_session(owner, token, previous, address, now, expires, password_hash):
    with db() as con:
        con.execute("DELETE FROM sessions WHERE expires<=? OR token=?", (now, previous))
        if not con.execute("SELECT 1 FROM users WHERE id=? AND hash=?", (owner, password_hash)).fetchone():
            abort(401, t("Check your username or password."))
        con.execute("INSERT INTO sessions VALUES(?,?,?)", (token, owner, expires))
        con.execute("DELETE FROM attempts WHERE address=?", (address,))
        pref = con.execute("SELECT language FROM language_preferences WHERE user_id=?", (owner,)).fetchone()
        return pref["language"] if pref else None


def change_password(owner, previous_hash, new_hash, previous_token, token, now, expires):
    with db() as con:
        changed = con.execute("UPDATE users SET hash=? WHERE id=? AND hash=? AND EXISTS "
                              "(SELECT 1 FROM sessions WHERE user_id=? AND token=? AND expires>?)",
                              (new_hash, owner, previous_hash, owner, previous_token, now))
        if not changed.rowcount:
            abort(401, t("Sign in to continue."))
        con.execute("DELETE FROM sessions WHERE user_id=?", (owner,))
        con.execute("INSERT INTO sessions(token,user_id,expires) VALUES(?,?,?)", (token, owner, expires))


def recent_project_id(owner):
    row = db().execute("SELECT p.id FROM projects p LEFT JOIN project_visits v ON v.project_id=p.id "
                       "WHERE p.owner=? ORDER BY v.opened DESC,p.updated DESC,p.id LIMIT 1", (owner,)).fetchone()
    return row["id"] if row else None


def record_project_open(owner, project_id):
    with db() as con:
        result = con.execute("INSERT INTO project_visits(project_id,opened) SELECT id,? FROM projects "
                             "WHERE owner=? AND id=? ON CONFLICT(project_id) DO UPDATE SET opened=excluded.opened",
                             (time.time_ns(), owner, project_id))
        if not result.rowcount:
            missing("projects")


def list_items(kind, owner):
    if kind == "projects":
        rows = db().execute("SELECT id, CASE WHEN title=? THEN json_extract(body, '$.metadata.title') "
                            "ELSE title END AS title, revision,updated FROM projects WHERE owner=? ORDER BY updated DESC,id",
                            (KOREAN["Untitled exam"], owner))
    else:
        rows = db().execute("SELECT id,name,revision FROM style_templates WHERE owner=? ORDER BY name", (owner,))
    return [dict(row) for row in rows]


def get_item(kind, owner, item_id):
    if kind == "projects":
        row = db().execute("SELECT id,revision,body FROM projects WHERE owner=? AND id=?", (owner, item_id)).fetchone()
        if row:
            return dict(id=item_id, revision=row["revision"], project=json.loads(row["body"]))
    else:
        row = db().execute("SELECT name,revision,style FROM style_templates WHERE owner=? AND id=?",
                           (owner, item_id)).fetchone()
        if row:
            return dict(id=item_id, revision=row["revision"], name=row["name"], style=json.loads(row["style"]))
    missing(kind)


def create_item(kind, owner, item_id, name, data):
    body = json.dumps(data, ensure_ascii=False, allow_nan=False)
    with db() as con:
        if kind == "projects":
            con.execute("INSERT INTO projects VALUES(?,?,?,?,1,?)", (item_id, owner, name, body, time.time_ns()//1_000_000))
            con.execute("INSERT INTO project_visits(project_id,opened) VALUES(?,?)", (item_id, time.time_ns()))
        else:
            try:
                con.execute("INSERT INTO style_templates(id,owner,name,style,revision) VALUES(?,?,?,?,1)",
                            (item_id, owner, name, body))
            except sqlite3.IntegrityError:
                duplicate(kind)


def change_item(kind, owner, item_id, revision, name, data):
    # kind is supplied by the route, never by the caller.
    key = (item_id, owner, revision)
    with db() as con:
        if data is None:
            result = con.execute(f"DELETE FROM {kind} WHERE id=? AND owner=? AND revision=?", key)
        else:
            body = json.dumps(data, ensure_ascii=False, allow_nan=False)
            if kind == "projects":
                result = con.execute("UPDATE projects SET title=?,body=?,updated=?,revision=revision+1 "
                                     "WHERE id=? AND owner=? AND revision=?", (name, body, time.time_ns()//1_000_000, *key))
            else:
                result = con.execute("UPDATE style_templates SET style=?,revision=revision+1 "
                                     "WHERE id=? AND owner=? AND revision=?", (body, *key))
        if not result.rowcount:
            if not con.execute(f"SELECT 1 FROM {kind} WHERE id=? AND owner=?", (item_id, owner)).fetchone():
                missing(kind)
            stale(kind)
