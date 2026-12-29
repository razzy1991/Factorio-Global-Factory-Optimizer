"""Run the transfer acceptance matrix twice, keeping all detailed evidence local."""
import argparse
import json
from pathlib import Path
from xml.etree import ElementTree

from .connectors import decode
from .integrate import integrate
from .model import Request, check
from .transfer import Limits, overlay


def audit_groups(t, label):
    groups = t["connector_groups"]
    check(len(groups) == len(t["routes"]) and
          len(set(g["id"] for g in groups)) == len(groups), label)
    for group, route in zip(groups, t["routes"]):
        plan = group["construction"]
        bp = decode(group["blueprint_string"])
        ax, ay = plan["regions"][0]["anchor"]
        check(group["upstream_blocked"] == route["upstream_blocked"] and
              [p["owner"] for p in group["dependencies"]] == route["dependencies"] and
              bp["position-relative-to-grid"] == dict(x=ax%64, y=ay%64), label)
        pairs = set(route["pair_indices"])
        for i, ((x,y,d), e, placed) in enumerate(zip(
                route["tiles"], bp["entities"], plan["entities"], strict=True)):
            role = "input" if i in pairs else "output" if i-1 in pairs else None
            name = "underground-belt" if role else "transport-belt"
            check(e["entity_number"] == placed["id"] == i+1 and
                  e["name"] == placed["name"] == name and
                  e.get("type") == placed.get("type") == role and
                  e["direction"] == placed["direction"] == d and
                  e["position"] == dict(x=x+.5-ax, y=y+.5-ay) and
                  placed["position"] == dict(x=x+.5, y=y+.5), label)


def run(output, compare=False):
    output.mkdir()
    restricted = (0, 50, 90, 138)
    cases = [(f"{name}-{q}", name, Request(q), 64, 250000)
             for name in ("user", "imported") for q in (720, 900)]
    cases.extend([
        ("restricted", "user", Request(900, area=restricted), 64, 250000),
        ("limited", "user", Request(900, area=restricted), 1, 250000),
        ("tiny", "user", Request(900), 64, 92)])
    modes = (False, True) if compare else (False,)
    summary = {}
    cases = [(label, name, request, pairs, states, mixed)
             for mixed in modes for label,name,request,pairs,states in (cases[:5] if compare else cases)]
    for label, name, request, pairs, states, mixed in cases:
        if mixed:
            label += "-mixed"
        previous = None
        for repeat in range(2):
            result = integrate(name, request, budget=pairs, transfer=Limits(states=states, underground=mixed))
            t = result["transfer"]
            valid = result["validation"]
            check(result["model"]["spm"] == request.spm and not valid["deployment_authorized"]
                  and not valid["network_clear"] and valid["selected_circuits_clear"] == (name == "user")
                  and t["verified_delivery_spm"] is None and t["sustained_spm"] is None, label)
            groups = t["connector_groups"]
            audit_groups(t, label)
            if label == "limited":
                check(result["partial_export"]["owners"] == ["copper-ore/0"] and not t["routes"], label)
            else:
                check(result["construction"]["new_smelter_entities"] == 1044, label)
                expected = 2 if not mixed and label.startswith("user") else 3
                check(len(t["routes"]) == expected, label)
                check(len(result["search"]["attempts"]) <= pairs and
                      t["limits"]["attempted"] <= 64 and t["limits"]["expanded"] <= states, label)
                if expected == 3:
                    check(t["conditional_spm"] == request.spm and t["termination"] == "connected", label)
                if not mixed and label.startswith("user"):
                    check(t["skipped_fits"] and t["cache_hits"] and
                          t["districts"] != result["districts"], label)
                check(len(t["failures"]) + len(t["routes"]) == 3, label)
                check(t["revised"]["within_budget"], label)
            if label == "tiny":
                check(t["termination"] == "budget exhausted", label)
            if name == "imported":
                check(len(t["blocked_services"]) == 2, label)
                check(all(r["upstream_blocked"] for r in t["routes"]), label)
                check(sum(r["transform"]["spare"] for r in t["districts"]) ==
                      sum(r["transform"]["spare"] for r in result["districts"]), label)
            image = overlay(result)
            ElementTree.fromstring(image)
            (output / f"{label}-{repeat}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
            if not repeat:
                (output / f"{label}.svg").write_text(image, encoding="utf-8")
                summary[label] = dict(lengths=[r["length"] for r in t["routes"]],
                                      groups=len(groups), termination=t["termination"],
                                      surface=sum(r["surface"] for r in t["routes"]),
                                      underground=sum(len(r["pair_indices"]) for r in t["routes"]),
                                      units=sum(r["build_units"] for r in t["routes"]),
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
    parser.add_argument("--compare", action="store_true", help="Replay five cases in both modes")
    args = parser.parse_args()
    run(args.out, args.compare)
