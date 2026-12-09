import os
import sys
from typing import List

import omg.core.exceptions as exceptions
from omg.modules import call_module

USAGE_FLAGS = """global options (before the command):
  --debug      show full tracebacks on errors (or OMG_DEBUG=1)
  --no-color   disable colors (or NO_COLOR=1)
  --version    print omg's version"""


def version() -> str:
    try:
        from importlib.metadata import version as package_version
        return package_version("omg")
    except Exception:
        return "dev"


def main(argv: List[str] = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)

    # global options, accepted before the command name
    while argv and argv[0].startswith("--") and argv[0] in ("--debug", "--no-color", "--version"):
        flag = argv.pop(0)
        if flag == "--debug":
            os.environ["OMG_DEBUG"] = "1"
        elif flag == "--no-color":
            os.environ["OMG_COLOR"] = "never"
        elif flag == "--version":
            print(f"omg {version()}")
            return

    call_module_safely = exceptions.make_safe(call_module)
    try:
        if not argv or argv[0] in ("--help", "-h"):
            call_module_safely("help", [])
        else:
            call_module_safely(argv[0], argv[1:])
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
