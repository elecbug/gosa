"""Firestore holds owner-scoped metadata. Immutable JSON bodies live in a private GCS bucket."""

import json
import logging
import re
import secrets
import time
from datetime import datetime, timezone

from flask import abort
from google.api_core.exceptions import AlreadyExists, GoogleAPICallError, NotFound, RetryError
from google.cloud import firestore, storage
from werkzeug.exceptions import HTTPException
from werkzeug.exceptions import NotFound as ItemNotFound

from .i18n import t
from .store import digest, duplicate, invite_attempt_state, missing, stale


def nocase(name):
    # Match SQLite's built-in NOCASE collation for template names.
    return name.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"))


class CloudStore:
    def __init__(self, project, database, bucket):
        self.db = firestore.Client(project=project, database=database)
        self.bucket = storage.Client(project=project).bucket(bucket)
        self.prefix = f"gosa/{database}"
        self.users = self.db.collection("gosa_users")
        self.sessions = self.db.collection("gosa_sessions")
        self.attempts = self.db.collection("gosa_attempts")

    def check_access(self):
        try:
            self.users.document("readiness").get(timeout=3, retry=None)
            next(iter(self.bucket.list_blobs(prefix=self.prefix + "/", max_results=1,
                                             fields="items(name)", timeout=3, retry=None)), None)
        except GoogleAPICallError:
            logging.getLogger(__name__).exception("Cloud storage readiness check failed")
            abort(503)

    def session_user(self, token, now):
        session = self.sessions.document(token).get().to_dict()
        if session and session["expires_at"].timestamp() > now:
            account = self.users.document(session["owner"]).get().to_dict()
            if account and session.get("version", 0) == account.get("session_version", 0):
                return {"id": session["owner"], "username": account["username"], "language": account["language"]}
        return None

    def set_language(self, owner, language):
        self.users.document(owner).update({"language": language})

    def logout(self, token):
        self.sessions.document(token).delete()

    def count_attempt(self, address, now):
        ref = self.attempts.document(digest(address))

        @firestore.transactional
        def increment(tx):
            row = ref.get(transaction=tx).to_dict()
            if not row or row["expires_at"].timestamp() <= now:
                row = {"count": 0, "expires_at": datetime.fromtimestamp(now + 300, timezone.utc)}
            row["count"] += 1
            tx.set(ref, row)
            return row["count"]

        return increment(self.db.transaction())

    def invite_attempt(self, key, valid, now):
        ref = self.attempts.document(key)

        @firestore.transactional
        def record(tx):
            row = ref.get(transaction=tx).to_dict() or {}
            expiry = row.get("expires_at")
            previous = (row.get("count", 0), int(expiry.timestamp()) if expiry else 0)
            count, until = invite_attempt_state(*previous, valid, now)
            if (count, until) != previous:
                if count:
                    data = {"count": count}
                    if until:
                        data["expires_at"] = datetime.fromtimestamp(until, timezone.utc)
                    tx.set(ref, data)
                else:
                    tx.delete(ref)
            return max(0, until - now)

        return record(self.db.transaction())

    def create_user(self, login, username, password_hash):
        ref = self.users.document(digest(login))
        try:
            ref.create({"username": username, "hash": password_hash, "language": None})
        except AlreadyExists:
            duplicate("users")
        return ref.id

    def find_user(self, login):
        ref = self.users.document(digest(login))
        data = ref.get().to_dict()
        return dict(data, id=ref.id) if data else None

    def start_session(self, owner, token, previous, address, now, expires, password_hash):
        @firestore.transactional
        def start(tx):
            account = self.users.document(owner).get(transaction=tx).to_dict()
            if not account or account["hash"] != password_hash:
                abort(401, t("Check your username or password."))
            tx.delete(self.sessions.document(previous))
            tx.create(self.sessions.document(token), {"owner": owner, "version": account.get("session_version", 0),
                                                     "expires_at": datetime.fromtimestamp(expires, timezone.utc)})
            tx.delete(self.attempts.document(digest(address)))
            return account["language"]

        return start(self.db.transaction())

    def change_password(self, owner, previous_hash, new_hash, previous_token, token, now, expires):
        account_ref = self.users.document(owner)
        old_session = self.sessions.document(previous_token)

        @firestore.transactional
        def change(tx):
            account = account_ref.get(transaction=tx).to_dict()
            session = old_session.get(transaction=tx).to_dict()
            version = account.get("session_version", 0)
            if (account["hash"] != previous_hash or not session or session["owner"] != owner
                    or session.get("version", 0) != version or session["expires_at"].timestamp() <= now):
                abort(401, t("Sign in to continue."))
            tx.update(account_ref, {"hash": new_hash, "session_version": version + 1})
            tx.delete(old_session)
            tx.create(self.sessions.document(token), {"owner": owner, "version": version + 1,
                                                     "expires_at": datetime.fromtimestamp(expires, timezone.utc)})

        change(self.db.transaction())

    def recent_project_id(self, owner):
        projects = self.users.document(owner).collection("projects")
        # Firestore excludes documents missing the ordered field. Older projects have only updated.
        for field in ("opened", "updated"):
            query = projects.order_by(field, direction=firestore.Query.DESCENDING).limit(1).select([])
            doc = next(query.stream(), None)
            if doc is not None:
                return doc.id
        return None

    def record_project_open(self, owner, project_id):
        try:
            self.item_ref("projects", owner, project_id).update({"opened": firestore.SERVER_TIMESTAMP})
        except NotFound:
            missing("projects")

    def list_items(self, kind, owner):
        keys = ("title", "updated", "revision") if kind == "projects" else ("name", "revision")
        docs = self.users.document(owner).collection(kind).select(keys).stream()
        rows = [dict(doc.to_dict(), id=doc.id) for doc in docs]
        if kind == "projects":
            result = []
            for row in rows:
                if row["title"] is None:
                    # Unusually long titles stay in the object to keep the Firestore document bounded.
                    try:
                        row["title"] = self.get_item(kind, owner, row["id"])["project"]["metadata"]["title"].strip()
                    except ItemNotFound:
                        continue
                result.append(row)
            return sorted(result, key=lambda r: (-r["updated"], r["id"]))
        return sorted(rows, key=lambda r: nocase(r["name"]))

    def item_ref(self, kind, owner, item_id):
        if not re.fullmatch("[0-9a-f]{24}", item_id):
            missing(kind)
        return self.users.document(owner).collection(kind).document(item_id)

    def get_item(self, kind, owner, item_id):
        ref = self.item_ref(kind, owner, item_id)
        if kind == "style_templates":
            row = ref.get().to_dict()
            if row is None:
                missing(kind)
            return dict(id=item_id, revision=row["revision"], name=row["name"], style=json.loads(row["style"]))
        # A concurrent save can retire the object between reading metadata and downloading it.
        for _ in range(3):
            row = ref.get().to_dict()
            if row is None:
                missing(kind)
            try:
                data = json.loads(self.bucket.blob(row["blob"]).download_as_bytes())
            except NotFound:
                continue
            return dict(id=item_id, revision=row["revision"], project=data)
        abort(503)

    def upload(self, ref, data):
        blob = self.bucket.blob(f"{self.prefix}/{ref.path}/{secrets.token_hex(16)}.json")
        body = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        blob.upload_from_string(body, content_type="application/json", if_generation_match=0)
        return blob.name

    def retire(self, path):
        try:
            self.bucket.blob(path).delete()
        except NotFound:
            pass
        except (GoogleAPICallError, RetryError):
            logging.getLogger(__name__).exception("Could not retire a superseded GOSA object: %s", path)

    def name_ref(self, owner, name):
        return self.users.document(owner).collection("template_names").document(digest(nocase(name)))

    def create_item(self, kind, owner, item_id, name, data):
        ref = self.item_ref(kind, owner, item_id)
        row = {"revision": 1}
        batch = self.db.batch()
        if kind == "projects":
            row.update(title=name if len(name) <= 1500 else None, updated=time.time_ns() // 1_000_000,
                       opened=firestore.SERVER_TIMESTAMP,
                       blob=self.upload(ref, data))
        else:
            row.update(name=name, style=json.dumps(data, ensure_ascii=False, allow_nan=False))
            batch.create(self.name_ref(owner, name), {"id": item_id})
        batch.create(ref, row)
        try:
            batch.commit()
        except AlreadyExists:
            # A retry following an ambiguous commit can find our own object already published.
            committed = ref.get().to_dict()
            if committed == row or (kind == "projects" and committed and committed["blob"] == row["blob"]):
                return
            if kind == "style_templates":
                duplicate(kind)
            self.retire(row["blob"])
            raise

    def change_item(self, kind, owner, item_id, revision, name, data):
        ref = self.item_ref(kind, owner, item_id)

        def checked(snapshot):
            row = snapshot.to_dict()
            if row is None:
                missing(kind)
            if row["revision"] != revision:
                stale(kind)
            return row

        path = None
        if kind == "projects" and data is not None:
            checked(ref.get())
            path = self.upload(ref, data)

        @firestore.transactional
        def publish(tx):
            row = checked(ref.get(transaction=tx))
            if data is None:
                tx.delete(ref)
                if kind == "style_templates":
                    tx.delete(self.name_ref(owner, row["name"]))
            else:
                updates = {"revision": revision + 1}
                if kind == "projects":
                    updates.update(title=name if len(name) <= 1500 else None, updated=time.time_ns() // 1_000_000,
                                   blob=path)
                else:
                    updates["style"] = json.dumps(data, ensure_ascii=False, allow_nan=False)
                tx.update(ref, updates)
            return row.get("blob")

        try:
            previous = publish(self.db.transaction())
        except HTTPException:
            if path:
                current = ref.get().to_dict()
                if current and current["blob"] == path:
                    return
                self.retire(path)
            raise
        # On an unknown commit outcome leave both objects intact for recovery.
        if previous:
            self.retire(previous)
