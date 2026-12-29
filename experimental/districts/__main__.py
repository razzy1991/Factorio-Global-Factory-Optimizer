"""Group a production plan into districts. Reads JSON, prints a summary or JSON, changes nothing."""
import argparse
import json
from pathlib import Path

from .audit import audit
from .examples import EXAMPLES
from .planner import Policy, plan_districts


def faces(records):
    return ", ".join(f"{f['item']} {f['rate']:g}/min ({f['belts']}+{f['reserved_belts']} {f['medium']})"
                     for f in records) or "none"


def summary(result):
    n = result["machines"]
    yield (f"{result['plan']}: {'targets met' if result['complete'] else 'UNMET ' + str(result['unmet'])}. "
           f"Reuse {n['reuse']}, expand {n['expand']}, construct {n['construct']} machines. "
           f"{result['area']} tiles including reserve")
    for d in result["districts"]:
        size = "existing, protected" if d["size"] is None else "about {} x {} tiles".format(*d["size"])
        yield f"\n{d['id']} [{d['kind']}] {size}"
        for m in d["modules"]:
            who = " + ".join(f"{u['machines']} {s}" for s, u in m["steps"].items())
            if d["protected"]:
                yield f"  {who}: {m['reuse']} idle reused, {m['expand']} added, {m['free_slots']} slots left"
            else:
                yield (f"  {who}: {m['built_modules']} built + {m['reserved_modules']} reserved modules, "
                       f"{m['slots']} slots, {m['module_size'][0]} x {m['module_size'][1]} each"
                       + (f", direct {', '.join(m['direct'])}" if m["direct"] else ""))
        yield f"  in:  {faces(d['inputs'])}"
        yield f"  out: {faces(d['outputs'])}"
        if d["headroom"]:
            yield "  output could reach " + ", ".join(
                f"{v:.2f}x {k}" for k, v in d["headroom"].items() if v is not None)
    yield "\nChoices (belts are in use + reserved)"
    for c in result["decisions"]:
        scores = "" if c["scores"] is None else " central {central:.2f}, distributed {distributed:.2f}".format(**c["scores"])
        yield f"  {c['step']}: {c['choice']} ({c['reason']}){scores} -> {', '.join(c['districts'])}"
    for w in result["warnings"]:
        yield f"Warning: {w}"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="experimental.districts", description=__doc__)
    parser.add_argument("plan", help=f"JSON plan file or example: {', '.join(EXAMPLES)}")
    parser.add_argument("--growth", type=float, default=Policy.growth, help="Growth to reserve, 0.5 is 50%%")
    parser.add_argument("--belt", type=float, default=Policy.belt, help="Items per minute on one belt")
    parser.add_argument("--place", action="append", default=[], metavar="STEP=central|distributed")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        raw = (EXAMPLES[args.plan]() if args.plan in EXAMPLES
               else json.loads(Path(args.plan).read_text(encoding="utf-8")))
        placement = dict(p.partition("=")[::2] for p in args.place)
        result = plan_districts(raw, Policy(belt=args.belt, growth=args.growth, placement=placement))
        audit(raw, result)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, allow_nan=False) if args.json else "\n".join(summary(result)))


if __name__ == "__main__":
    main()
