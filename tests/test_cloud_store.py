"""Run the HTTP contract against both local Google emulators when their endpoints are set."""

import base64
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import uuid4

import test_web


def local_emulators():
    firestore = urlsplit("//" + os.environ.get("FIRESTORE_EMULATOR_HOST", ""))
    storage = urlsplit(os.environ.get("STORAGE_EMULATOR_HOST", ""))
    return firestore.hostname in ("localhost", "127.0.0.1") and storage.hostname in ("localhost", "127.0.0.1")


@unittest.skipUnless(find_spec("flask"), "requires the web extra")
class CloudConfigurationTests(unittest.TestCase):
    def test_cloud_run_requires_durable_storage(self):
        from gosa.web.app import create_app
        with patch.dict(os.environ, {"K_SERVICE": "gosa"}):
            with self.assertRaisesRegex(ValueError, "Cloud Run requires firestore"):
                create_app({"DB_BACKEND": "sqlite"})
            with self.assertRaisesRegex(ValueError, "GOSA_STORAGE_BUCKET"):
                create_app({"DB_BACKEND": "firestore", "STORAGE_BUCKET": ""})


@unittest.skipUnless(local_emulators(), "requires local Firestore and Cloud Storage emulators")
class CloudWebTests(test_web.WebTests):
    def setUp(self):
        env = patch.dict(os.environ, {
            "GOSA_DB_BACKEND": "firestore",
            "K_SERVICE": "gosa",
            "GOOGLE_CLOUD_PROJECT": "demo-gosa-" + uuid4().hex[:14],
            "GOSA_FIRESTORE_DATABASE": "gosa",
            "GOSA_STORAGE_BUCKET": os.environ.get("GOSA_TEST_BUCKET", "demo-gosa-projects"),
        })
        env.start()
        self.addCleanup(env.stop)
        super().setUp()

    def test_large_cloud_response_is_streamed(self):
        self.assertEqual(self.client.get("/health").status_code, 200)
        with self.app.test_request_context():
            response = self.app.process_response(self.app.response_class(b"x" * (32 * 1024**2)))
            self.assertNotIn("Content-Length", response.get_wsgi_headers({}))
            self.assertEqual(max(map(len, response.iter_encoded())), 256 * 1024)

    def test_large_project_concurrent_edits_and_object_cleanup(self):
        self.register("Writer")
        self.sample["figures"]["extra.png"] = base64.b64encode(b"x" * (1024 * 1024)).decode()
        created = self.post("projects", {"project": self.sample})
        self.assertEqual(created.status_code, 201)
        item = created.json["id"]
        path = "/api/projects/" + item
        self.assertEqual(self.client.get(path).json["project"], self.sample)
        token = self.client.get_cookie("exam_session").value

        def edit(title):
            client = self.app.test_client()
            client.set_cookie("exam_session", token)
            data = {**self.sample, "metadata": {**self.sample["metadata"], "title": title}}
            return client.put(path, json={"project": data, "revision": 1}, headers=self.headers).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(edit, ["First", "Second"])), [200, 409])
        self.assertEqual(self.client.get(path).json["revision"], 2)
        store = self.app.extensions["gosa_store"]
        owner = store.find_user("writer")["id"]
        prefix = f"{store.prefix}/gosa_users/{owner}/projects/{item}/"
        self.assertEqual(len(list(store.bucket.list_blobs(prefix=prefix))), 1)
        response = self.client.delete(path, json={"revision": 2}, headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(store.bucket.list_blobs(prefix=prefix)), [])
