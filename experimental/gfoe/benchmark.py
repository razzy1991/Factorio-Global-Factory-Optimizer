"""Deterministic case definitions. Only timing and host metadata should vary."""
import platform
from dataclasses import asdict
from statistics import median
from time import perf_counter_ns

from .model import Request, World, check
from .solve import METHODS, solve


def cases():
    yield "baseline", Request()
    yield "increase", Request(1080)
    yield "competition", Request(900)
    yield "depletion", Request(900, minutes=60000)
    yield "budget", Request(900, budget=1620)
    yield "growth", Request(720, preference="growth")
    yield "frugal", Request(720, preference="frugal")
    yield "expand", Request(900)
    yield "spare_only", Request(900, area=(0, 0, 1, 1))
    for n in (4, 8, 16, 64, 128):
        yield f"sites_{n}", Request(900, sites=n)


def benchmark(repeats=5):
    report = {"python": platform.python_version(), "system": platform.system(),
              "cpu": platform.processor(), "repeats": repeats, "maps": {}}
    for name in ("user", "imported"):
        start = perf_counter_ns()
        w = World(name)
        pool = w.candidates
        prep = (perf_counter_ns()-start)/1e6
        prior = solve(w, Request(360, preference="growth"), "exact")
        records = []
        report["maps"][name] = {
            "dataset": w.dataset, "fixture_sha256": w.digest, "prepare_ms": prep,
            "free_tiles": sum(row.bit_count() for row in w.rows),
            "profiled_choices": sum(map(len, pool.values())),
            "prior": prior, "cases": records}
        for label, req in cases():
            base = prior if label in ("expand", "spare_only") else None
            rows = {}
            for method in METHODS:
                def run():
                    return solve(w, req, method, base)

                r = run()
                times = []
                for _ in range(repeats):
                    start = perf_counter_ns()
                    repeat = run()
                    times.append((perf_counter_ns()-start)/1e6)
                    check(repeat == r, "Non-deterministic plan")
                rows[method] = {k: r[k] for k in (
                    "spm", "build_units", "estimated_item_tiles_min", "normalized_build",
                    "normalized_haul", "secondary_cost", "new_modules", "reused_modules",
                    "reserved_modules", "violations", "search", "banks", "binding")}
                rows[method].update(median_ms=median(times), samples_ms=times)
            ref = rows["exact"]
            for row in rows.values():
                gap = ref["spm"] - row["spm"]
                diff = row["secondary_cost"] - ref["secondary_cost"]
                check(gap > 0 or (gap == 0 and diff >= -1e-9), "Reference dominated")
                row["lost_spm"] = gap
                row["cost_gap_pct"] = (100*diff/ref["secondary_cost"]
                                       if not gap and ref["secondary_cost"] else None)
            records.append({"case": label, "request": asdict(req), "prior": bool(base),
                            "results": rows})
    return report
