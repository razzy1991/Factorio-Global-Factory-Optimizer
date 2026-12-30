"""Regenerate the engine contract examples. python -B -m experimental.gfoe.engine_fixtures

Synthetic maps only. The pinned blueprint catalog is switched off, so results match a fresh clone
and contain no catalog geometry. Every layout here is therefore schematic.
"""
import json
from pathlib import Path
from unittest.mock import patch

from .api import dispatch

FOLDER = Path(__file__).parent / "fixtures" / "engine"


def world(size, iron, copper):
    half = size // 2
    chunks = range(-half // 32, half // 32)
    patches = [("iron-ore", *iron), ("copper-ore", *copper)]
    return dict(format_version=2, bounds=dict(left_top=dict(x=-half, y=-half), right_bottom=dict(x=half, y=half)),
                generated_chunks=[dict(x=x, y=y) for x in chunks for y in chunks],
                water_runs=[dict(x=-half, y=y, n=24) for y in range(half - 16, half)],
                rails=[dict(box=[-half, half - 24, half, half - 22])],
                resources=[dict(name=name, x=x + i + .5, y=y + j + .5, amount=5000)
                           for name, x, y in patches for i in range(10) for j in range(10)])


def requests():
    reference = {"iron-plate": 1800, "electronic-circuit": 900}
    wide, small = world(384, (-150, -20), (140, -20)), world(128, (-60, -60), (50, -60))
    yield "complete", dict(map=wide, production_request=dict(targets=reference))
    yield "existing-supply", dict(
        map=wide, production_request=dict(
            targets={"iron-plate": 2700, "electronic-circuit": 900}, target_basis="gross",
            existing_supply={"iron-plate": 600}, installed={"copper-plate": 450}, committed={"copper-plate": 150}),
        options=dict(fixed={"iron-plate-1": dict(x=-40, y=60, orientation=90)}))
    yield "partial", dict(map=small, production_request=dict(
        targets={"iron-plate": 4500, "electronic-circuit": 450, "plastic-bar": 60}))
    yield "infeasible", dict(map=wide, production_request=dict(
        targets=reference, raw_limits={"iron-ore": 1800}, machine_caps={"electronic-circuit": 5}))


def build():
    """Yield file name and text for each request and response."""
    for name, data in requests():
        body = json.dumps(data, separators=(",", ":"))
        with patch("experimental.gfoe.entities.blueprint", return_value=None):
            status, answer = dispatch("POST", "/api/engine/plan", body.encode())
        assert status == (422 if name == "infeasible" else 200), (name, status)
        assert answer["status"] == dict(partial="partial", infeasible="infeasible").get(name, "complete"), name
        yield f"{name}.request.json", body + "\n"
        yield f"{name}.response.json", json.dumps(answer, separators=(",", ":"), allow_nan=False) + "\n"


def main():
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name, text in build():
        (FOLDER / name).write_text(text, encoding="utf-8", newline="\n")
        print(name, len(text) // 1024, "KiB")


if __name__ == "__main__":
    main()
