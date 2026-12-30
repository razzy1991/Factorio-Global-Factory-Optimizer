"""Run Factorio against an isolated stock profile, without a server or existing save."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from .reader import FORMAT

MOD = "gfoe-prototypes"


def normalize(data):
    """Factorio encodes an empty Lua array as {}. Only convert known lists."""
    data["format"] = FORMAT
    for group in ("recipes", "entities", "technologies"):
        for row in data[group].values():
            for key in ("ingredients", "products", "categories", "crafting_categories",
                        "resource_categories", "surface_conditions", "prerequisites", "unlocks"):
                if row.get(key) == {}:
                    row[key] = []
            if row.get("mining", {}).get("products") == {}:
                row["mining"]["products"] = []
    return data


def capture(executable, space_age=False):
    exe = Path(executable).resolve(strict=True)
    data = exe.parents[2] / "data"
    version = json.loads((data / "base/info.json").read_bytes())["version"]
    major, minor, patch = map(int, version.split("."))
    if major != 2 or minor not in (0, 1) or patch < (56 if minor == 0 else 7):
        raise ValueError(f"Unsupported Factorio {version}. Expected 2.0.56+ or 2.1.7+.")
    enabled = {"base", MOD}
    if space_age:
        enabled.update(("space-age", "quality", "elevated-rails"))
        if (data / "recycler").is_dir():
            enabled.add("recycler")
    bundled = {p.parent.name for p in data.glob("*/info.json")} - {"core"}
    if enabled - bundled - {MOD}:
        raise ValueError(f"Missing bundled mods: {sorted(enabled - bundled - {MOD})}")

    with tempfile.TemporaryDirectory(prefix="gfoe-") as tmp:
        root = Path(tmp)
        mods = root / "mods"
        observer = mods / f"{MOD}_1.0.0"
        observer.mkdir(parents=True)
        shutil.copyfile(Path(__file__).with_name("control.lua"), observer / "control.lua")
        info = dict(name=MOD, title="GFOE prototype export", author="GFOE",
                    version="1.0.0", factorio_version=f"{major}.{minor}")
        (observer / "info.json").write_text(json.dumps(info), encoding="utf-8")
        entries = [dict(name=name, enabled=name in enabled) for name in sorted(bundled | {MOD})]
        (mods / "mod-list.json").write_text(json.dumps(dict(mods=entries)), encoding="utf-8")
        config = root / "config.ini"
        config.write_text(f"[path]\nread-data={data.as_posix()}\nwrite-data={root.as_posix()}\n",
                          encoding="utf-8")
        process = subprocess.run(
            [exe, "--config", config, "--mod-directory", mods, "--create", root / "scratch.zip",
             "--map-gen-seed", "1"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            encoding="utf-8", errors="replace", timeout=180)
        output = root / "script-output/prototypes.json"
        if process.returncode or not output.is_file():
            raise ValueError(f"Factorio export failed ({process.returncode})\n{process.stdout[-1600:]}")
        result = json.loads(output.read_bytes())
        if set(result["active_mods"]) - {"core"} != enabled or result["game_version"] != version:
            raise ValueError(f"Unexpected game version or mods: {result['active_mods']}")
        return normalize(result)
