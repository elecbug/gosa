import base64
import io
import json
import os
import tempfile
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch


@unittest.skipUnless(find_spec("flask"), "install the web extra to run HTTP integration tests")
class WebTests(unittest.TestCase):
    def setUp(self):
        from gosa.web.app import create_app
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.config = {"DATABASE": str(Path(directory.name) / "accounts.db"), "TESTING": True, "INVITE_CODE": ""}
        self.app = create_app(self.config)
        self.client = self.app.test_client()
        sample_path = Path(__file__).resolve().parents[1] / "gosa/web/starter.project.json"
        self.sample = json.loads(sample_path.read_text(encoding="utf-8"))
        self.headers = {"X-Exam-Editor": "1"}

    def post(self, path, body, client=None):
        return (client or self.client).post("/api/" + path, json=body, headers=self.headers)

    def register(self, name, client=None):
        response = self.post("auth/register", {"username": name, "password": "example-test-pass"}, client)
        self.assertEqual(response.status_code, 200)
        cookie = response.headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Lax", cookie)

    def test_invite_required_only_for_registration(self):
        from gosa.web.app import create_app

        credentials = {"username": "NewWriter", "password": "example-test-pass"}
        code = "Ab0XYz19"
        with patch.dict(os.environ, {"GOSA_INVITE_CODE": code}):
            gated = create_app({"DATABASE": self.config["DATABASE"]}).test_client()
        public = gated.get("/?register")
        self.assertIn(b'name="invite_code"', public.data)
        self.assertNotIn(code.encode(), public.data)
        self.assertNotIn(code.encode(), gated.get("/").data)
        for index, extra in enumerate(({}, {"invite_code": ""}, {"invite_code": code.swapcase()},
                                       {"invite_code": 12345678}, {"invite_code": "가입코드"}), start=1):
            with self.subTest(extra=extra):
                gated.environ_base["REMOTE_ADDR"] = f"192.0.2.{index}"
                rejected = self.post("auth/register", {**credentials, **extra}, gated)
                self.assertEqual(rejected.status_code, 403)
                self.assertIsNone(gated.get_cookie("exam_session"))
        self.assertEqual(self.post("auth/register", {**credentials, "invite_code": code}, gated).status_code, 200)
        self.post("auth/logout", {}, gated)
        self.assertEqual(self.post("auth/login", credentials, gated).status_code, 200)
        self.assertNotIn(b'name="invite_code"', self.client.get("/?register").data)
        self.register("OpenRegistration")

    def test_invite_lock_follows_ip_until_sixty_seconds_after_fifth_failure(self):
        import time

        self.register("ExistingWriter")
        self.app.config["INVITE_CODE"] = "Ab0XYz19"
        password = "example-test-pass"
        credentials = {"username": "NewWriter", "password": password, "invite_code": "Ab0XYz19"}
        start = int(time.time())
        with patch("gosa.web.store.time") as clock:
            for i in range(5):
                clock.time.return_value = start + i * 10
                browser = self.app.test_client()
                rejected = self.post("auth/register", {**credentials, "invite_code": "wrong"}, browser)
                self.assertEqual(rejected.status_code, 429 if i == 4 else 403)
            self.assertEqual(rejected.headers["Retry-After"], "60")
            self.assertEqual(self.post("auth/login", {"username": "ExistingWriter", "password": password}).status_code, 200)
            clock.time.return_value = start + 99
            locked = self.post("auth/register", credentials)
            self.assertEqual((locked.status_code, locked.headers["Retry-After"]), (429, "1"))
            other_ip = self.app.test_client()
            other_ip.environ_base["REMOTE_ADDR"] = "192.0.2.2"
            self.assertEqual(self.post("auth/register", {**credentials, "username": "OtherWriter"}, other_ip).status_code, 200)
            clock.time.return_value = start + 100
            self.assertEqual(self.post("auth/register", credentials).status_code, 200)
            self.assertEqual(self.post("auth/register", {**credentials, "invite_code": "wrong"}).status_code, 403)

    def test_password_change_keeps_current_browser_and_revokes_previous_sessions(self):
        endpoint = "/api/account/password"
        credentials = {"username": "Writer", "password": "example-test-pass"}
        passwords = {"current_password": credentials["password"], "new_password": "my-new-password"}
        self.assertEqual(self.client.put(endpoint, json=passwords, headers=self.headers).status_code, 401)
        self.register("Writer")
        first_cookie = self.client.get_cookie("exam_session").value
        second = self.app.test_client()
        self.assertEqual(self.post("auth/login", credentials, second).status_code, 200)
        for override, status in (({"current_password": "wrong"}, 403), ({"new_password": ""}, 400),
                                 ({"new_password": "x" * 257}, 400)):
            result = self.client.put(endpoint, json={**passwords, **override}, headers=self.headers)
            self.assertEqual(result.status_code, status)
        self.assertEqual(second.get("/api/session").status_code, 200)
        self.assertEqual(self.client.put(endpoint, json=passwords, headers=self.headers).status_code, 200)
        self.assertNotEqual(first_cookie, self.client.get_cookie("exam_session").value)
        self.assertEqual(self.client.get("/api/session").json["user"], "Writer")
        self.assertEqual(second.get("/api/session").status_code, 401)
        second.set_cookie("exam_session", first_cookie)
        self.assertEqual(second.get("/api/session").status_code, 401)
        self.assertEqual(self.post("auth/login", credentials, second).status_code, 401)
        self.assertEqual(self.post("auth/login", {**credentials, "password": passwords["new_password"]}, second).status_code, 200)

    def test_simultaneous_invite_failures_share_the_same_counter(self):
        self.app.config["INVITE_CODE"] = "Ab0XYz19"
        payload = {"username": "Writer", "password": "example-test-pass", "invite_code": "wrong"}

        def attempt(_):
            return self.post("auth/register", payload, self.app.test_client()).status_code

        with ThreadPoolExecutor(max_workers=5) as pool:
            self.assertEqual(sorted(pool.map(attempt, range(5))), [403, 403, 403, 403, 429])

    def test_client_address_uses_only_the_configured_cloud_run_proxy(self):
        from gosa.web.store import client_address

        for proxy, forwarded, expected in ((False, "192.0.2.20", "127.0.0.1"),
                                           (True, "192.0.2.20, 2001:db8::1", "2001:db8::1"),
                                           (True, "", "127.0.0.1")):
            self.app.config["CLOUD_RUN_PROXY"] = proxy
            with self.app.test_request_context(headers={"X-Forwarded-For": forwarded},
                                               environ_base={"REMOTE_ADDR": "127.0.0.1"}):
                self.assertEqual(client_address(), expected)

    def test_editor_and_generation_require_an_active_session(self):
        def assert_locked():
            for path in ("/", "/assets/index.html"):
                page = self.client.get(path)
                self.assertIn(b'name="username"', page.data)
                self.assertNotIn(b'id="editor"', page.data)
                self.assertTrue(page.cache_control.no_store)
            for path in ("start", "session", "projects", "style-templates"):
                self.assertEqual(self.client.get("/api/" + path).status_code, 401)
            with patch("gosa.web.app.run_project") as renderer:
                for action in ("preview", "check", "download"):
                    self.assertEqual(self.post("render/" + action, {"project": self.sample}).status_code, 401)
                renderer.assert_not_called()

        assert_locked()
        self.register("Member")
        self.assertIn(b'id="editor"', self.client.get("/").data)
        self.assertEqual(self.client.get("/api/start").json["sample"], self.sample)
        from gosa.web.store import LIFETIME
        import time
        with patch("gosa.web.store.time.time", return_value=time.time() + LIFETIME + 1):
            assert_locked()
        token = self.client.get_cookie("exam_session").value
        self.post("auth/logout", {})
        self.client.set_cookie("exam_session", token)
        assert_locked()

    def test_invalid_invite_configuration_rejected_at_startup(self):
        from gosa.web.app import create_app

        for code in ("short", "123456789", "abcdefgh!", "초대코드1234", "        "):
            with self.subTest(code=code), self.assertRaisesRegex(ValueError, "GOSA_INVITE_CODE"):
                create_app({**self.config, "INVITE_CODE": code})

    def test_resume_tracks_account_opens_independently_of_edits(self):
        self.assertEqual(self.post("projects/open", {}).status_code, 401)
        self.register("Writer")
        self.assertIsNone(self.post("projects/open", {}).json)
        first, second = [self.post("projects", {"project": self.sample}).json["id"] for _ in range(2)]
        self.assertEqual(self.post("projects/open", {}).json["id"], second)
        opened = self.post(f"projects/{first}/open", {}).json
        self.assertEqual(opened, {"id": first, "revision": 1, "project": self.sample})
        update = {"project": self.sample, "revision": 1}
        self.assertEqual(self.client.put(f"/api/projects/{second}", json=update, headers=self.headers).status_code, 200)

        other = self.app.test_client()
        self.register("OtherWriter", other)
        self.assertEqual(self.post(f"projects/{first}/open", {}, other).status_code, 404)
        self.assertIsNone(self.post("projects/open", {}, other).json)
        device = self.app.test_client()
        self.post("auth/login", {"username": "Writer", "password": "example-test-pass"}, device)
        self.assertEqual(self.post("projects/open", {}, device).json["id"], first)
        device.delete(f"/api/projects/{first}", json={"revision": 1}, headers=self.headers)
        self.assertEqual(self.post("projects/open", {}).json["id"], second)
        device.delete(f"/api/projects/{second}", json={"revision": 2}, headers=self.headers)
        self.assertIsNone(self.post("projects/open", {}).json)

    def test_resume_uses_save_order_for_legacy_projects(self):
        self.register("Writer")
        ids = [self.post("projects", {"project": self.sample}).json["id"] for _ in range(2)]
        # Recreate the metadata of projects saved before opening history existed.
        with self.app.app_context():
            store = self.app.extensions["gosa_store"]
            if self.app.config["DB_BACKEND"] == "sqlite":
                with store.db() as con:
                    con.execute("DELETE FROM project_visits")
                    con.executemany("UPDATE projects SET updated=? WHERE id=?", enumerate(ids))
            else:
                from google.cloud import firestore
                owner = store.find_user("writer")["id"]
                for updated, item in enumerate(ids):
                    store.item_ref("projects", owner, item).update({"updated": updated, "opened": firestore.DELETE_FIELD})
        self.assertEqual(self.post("projects/open", {}).json["id"], ids[1])
        self.post(f"projects/{ids[0]}/open", {})
        self.assertEqual(self.post("projects/open", {}).json["id"], ids[0])

    def test_private_project_persists_and_conflicts_are_detected(self):
        self.assertEqual(self.post("projects", {"project": self.sample}).status_code, 401)
        self.register("Writer")
        created = self.post("projects", {"project": self.sample})
        self.assertEqual(created.status_code, 201)
        path = "/api/projects/" + created.json["id"]
        stranger = self.app.test_client()
        self.register("Second", stranger)
        self.assertEqual(stranger.get("/api/projects").json["projects"], [])
        self.assertEqual(stranger.get(path).status_code, 404)
        update = {"project": self.sample, "revision": 1}
        self.assertEqual(stranger.put(path, json=update, headers=self.headers).status_code, 404)
        self.assertEqual(stranger.delete(path, json={"revision": 1}, headers=self.headers).status_code, 404)
        self.assertEqual(self.client.put(path, json=update, headers=self.headers).json["revision"], 2)
        self.assertEqual(self.client.put(path, json=update, headers=self.headers).status_code, 409)
        previous_cookie = self.client.get_cookie("exam_session").value
        self.post("auth/logout", {})
        self.client.set_cookie("exam_session", previous_cookie)
        self.assertEqual(self.client.get(path).status_code, 401)
        from gosa.web.app import create_app
        restarted = create_app(self.config).test_client()
        self.assertEqual(self.post("auth/login", {"username": "writer", "password": "wrong"}, restarted).status_code, 401)
        self.post("auth/login", {"username": "writer", "password": "example-test-pass"}, restarted)
        self.assertEqual(restarted.get(path).json["project"], self.sample)
        self.assertEqual(restarted.delete(path, json={"revision": 2}, headers=self.headers).status_code, 200)

    def test_unlimited_bank_round_trips_and_draws_more_than_500_questions(self):
        self.register("Writer")
        start = self.client.get("/api/start").json
        self.assertEqual(start["max_questions_per_project"], 0)
        self.assertEqual(start["max_images_per_project"], 0)
        self.sample["questions"] = [{"prompt": f"Question {i}"} for i in range(600)]
        self.sample["settings"].update(mode="random", count=501, seed=17)
        saved = self.post("projects", {"project": self.sample})
        self.assertEqual(saved.status_code, 201, saved.json)
        project = self.client.get("/api/projects/" + saved.json["id"]).json["project"]
        self.assertEqual(project["questions"], self.sample["questions"])
        body = {"project": project}
        result = self.post("render/check", body)
        self.assertEqual(result.status_code, 200, result.json)
        self.assertEqual(len({q["position"] for q in result.json["questions"]}), 501)
        pdf = self.post("render/download", body)
        self.assertTrue(pdf.data.startswith(b"%PDF"), pdf.json)
        project["settings"]["count"] = 601
        self.assertEqual(self.post("render/check", body).status_code, 400)
        project["settings"]["count"] = 2
        preview = self.post("render/preview", body)
        self.assertEqual(preview.status_code, 200, preview.json.get("error"))
        self.assertFalse(preview.json["warning"])
        project["questions"] = ["not a question object"]
        self.assertEqual(self.post("projects", body).status_code, 400)

    def test_configured_question_limit_is_per_project(self):
        from gosa.web.app import create_app

        with patch.dict(os.environ, {"GOSA_MAX_QUESTIONS_PER_PROJECT": "2"}):
            self.client = create_app(self.config).test_client()
        self.register("Writer")
        start = self.client.get("/api/start").json
        self.assertEqual(start["max_questions_per_project"], 2)
        project = start["sample"]
        self.assertEqual(len(project["questions"]), 2)
        project["questions"][1] = {"prompt": "Parent", "subquestions": [{"prompt": "Part"}]}
        body = {"project": project}
        saved = self.post("projects", body)
        self.assertEqual(saved.status_code, 201)
        self.assertEqual(self.post("projects", body).status_code, 201)
        self.assertEqual(self.post("render/check", body).json["count"], 2)
        path = "/api/projects/" + saved.json["id"]
        project["questions"].append({"prompt": "Extra"})
        self.assertEqual(self.post("projects", body).status_code, 400)
        update = {**body, "revision": 1}
        rejected = self.client.put(path, json=update, headers=self.headers)
        self.assertEqual(rejected.status_code, 400)
        self.assertIn("최대 2개", rejected.json["error"])
        self.assertEqual(len(self.client.get(path).json["project"]["questions"]), 2)
        for action in ("check", "preview", "download"):
            self.assertEqual(self.post("render/" + action, body).status_code, 400)
        project["questions"].pop()
        self.assertEqual(self.client.put(path, json=update, headers=self.headers).json["revision"], 2)

    def test_project_limits_reject_invalid_configuration(self):
        from gosa.web.app import create_app

        for name in ("GOSA_MAX_QUESTIONS_PER_PROJECT", "GOSA_MAX_IMAGES_PER_PROJECT"):
            for value in ("-1", "1.5", "two"):
                with self.subTest(name=name, value=value), patch.dict(os.environ, {name: value}):
                    with self.assertRaisesRegex(ValueError, name):
                        create_app(self.config)

    def test_project_with_more_than_100_images_round_trips_and_renders(self):
        image = self.sample["figures"]["moon-phases.svg"]
        figures = {f"diagram-{i}.svg": image for i in range(1, 102)}
        self.sample["figures"] = figures
        self.sample["questions"] = [{"prompt": "Label the diagram.", "figures": ["diagram-101.svg"]}]
        self.register("Illustrator")
        created = self.post("projects", {"project": self.sample})
        self.assertEqual(created.status_code, 201, created.json)
        saved = self.client.get("/api/projects/" + created.json["id"]).json["project"]
        self.assertEqual(saved["figures"], figures)
        preview = self.post("render/preview", {"project": saved})
        self.assertEqual(preview.status_code, 200)
        self.assertFalse(preview.json["warning"])
        self.assertTrue(base64.b64decode(preview.json["pages"][0]).startswith(b"\x89PNG"))
        pdf = self.post("render/download", {"project": saved})
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.data.startswith(b"%PDF"))

    def test_configured_image_limit_is_per_project(self):
        from gosa.web.app import create_app

        with patch.dict(os.environ, {"GOSA_MAX_IMAGES_PER_PROJECT": "2"}):
            self.client = create_app(self.config).test_client()
        self.register("Illustrator")
        self.assertEqual(self.client.get("/api/start").json["max_images_per_project"], 2)
        images = self.sample["figures"]
        images["second.svg"] = images["moon-phases.svg"]
        body = {"project": self.sample}
        first = self.post("projects", body)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(self.post("projects", body).status_code, 201)
        path = "/api/projects/" + first.json["id"]

        images["third.svg"] = images["second.svg"]
        self.assertEqual(self.post("projects", body).status_code, 400)
        update = {**body, "revision": 1}
        rejected = self.client.put(path, json=update, headers=self.headers)
        self.assertEqual(rejected.status_code, 400)
        self.assertIn("최대 2개", rejected.json["error"])
        self.assertEqual(len(self.client.get(path).json["project"]["figures"]), 2)
        for action in ("check", "preview", "download"):
            self.assertEqual(self.post("render/" + action, body).status_code, 400)

        del images["second.svg"]
        self.assertEqual(self.client.put(path, json=update, headers=self.headers).json["revision"], 2)

    def test_download_preview_and_check_use_the_generator(self):
        self.register("Writer")
        self.sample["settings"].update(mode="range", range="1,4")
        data = {"project": self.sample}
        result = self.post("render/check", data)
        self.assertEqual(result.status_code, 200, result.json)
        self.assertEqual([q["position"] for q in result.json["questions"]], [1, 4])
        preview = self.post("render/preview", data)
        self.assertTrue(base64.b64decode(preview.json["pages"][0]).startswith(b"\x89PNG"))
        self.assertTrue(self.post("render/download", data).data.startswith(b"%PDF"))
        self.sample["settings"].update(document="bundle", format="png", dpi=72)
        download = self.post("render/download", data)
        self.assertEqual(download.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(download.data)) as archive:
            self.assertEqual(sorted(archive.namelist()), [
                "answer-key/page-001.png", "answer-sheet/page-001.png", "exam/page-001.png"])
        self.sample["settings"]["range"] = "100"
        self.assertEqual(self.post("render/download", data).status_code, 422)

    def test_target_score_migration_and_all_matches(self):
        self.register("Writer")
        self.sample["questions"] = [{"prompt": "One", "points": 1}, {"prompt": "Two", "points": 2}]
        plan = self.sample["blueprint"] = {"quotas": [{"count": 1}], "total_points": 2}
        settings = self.sample["settings"] = {"mode": "blueprint", "total_points": 1}
        payload = {"project": self.sample}
        self.assertEqual(self.post("render/check", payload).json["points"], 1)
        for source, points in [("settings", 1), ("blueprint", 2)]:
            settings["score_source"] = source
            response = self.post("render/check", payload)
            self.assertEqual(response.json["points"], points)
        plan["total_points"] = settings["total_points"] = 99
        settings.update(score_source="none", dpi=-1)
        self.assertIsNone(self.post("render/preview", payload).json["warning"])
        del plan["total_points"]
        del settings["score_source"]
        self.assertEqual(self.post("render/check", payload).status_code, 422)
        plan["quotas"] = [{"count": 1, "match": {"points": 2}}]
        for blank in ({}, {"count": 0}, {"count": ""}, {"count": None}):
            plan["quotas"] = [plan["quotas"][0], {**blank, "match": {"points": 1}}]
            with self.subTest(rule=blank):
                self.assertEqual(self.post("render/check", payload).json["points"], 3)
        self.assertIsNone(self.post("render/preview", payload).json["warning"])
        self.assertTrue(self.post("render/download", payload).data.startswith(b"%PDF"))
        plan["quotas"][1]["count"] = 1
        self.assertEqual(self.post("render/check", payload).status_code, 422)
        for blank in (None, "", " "):
            settings["total_points"] = blank
            self.assertEqual(self.post("render/check", payload).json["points"], 3)
        settings["total_points"] = 0
        self.assertEqual(self.post("render/check", payload).status_code, 422)
        self.sample["selection_presets"] = [{"name": "Old", "settings": {"score_source": "blueprint"},
                                             "blueprint": {"quotas": [{}], "total_points": 0}}]
        created = self.post("projects", payload)
        stored = self.client.get("/api/projects/" + created.json["id"]).json["project"]
        preset, = stored["selection_presets"]
        self.assertEqual(preset["settings"], {"total_points": 0})
        self.assertEqual(preset["blueprint"], {"quotas": [{}]})

    def test_ui_language_is_request_scoped_and_preserves_project_titles(self):
        other = self.app.test_client()
        self.client.set_cookie("exam_ui_language", "en")
        self.assertEqual(self.client.get("/api/projects").json["error"], "Sign in to continue.")
        self.assertEqual(other.get("/api/projects").json["error"], "로그인이 필요합니다.")
        self.register("Writer")
        for title in ("", "제목 없는 시험지"):
            self.sample["metadata"]["title"] = title
            self.post("projects", {"project": self.sample})
        en = self.client.get("/api/projects", headers={"Accept-Language": "en-US"}).json["projects"]
        self.assertEqual({r["title"] for r in en}, {"Untitled exam", "제목 없는 시험지"})
        ko = self.client.get("/api/projects", headers={"Accept-Language": "ko-KR"}).json["projects"]
        self.assertTrue(all(r["title"] == "제목 없는 시험지" for r in ko))

    def test_language_priority_follows_account_across_devices(self):
        endpoint = "/api/preferences/language"
        for header, expected in [("fr, en-GB;q=0.9, ko;q=0.8", "en"), ("ko-KR,en;q=0.8", "ko"),
                                 ("en;q=0,ja", "ko"), ("", "ko")]:
            with self.subTest(header=header):
                page = self.client.get("/", headers={"Accept-Language": header})
                self.assertIn(f'<html lang="{expected}">'.encode(), page.data)
                self.assertIn("Accept-Language", page.vary)
        self.client.put(endpoint, json={"language": "en"}, headers=self.headers)
        self.register("Writer")
        self.assertEqual(self.client.get("/api/session").json, {"user": "Writer", "language": "ko", "preference": None})
        self.client.put(endpoint, json={"language": "ko"}, headers=self.headers)
        device = self.app.test_client()
        device.environ_base["HTTP_ACCEPT_LANGUAGE"] = "en-US"
        login = self.post("auth/login", {"username": "Writer", "password": "example-test-pass"}, device)
        self.assertEqual(login.json, {"user": "Writer", "language": "ko", "preference": "ko"})
        self.assertIn(b'<html lang="ko">', device.get("/").data)
        self.assertEqual(device.put(endpoint, json={"language": "fr"}, headers=self.headers).status_code, 400)
        self.assertEqual(device.put(endpoint, json={}, headers=self.headers).status_code, 400)
        self.assertEqual(device.put(endpoint, json={"language": None}, headers=self.headers).json,
                         {"language": "en", "preference": None})
        self.assertIsNone(self.client.get("/api/session").json["preference"])
        self.assertEqual(self.post("auth/logout", {}).json, {"user": None, "language": "en", "preference": "en"})
        self.register("AnotherWriter")
        self.assertIsNone(self.client.get("/api/session").json["preference"])

    def test_only_data_files_and_same_origin_writes(self):
        self.assertEqual(self.client.post("/api/auth/register", json={}).status_code, 403)
        self.register("Writer")
        self.assertEqual(self.client.post("/api/render/check", data="x", headers=self.headers).status_code, 403)
        self.sample["figures"]["../metadata.json"] = ""
        self.assertEqual(self.post("render/check", {"project": self.sample}).status_code, 400)

    def test_style_templates_are_private_versioned_and_independent(self):
        from gosa.web.app import create_app

        collection = "/api/style-templates"
        style = {"layout": {"columns": 1}, "show": {"points": False}}
        payload = {"name": " Worksheet ", "style": style}
        self.assertEqual(self.client.get(collection).status_code, 401)
        self.assertEqual(self.post("style-templates", payload).status_code, 401)
        self.register("Writer")
        created = self.post("style-templates", payload)
        self.assertEqual(created.status_code, 201)
        path = collection + "/" + created.json["id"]
        self.assertEqual(self.post("style-templates", payload).status_code, 409)
        self.assertEqual(self.post("style-templates", {"name": "Bad", "style": {"unknown": {}}}).status_code, 400)
        self.assertEqual(self.client.get(collection).json["templates"], [created.json])
        other = self.app.test_client()
        self.register("Second", other)
        self.assertEqual(other.get(collection).json["templates"], [])
        update = {"style": {}, "revision": 1}
        self.assertEqual(other.get(path).status_code, 404)
        self.assertEqual(other.put(path, json=update, headers=self.headers).status_code, 404)
        self.assertEqual(other.delete(path, json=update, headers=self.headers).status_code, 404)
        self.assertEqual(self.post("style-templates", payload, other).status_code, 201)

        restarted = create_app(self.config).test_client()
        self.post("auth/login", {"username": "writer", "password": "example-test-pass"}, restarted)
        self.sample["style"] = restarted.get(path).json["style"]
        project = self.post("projects", {"project": self.sample})
        self.assertEqual(self.client.put(path, json=update, headers=self.headers).json["revision"], 2)
        self.assertEqual(self.client.put(path, json=update, headers=self.headers).status_code, 409)
        self.assertEqual(self.client.delete(path, json=update, headers=self.headers).status_code, 409)
        self.assertEqual(self.client.delete(path, json={"revision": 2}, headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get("/api/projects/" + project.json["id"]).json["project"]["style"], style)

    def test_untitled_drafts_and_preview_only_blank_fallback(self):
        self.register("Writer")
        data = {"project": self.sample, "allow_blank": True}
        self.sample["questions"] = []
        for meta in ({}, {"title": None}, {"title": "   "}):
            self.sample["metadata"] = meta
            response = self.post("render/download", data)
            self.assertTrue(response.data.startswith(b"%PDF"))
            self.assertNotIn("X-Exam-Blank-Template", response.headers)
        self.sample["metadata"].update(language="en", candidate_fields=["Student ID"])
        self.sample["questions"] = [{"prompt": "Real question"}, {"points": 2, "answer_lines": 2}]
        draft = self.post("render/download", data)
        self.assertTrue(draft.data.startswith(b"%PDF"))
        self.assertNotIn("X-Exam-Blank-Template", draft.headers)
        bad = self.post("render/check", data)
        self.assertEqual(bad.status_code, 422)
        self.assertIn("2번 문항", bad.json["error"])
        self.assertNotIn("gosa: ", bad.json["error"])

        self.sample["settings"].update(mode="range", range="5")
        self.sample["style"] = {"layout": {"candidate_fields_position": "bottom"}}
        preview = self.post("render/preview", data)
        self.assertIn("범위", preview.json["warning"])
        self.assertTrue(base64.b64decode(preview.json["pages"][0]).startswith(b"\x89PNG"))
        fallback = self.post("render/download", data)
        self.assertEqual(fallback.status_code, 422)
        self.assertNotIn("Content-Disposition", fallback.headers)
        self.assertIn("범위", fallback.json["error"])
        self.sample["metadata"]["duration_minutes"] = -1
        self.sample["style"] = {"bad": {}}
        self.sample["settings"].update(document="bundle", format="png", dpi=72)
        self.assertTrue(self.post("render/preview", data).json["warning"])
        self.assertEqual(self.post("render/download", data).status_code, 422)
