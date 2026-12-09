import os
import sys
from typing import List

import omg.core.exceptions as exceptions

GLOBAL_OPTIONS = """global options (before the command):
  --json             machine readable output (commands that support it)
  --profile NAME     force an identity profile for this command
  --debug            show full tracebacks on errors (or OMG_DEBUG=1)
  --no-color         disable colors (or NO_COLOR=1)
  --version          print omg's version"""


def version() -> str:
    try:
        from importlib.metadata import version as package_version
        return package_version("omg")
    except Exception:
        return "dev"


def main(argv: List[str] = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)
    json_output, profile = False, None

    # global options, accepted before the command name
    while argv and argv[0].startswith("--"):
        flag = argv[0]
        if flag == "--debug":
            os.environ["OMG_DEBUG"] = "1"
        elif flag == "--no-color":
            os.environ["OMG_COLOR"] = "never"
        elif flag == "--json":
            json_output = True
        elif flag == "--profile" and len(argv) > 1:
            profile = argv.pop(1)
        elif flag.startswith("--profile="):
            profile = flag.split("=", 1)[1]
        elif flag == "--version":
            print(f"omg {version()}")
            return
        else:
            break
        argv.pop(0)

    from omg.core.context import Context
    from omg.modules import run_command

    ctx = Context(json=json_output, profile=profile, debug=exceptions.debug_enabled())
    run_safely = exceptions.make_safe(run_command)
    try:
        if not argv or argv[0] in ("--help", "-h"):
            run_safely("help", [], ctx)
        else:
            run_safely(argv[0], argv[1:], ctx)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
