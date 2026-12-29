"""Export a stock Factorio profile or validate a previously exported snapshot."""
import argparse
import subprocess
from pathlib import Path

from .export import capture
from .reader import read, serialize


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export")
    export.add_argument("executable", type=Path)
    export.add_argument("output", type=Path, help="New file, never overwritten")
    export.add_argument("--space-age", action="store_true")
    commands.add_parser("validate").add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "export":
            data = capture(args.executable, args.space_age)
            payload = serialize(data)
            with args.output.open("xb") as file:
                file.write(payload)
        else:
            data = read(args.input)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.error(str(error))
    print(f"Factorio {data['game_version']}: {len(data['recipes'])} recipes, "
          f"{len(data['entities'])} entities. Mods: {', '.join(sorted(data['active_mods']))}")


if __name__ == "__main__":
    main()
