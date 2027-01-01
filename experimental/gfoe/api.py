"""Local graphical preview and private blueprint library. See API.md."""
import argparse
import json
import re
import subprocess
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from experimental.districts.adapter import adapt
from experimental.districts.audit import audit
from experimental.districts.planner import Policy, plan_districts

from . import production
from .blueprints import BlueprintCatalog, DEFAULT_PATH
from .extract import require
from .engine import catalog, engine_plan
from .placed import revisions
from .preview_map import normalize
from .production_layouts import PRODUCTS, layout
from .planning import (check_machines, check_marks, internal_checks, preferences, production_request,
                       site_warnings, sited)
from .recipes import BUILT_IN

VERSION = "0.1"
MILESTONE = "3C.2"  # Shown by the GUI. src/identity.mjs must match.
MAX_BODY = 64 * 1024 * 1024
LOCAL = r"(?:localhost|127\.0\.0\.1)(?::[0-9]+)?"


@lru_cache
def identity(folder=Path(__file__).parent):
    """What is running. The first call is kept, so later commits do not relabel this process."""
    def git(*args):
        try:
            run = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            return None
        return run.stdout.strip() or None if run.returncode == 0 else None
    return dict(milestone=MILESTONE, branch=git("symbolic-ref", "--short", "-q", "HEAD"),
                commit=git("rev-parse", "--verify", "-q", "HEAD"))


def integrated_plan(data, game=BUILT_IN):
    require(isinstance(data, dict) and {"map", "production_request"} <= data.keys()
            <= {"map", "production_request", "options"}, "Expected map, production_request and optional options")
    options = preferences(data.get("options", {}))
    result = production.plan(production_request(data["production_request"]), game)
    check_machines(result)
    world = normalize(data["map"])
    check_marks(options, result["targets"], world["bounds"])
    with internal_checks():
        raw = adapt(result, game)
        districts = plan_districts(raw, Policy(belt=game.belt, growth=raw["growth"]))
        audit(raw, districts)
        placements, destinations = sited(world, districts, options, result["required"]["products"], game)
    warnings = site_warnings(options, districts, placements, destinations)
    status = "complete"
    if not result["feasible"]:
        status = "infeasible"
        warnings.append("Footprints show requested rates. See production.achievable for reduced output.")
    elif not districts["complete"] or any(s["status"] != "placed" for s in placements):
        status = "partial"
    return dict(version=VERSION, status=status, production=json.loads(json.dumps(result, default=str)),
                districts=districts, placements=placements,
                destinations=destinations, warnings=warnings)


def error(code, message):
    return {"error": {"code": code, "message": message}}


def reject_constant(value):
    raise ValueError(f"Invalid JSON number: {value}")


def dispatch(method, path, body, game=BUILT_IN, library=None):
    if path.startswith("/api/blueprints"):
        library = library or BlueprintCatalog()
        if (method, path) == ("GET", "/api/blueprints"):
            return 200, dict(entries=library.entries())
        if (method, path) == ("POST", "/api/blueprints"):
            data = json.loads(body, object_pairs_hook=production.unique_fields)
            require(isinstance(data, dict), "Expected source and text")
            return 200, library.import_text(data.get("source"), data.get("text"))
        match = re.fullmatch(r"/api/blueprints/([a-f0-9]{64})/([a-f0-9]{64})/(layout|export|annotations)", path)
        if method == "GET" and match:
            key, ref, action = match.groups()
            try:
                if action == "export":
                    return 200, dict(text=library.export(key, ref))
                if action == "annotations":
                    return 200, revisions(library, key, ref, game)
                return 200, library.layout(key, ref)
            except KeyError:
                return 404, error("not_found", "Blueprint source not found")
    if (method, path) == ("GET", "/api/health"):
        app, source = identity(), game.source
        if source.kind == "snapshot":
            app = dict(app, game_data=dict(game_version=source.game_version, sha256=source.sha256))
        return 200, dict(version=VERSION, status="ok", app=app)
    if (method, path) == ("GET", "/api/catalog"):
        return 200, catalog(game)
    if (method, path) == ("GET", "/api/layout-references"):
        # Inspector only. Keep preview-only recipes out of the production catalog.
        return 200, {item: layout(item, game=game) for item in PRODUCTS}
    planners = {"/api/plan": integrated_plan, "/api/engine/plan": engine_plan}
    if method != "POST" or path not in ("/api/map", *planners):
        return 404, error("not_found", "Unknown endpoint")
    data = json.loads(body.decode("utf-8-sig"), parse_float=Decimal, parse_constant=reject_constant,
                      object_pairs_hook=production.unique_fields)
    if path == "/api/map":
        return 200, normalize(data)
    result = engine_plan(data, game, library=library) if path == "/api/engine/plan" else integrated_plan(data, game)
    if result["status"] == "infeasible":
        result.update(error("infeasible", "Production cannot meet all requested targets." if result["production"]
                            else "None of the requested products are supported."))
        return 422, result
    return 200, result


class Handler(BaseHTTPRequestHandler):
    game = BUILT_IN     # chosen once, when the service starts
    library = BlueprintCatalog()

    def reply(self, status, payload):
        data = json.dumps(payload, allow_nan=False, separators=(",", ":")).encode() if payload is not None else b""
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        origin = self.headers.get("Origin", "") if hasattr(self, "headers") else ""
        if re.fullmatch("http://" + LOCAL, origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Vary", "Origin")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def send_error(self, code, message=None, explain=None):
        self.reply(400, error("invalid_input", message or "Invalid HTTP request"))

    def handle_api(self):
        try:
            require(re.fullmatch(LOCAL, self.headers.get("Host", "")), "Expected localhost host")
            if "Origin" in self.headers:
                require(re.fullmatch("http://" + LOCAL, self.headers["Origin"]), "Expected local HTTP origin")
            if self.command == "OPTIONS":
                self.reply(204, None)
                return
            body = b""
            if self.command == "POST":
                require(self.headers.get_content_type() == "application/json", "Expected application/json")
                length = int(self.headers.get("Content-Length", "0"))
                require(0 < length <= MAX_BODY, "Expected a JSON body up to 64 MiB")
                body = self.rfile.read(length)
                require(len(body) == length, "Incomplete request body")
            status, payload = dispatch(self.command, self.path, body, self.game, self.library)
        except (ValueError, InvalidOperation, OverflowError, RecursionError) as exc:
            status, payload = 400, error("invalid_input", str(exc))
        except Exception:
            status, payload = 500, error("internal_error", "The preview could not be generated.")
        self.reply(status, payload)

    def log_request(self, code="-", size="-"):
        # The GUI polls health. Only its failures are worth a line.
        if not (getattr(self, "path", None) == "/api/health" and code == 200):
            super().log_request(code, size)

    do_GET = do_POST = do_OPTIONS = handle_api


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--blueprint-catalog", type=Path, default=DEFAULT_PATH, help="Private SQLite library file")
    parser.add_argument("--game-data", metavar="SNAPSHOT", help="Plan with this exported game data, not the built-in tables")
    args = parser.parse_args()
    Handler.library = BlueprintCatalog(args.blueprint_catalog)
    if args.game_data:
        from .game_catalog import CatalogError, from_snapshot, read_snapshot
        try:
            data, digest = read_snapshot(args.game_data)
            Handler.game = from_snapshot(args.game_data, data, digest)
            Handler.library = BlueprintCatalog(args.blueprint_catalog, data["entities"])
        except CatalogError as problem:
            parser.exit(1, f"{problem}\n")
    source = Handler.game.source
    print(f"Game data: {'built-in tables' if source.kind == 'built-in' else args.game_data}, Factorio {source.game_version}",
          flush=True)
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        app = identity()
        print(f"GFOE preview at http://127.0.0.1:{server.server_port} (milestone {app['milestone']}"
              f", {app['branch'] or 'no branch'} @ {(app['commit'] or 'unknown')[:7]})",
              flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
