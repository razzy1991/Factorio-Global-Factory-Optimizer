"""Run original scenarios against this checkout or the pinned pre-#14 planner."""
import argparse
import json
import subprocess
import sys
import tempfile
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from time import perf_counter
from zipfile import ZipFile

from ..api import integrated_plan
from .cases import PORTS, RECEIVER, cases
from .score import reference_sites, score

HISTORY = "5b3ff6a06e024beea9d0779b35213acdadb1f810"
# Original alternative top-lefts. Keep the exact same estimated buildings and links.
REFERENCES = {
    "forest": {"processing-1": (-20, -40)},
    "circuits": {"manufacturing-1": (-172, -18), "processing-1": (-174, 25), "processing-2": (-172, -44)},
    "expansion": {"science-1": (-105, 50), "processing-2": (-188, 20), "processing-1": (-150, 59)},
}


def reference(name, plan):
    result = deepcopy(plan)
    for site in reference_sites(result):
        site["x"], site["y"] = REFERENCES[name][site["id"]]
    return result


def historical(requests):
    """Use only tracked Python files from the named commit in a temporary directory."""
    archive = subprocess.check_output(["git", "archive", "--format=zip", HISTORY, "--",
                                       "experimental/gfoe/*.py", "experimental/districts/*.py"])
    with tempfile.TemporaryDirectory() as folder, ZipFile(BytesIO(archive)) as files:
        files.extractall(folder)
        script = ("import json,sys\nfrom experimental.gfoe.api import integrated_plan\n"
                  "json.dump([integrated_plan(d) for d in json.load(sys.stdin)],sys.stdout)")
        output = subprocess.check_output([sys.executable, "-B", "-c", script], cwd=folder,
                                         input=json.dumps(requests).encode())
        return iter(json.loads(output))


def results(history=False):
    suite = list(cases())
    old = historical([d for _, d, why in suite if why != "Unsupported recipe"]) if history else None
    previous = None
    for name, data, reason in suite:
        if reason == "Unsupported recipe":
            try:
                integrated_plan(data)
            except ValueError as error:
                if not str(error).startswith(reason):
                    raise
                yield name, dict(status="unsupported", reason=str(error).split(".")[0])
                continue
            raise AssertionError(f"Review new recipe support for {name}")
        plan = next(old) if history else integrated_plan(data)
        ports = PORTS if name in ("established", "expansion") else None
        sinks = RECEIVER if name in ("central", "distributed") else None
        row = score(data, plan, previous if name == "expansion" else None, ports, sinks)
        if name == "established":
            previous = plan
        if reason:
            row = dict(status="unsupported", reason=reason, geometry=row)
        yield name, row
        if not history and name in REFERENCES:
            yield name + "_reference", score(data, reference(name, plan), ports=ports)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--historical", action="store_true", help="run supported inputs at " + HISTORY)
    args = parser.parse_args()
    start = perf_counter()
    for name, row in results(args.historical):
        print(json.dumps(dict(case=name, **row), sort_keys=True))
    print(f"{perf_counter() - start:.3f} s", file=sys.stderr)


if __name__ == "__main__":
    main()
