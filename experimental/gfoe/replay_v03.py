"""Run the transfer acceptance matrix twice, keeping all detailed evidence local."""
import argparse
import json
from pathlib import Path
from xml.etree import ElementTree

from .integrate import integrate
from .model import Request, check
from .transfer import Limits, overlay


def run(output):
    output.mkdir()
    restricted = (0, 50, 90, 138)
    cases = [(f"{name}-{q}", name, Request(q), 64, 250000)
             for name in ("user", "imported") for q in (720, 900)]
    cases.extend([
        ("restricted", "user", Request(900, area=restricted), 64, 250000),
        ("limited", "user", Request(900, area=restricted), 1, 250000),
        ("tiny", "user", Request(900), 64, 92)])
    summary = {}
    for label, name, request, pairs, states in cases:
        previous = None
        for repeat in range(2):
            result = integrate(name, request, budget=pairs, transfer=Limits(states=states))
            t = result["transfer"]
            valid = result["validation"]
            check(result["model"]["spm"] == request.spm and not valid["deployment_authorized"]
                  and not valid["network_clear"] and valid["selected_circuits_clear"] == (name == "user")
                  and t["verified_delivery_spm"] is None and t["sustained_spm"] is None, label)
            if label == "limited":
                check(result["partial_export"]["owners"] == ["copper-ore/0"] and not t["routes"], label)
            else:
                check(result["construction"]["new_smelter_entities"] == 1044, label)
                expected = 3 if label == "restricted" else 2 if label.startswith("user") else 1
                check(len(t["routes"]) == expected, label)
                if label.startswith("user"):
                    check(t["skipped_fits"] and t["cache_hits"] and
                          t["districts"] != result["districts"], label)
                check(len(t["failures"]) + len(t["routes"]) == 3, label)
                check(t["revised"]["within_budget"], label)
            if label == "tiny":
                check(t["termination"] == "budget exhausted", label)
            if name == "imported":
                check(len(t["blocked_services"]) == 2, label)
            image = overlay(result)
            ElementTree.fromstring(image)
            (output / f"{label}-{repeat}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
            if not repeat:
                (output / f"{label}.svg").write_text(image, encoding="utf-8")
                summary[label] = dict(lengths=[r["length"] for r in t["routes"]],
                                      pairs=len(result["search"]["attempts"]),
                                      limits=t.get("limits"), skipped=t.get("skipped"),
                                      old=t.get("estimated"), revised=t.get("revised"),
                                      conditional_spm=t["conditional_spm"],
                                      runtime_ms=result["runtime_ms"], transfer_ms=t.get("runtime_ms"))
            result.pop("runtime_ms")
            t.pop("runtime_ms", None)
            check(previous is None or previous == result, "Replay mismatch " + label)
            previous = result
        print(label, summary[label], flush=True)
    (output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    run(parser.parse_args().out)
