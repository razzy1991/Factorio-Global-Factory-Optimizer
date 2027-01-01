"""Exercise the public JSON contract over a real loopback socket."""
import http.client
import json
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from . import api
from .integrate import HERE
from .test_preview import bridge, request


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = api.ThreadingHTTPServer(("127.0.0.1", 0), api.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def call(self, path, status, data=None, method="POST", origin="http://localhost:5173"):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        conn = http.client.HTTPConnection(*self.server.server_address, timeout=10)
        try:
            conn.request(method, "/api/" + path, body, {"Content-Type": "application/json", "Origin": origin})
            response = conn.getresponse()
            self.assertEqual(response.status, status)
            allowed = None if origin == "https://outside.invalid" else origin
            self.assertEqual(response.getheader("Access-Control-Allow-Origin"), allowed)
            content = response.read()
            if status == 204:
                self.assertEqual(content, b"")
                return
            self.assertEqual(response.headers.get_content_type(), "application/json")
            result = json.loads(content, parse_constant=api.reject_constant)
            if status >= 400:
                self.assertEqual(set(result["error"]), {"code", "message"})
                self.assertTrue(all(isinstance(v, str) and v for v in result["error"].values()))
                if status != 422:
                    self.assertEqual(set(result), {"error"})
            return result
        finally:
            conn.close()

    def test_health_and_cors(self):
        health = self.call("health", 200, method="GET")
        app = health.pop("app")
        self.assertEqual(health, {"version": "0.1", "status": "ok"})
        self.assertEqual(app.keys(), {"milestone", "branch", "commit"})
        self.assertEqual(app["milestone"], api.MILESTONE)
        self.call("plan", 204, method="OPTIONS")
        self.call("map", 400, bridge(), origin="https://outside.invalid")
        self.call("missing", 404, method="GET")

    def test_empty_revisions_are_json_over_http(self):
        from .test_blueprints import blueprint, exchange

        with tempfile.TemporaryDirectory() as folder:
            library = api.BlueprintCatalog(f"{folder}/library.sqlite3")
            library.import_text("synthetic", exchange(blueprint()))
            item, = library.entries()
            path = f"blueprints/{item['id']}/{item['ref']}/annotations"
            with patch.object(api.Handler, "library", library):
                self.assertEqual(self.call(path, 200, method="GET"), [])

    def test_identity_reads_git_and_survives_without_it(self):
        identity = api.identity.__wrapped__  # without the per-process cache
        with tempfile.TemporaryDirectory() as folder:
            missing = dict(milestone=api.MILESTONE, branch=None, commit=None)
            self.assertEqual(identity(folder), missing)
            git = ["git", "-C", folder, "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
            try:
                subprocess.run([*git, "init", "-q", "-b", "trial/one"], check=True, capture_output=True)
            except FileNotFoundError:
                self.skipTest("Git is not installed")
            subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True, capture_output=True)
            found = identity(folder)
            self.assertEqual(found["branch"], "trial/one")
            self.assertRegex(found["commit"], "^[0-9a-f]{40}$")
            subprocess.run([*git, "checkout", "-q", "--detach"], check=True, capture_output=True)
            self.assertEqual(identity(folder), dict(found, branch=None))
        with patch.object(api.subprocess, "run", side_effect=FileNotFoundError):
            self.assertEqual(identity("."), missing)

    def test_map_contract(self):
        raw = dict(bridge(), water_runs=[dict(x=5, y=1, n=3)], resources=[dict(x=1.5, y=5.5, name="coal")],
                   structures=[dict(x=7.5, y=8.5, name="inserter", box=[7.2, 8.1, 7.9, 8.8])])
        result = self.call("map", 200, raw)
        self.assertEqual(result["bounds"], dict(min_x=0, min_y=0, max_x=32, max_y=32))
        self.assertTrue(all(type(n) is int for n in result["bounds"].values()))
        for layer in ("terrain", "resources", "structures"):
            self.assertIsInstance(result[layer], list)
            for row in result[layer]:
                self.assertIs(type(row["x"]), int)
                self.assertIs(type(row["y"]), int)
        self.assertEqual(result["terrain"][-1], dict(x=5, y=1, width=3, height=1, kind="water"))

    def test_documented_example_and_partial(self):
        example = json.loads((HERE / "API.md").read_text(encoding="utf-8").split("```json\n")[-1].split("```")[0])
        for data, status in [(example, "complete"),
                             (dict(map=bridge(), production_request=request("electronic-circuit")), "partial")]:
            result = self.call("plan", 200, data)
            self.assertEqual(set(result), {"version", "status", "production", "districts", "placements",
                                           "destinations", "warnings"})
            self.assertEqual(result["version"], "0.1")
            self.assertEqual(result["status"], status)
            self.assertTrue(all(isinstance(w, str) for w in result["warnings"]))
            self.assertIsInstance(result["districts"], dict)
            self.assertIsInstance(result["production"], dict)
            self.assertIsInstance(result["placements"], list)

    def test_infeasible_preserves_full_result(self):
        data = json.loads((HERE / "production_request.json").read_bytes())
        result = self.call("plan", 422, dict(map=bridge(128), production_request=data))
        self.assertEqual(result["error"]["code"], "infeasible")
        self.assertEqual(result["status"], "infeasible")
        self.assertEqual(result["production"], json.loads((HERE / "production_plan.json").read_bytes()))
        self.assertFalse(result["districts"]["complete"])
        self.assertTrue(result["placements"])

    def test_decimal_parsing_preserves_exact_production(self):
        data = json.dumps(dict(map=bridge(), production_request=request())).replace("30", "30.0000000000000001")
        result = self.call("plan", 200, data.encode())
        self.assertEqual(result["production"]["targets"]["iron-plate"]["requested"],
                         "300000000000000001/10000000000000000")

    def test_illegal_edit_is_an_input_error(self):
        fixed = {"processing-1": dict(x=0, y=0, orientation=0)}
        world = dict(bridge(), structures=[dict(x=1, y=1)])
        data = dict(map=world, production_request=request(), options=dict(fixed=fixed))
        self.assertIn("protected", self.call("plan", 400, data)["error"]["message"])

    def test_invalid_input_and_internal_failure(self):
        for raw in [b"{", b'{"x":NaN}', b'{"a":1,"a":2}', [], {}, dict(bridge(), water_runs=[{}]),
                    dict(bridge(), structures=[dict(box=[3, 2, 1, 0])])]:
            self.assertEqual(self.call("map", 400, raw)["error"]["code"], "invalid_input")
        data = dict(map=bridge(), production_request=request())
        for change in [dict(options={"redevelop": True}), dict(options={"reserved": [dict(x=0)]}),
                       *(dict(options={"destinations": d}) for d in (
                           [], {"copper-plate": dict(x=1, y=1)}, {"iron-plate": dict(x=1)},
                           {"iron-plate": dict(x=1.5, y=1)}, {"iron-plate": dict(x=1, y=1, z=1)},
                           {"iron-plate": dict(x=33, y=1)}, {"iron-plate": None})),
                       dict(production_request={}), dict(production_request=dict(request(), headroom="1e500")),
                       dict(production_request=dict(request(), targets={"iron-plate": 10**8}))]:
            self.assertEqual(self.call("plan", 400, dict(data, **change))["error"]["code"], "invalid_input")
        with patch.object(api, "audit", side_effect=ValueError("private details")):
            result = self.call("plan", 500, data)
            self.assertEqual(result["error"]["code"], "internal_error")
            self.assertNotIn("private details", result["error"]["message"])
