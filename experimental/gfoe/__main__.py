"""Offline automation science proposals. No construction or game interfaces."""
import argparse
import json
from pathlib import Path

from .benchmark import benchmark
from .model import PROFILES, Request, World
from .solve import METHODS, solve


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan")
    plan.add_argument("--map", choices=("user", "imported"), default="user")
    plan.add_argument("--method", choices=METHODS, default="repair")
    plan.add_argument("--preference", choices=PROFILES, default="balanced")
    for field in ("spm", "minutes", "budget", "feed", "coal", "sites"):
        plan.add_argument("--" + field, type=int, default=getattr(Request(), field))
    plan.add_argument("--area", type=int, nargs=4, metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"))
    plan.add_argument("--cliff-explosives", action="store_true", help="Assume technology and allow removal")
    plan.add_argument("--prior", type=Path, help="Treat this proposal as installed and locked")
    bench = commands.add_parser("benchmark")
    for command in (plan, bench):
        command.add_argument("--out", type=Path, help="New JSON file, default stdout")
    args = vars(parser.parse_args())
    output = args.pop("out")
    try:
        if args.pop("command") == "benchmark":
            data = benchmark()
        else:
            world = World(args.pop("map"), args.pop("cliff_explosives"))
            prior = args.pop("prior")
            method = args.pop("method")
            data = solve(world, Request(**args), method,
                         json.loads(prior.read_bytes()) if prior else None)
        text = json.dumps(data, indent=2, allow_nan=False)
        if output:
            with output.open("x", encoding="utf-8") as f:
                print(text, file=f)
        else:
            print(text)
    except (ValueError, OSError, TypeError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
