"""Local, read-only Graphical Preview 0.1 service. See API.md."""
import argparse
import json
import re
import subprocess
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from experimental.districts.adapter import adapt
from experimental.districts.audit import audit
from experimental.districts.planner import plan_districts

from . import production
from .extract import require
from .entities import preview
from .preview_map import normalize
from .spatial import PlacementError, destination_report, marks, place

VERSION = "0.1"
MILESTONE = "2.1"  # Shown by the GUI. src/identity.mjs must match.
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


def preferences(options):
    areas = {"reserved", "reuse_sites", "expansion_sites"}
    supported = areas | {"allow_cliff_removal", "destinations", "fixed", "ore"}
    require(isinstance(options, dict) and options.keys() <= supported,
            "Invalid or unsupported planning options")
    for field in ("fixed", "ore"):
        require(isinstance(options.get(field, {}), dict), f"Expected {field} by district")
    for key, point in options.get("fixed", {}).items():
        require(isinstance(point, dict) and point.keys() == {"x", "y", "orientation"}
                and all(type(v) is int for v in point.values()) and point["orientation"] in (0, 90),
                f"{key}: expected whole x, y and orientation 0 or 90")
    for key, anchor in options.get("ore", {}).items():
        require(isinstance(anchor, list) and len(anchor) == 2 and all(type(v) is int for v in anchor),
                f"{key}: expected ore patch anchor [x, y]")
    require(type(options.get("allow_cliff_removal", False)) is bool, "Expected boolean allow_cliff_removal")
    for key in areas & options.keys():
        rows = options[key]
        require(isinstance(rows, list) and len(rows) <= 64, f"Expected up to 64 {key} rectangles")
        for rect in rows:
            require(isinstance(rect, dict) and rect.keys() == {"x", "y", "width", "height"}
                    and all(type(v) is int for v in rect.values())
                    and min(rect["width"], rect["height"]) > 0, f"Invalid rectangle in {key}")
    require(isinstance(options.get("destinations", {}), dict), "Expected destinations by product")
    for item, point in options.get("destinations", {}).items():
        require(isinstance(point, dict) and point.keys() == {"x", "y"}
                and all(type(v) is int for v in point.values()), f"Expected whole x and y for {item} destination")
    return options


def exact_rate(value):
    # Bound decimal exponents before Fraction constructs arbitrarily large integers.
    text = str(value)
    require(len(text) <= 80, "Rate exceeds preview precision limit")
    if "e" in text.lower():
        exponent = text.lower().split("e")[-1]
        require(-30 <= int(exponent) <= 30, "Rate exponent outside preview range")
    if type(value) in (Decimal, float):
        require(Decimal(text).is_finite(), "Expected a finite rate")
        return Fraction(text)
    return value


def production_request(data):
    require(isinstance(data, dict), "Expected production_request object")
    data = data.copy()
    if "headroom" in data:
        data["headroom"] = exact_rate(data["headroom"])
    for key in ("targets", "installed", "committed", "raw_limits"):
        if isinstance(data.get(key), dict):
            data[key] = {item: exact_rate(value) for item, value in data[key].items()}
    return data


def integrated_plan(data):
    require(isinstance(data, dict) and {"map", "production_request"} <= data.keys()
            <= {"map", "production_request", "options"}, "Expected map, production_request and optional options")
    options = preferences(data.get("options", {}))
    result = production.plan(production_request(data["production_request"]))
    machines = sum(row["required_machines"] + row["reserved_machines"]
                   for row in result["required"]["products"].values())
    require(machines <= 10000, "Plan exceeds the 10000 machine preview limit including reserves")
    world = normalize(data["map"])
    bounds = world["bounds"]
    for item, (x, y) in marks(options).items():
        require(item in result["targets"], f"Destination for {item}, which is not a target")
        require(bounds["min_x"] <= x < bounds["max_x"] and bounds["min_y"] <= y < bounds["max_y"],
                f"Destination for {item} is outside the map")
    try:
        raw = adapt(result)
        districts = plan_districts(raw)
        audit(raw, districts)
        placements = place(world, districts, options, result["required"]["products"])
        by_id = {d["id"]: d for d in districts["districts"]}
        for site in placements:
            if site["status"] == "placed":
                site["layout"] = preview(by_id[site["id"]], site)
        destinations = destination_report(districts, placements, marks(options))
    except PlacementError:
        raise
    except ValueError as exc:
        # An invalid result after request validation is a server failure.
        raise RuntimeError("Planner failed its internal checks") from exc
    warnings = ["Footprints for player review only. Construction, routing and delivery are unverified."]
    warnings.extend(districts["warnings"])
    if districts["reused"]:
        warnings.append("Idle capacity uses declared rates. Its location and machine counts are unknown.")
    if options.get("allow_cliff_removal"):
        warnings.append("Cliff removal is allowed for this preview.")
    for site in placements:
        if site["status"] != "placed":
            warnings.append(f"{site['id']} is {site['status']}. {site['reason']}")
        if site.get("stock_warning"):
            warnings.append(f"{site['id']}: {site['stock_warning']}")
    for row in destinations:
        if row["basis"] == "none":
            warnings.append(f"{row['item']} has no located ore or destination. Its position is arbitrary.")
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


def dispatch(method, path, body):
    if (method, path) == ("GET", "/api/health"):
        return 200, dict(version=VERSION, status="ok", app=identity())
    if method != "POST" or path not in ("/api/map", "/api/plan"):
        return 404, error("not_found", "Unknown endpoint")
    data = json.loads(body.decode("utf-8-sig"), parse_float=Decimal, parse_constant=reject_constant,
                      object_pairs_hook=production.unique_fields)
    if path == "/api/map":
        return 200, normalize(data)
    result = integrated_plan(data)
    if result["status"] == "infeasible":
        result.update(error("infeasible", "Production cannot meet all requested targets."))
        return 422, result
    return 200, result


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, payload):
        data = json.dumps(payload, allow_nan=False, separators=(",", ":")).encode() if payload else b""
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
            status, payload = dispatch(self.command, self.path, body)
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
    args = parser.parse_args()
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
