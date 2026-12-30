"""Time the engine on synthetic maps. python -B -m experimental.gfoe.bench_engine [--repeats N]"""
import argparse
import platform
from statistics import median
from time import perf_counter

from .engine import engine_plan
from .engineering.cases import COPPER, IRON, fixture

REFERENCE = {"iron-plate": 1800, "electronic-circuit": 900}
SCIENCE = {"automation-science-pack": 450, "logistic-science-pack": 450}


def ask(targets, size, spread, obstacles=False):
    data = fixture(targets, [(IRON, -spread, 0), (COPPER, spread, 0), (IRON, 0, spread), (COPPER, 0, -spread)], size)
    data["production_request"] = dict(targets=targets)
    if obstacles:   # a lake, two rail lines, a walled base and scattered cliffs
        half = size // 2
        data["map"].update(
            water_runs=[dict(x=-half // 2, y=y, n=half // 2) for y in range(half // 4, half // 2)],
            rails=[dict(box=[-half, half // 6, half, half // 6 + 2]), dict(box=[half // 5, -half, half // 5 + 2, half])],
            zones=[[-half // 4, -half // 4, half // 8, half // 8]],
            cliffs=[dict(box=[x, x // 2, x + 6, x // 2 + 3]) for x in range(-half, half - 6, 24)])
    return data


def cases():
    yield "reference, open 512", ask(REFERENCE, 512, 180)
    yield "reference, open 1024", ask(REFERENCE, 1024, 300)
    yield "reference, obstacles 1024", ask(REFERENCE, 1024, 300, True)
    yield "reference, open 2048", ask(REFERENCE, 2048, 300)
    yield "science 450/min, obstacles 1024", ask(SCIENCE, 1024, 300, True)
    yield "reference x5, open 2048", ask({k: 5 * v for k, v in REFERENCE.items()}, 2048, 300)
    yield "reference x5, crowded 256", ask({k: 5 * v for k, v in REFERENCE.items()}, 256, 90)
    yield "200 iron banks (limit), open 2048", ask({"iron-plate": 180000}, 2048, 300)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=3)
    repeats = parser.parse_args().repeats
    print(f"{platform.python_version()}, {platform.processor()}, median and worst of {repeats}")
    print(f"{'case':34}{'status':12}{'placed':>10}{'median s':>10}{'worst s':>9}")
    for name, data in cases():
        times = []
        for _ in range(repeats):
            start = perf_counter()
            plan = engine_plan(data)
            times.append(perf_counter() - start)
        placed = sum(p["status"] == "placed" for p in plan["placements"])
        print(f"{name:34}{plan['status']:12}{placed:>6}/{len(plan['placements']):<3}"
              f"{median(times):>10.2f}{max(times):>9.2f}", flush=True)


if __name__ == "__main__":
    main()
