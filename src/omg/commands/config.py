from typing import List

import omg.core.config as config
from omg.core.tui.argparser import OmgArgumentParser
from omg.core.tui.colors import style, muted
from omg.core.tui.components import LOG, LOG_ERROR, key_values, panel, pill
from omg.core.tui.theme import FLAVOURS

DESCRIPTION = "read or change omg settings (theme, editor, shell...)"

BOOLEAN_FIELDS = {"nerd-font"}


def _show_palette() -> str:
    accents = ["rosewater", "flamingo", "pink", "mauve", "red", "maroon", "peach",
               "yellow", "green", "teal", "sky", "sapphire", "blue", "lavender"]
    return " ".join(style("██", fg=name) for name in accents)


def entrypoint(argv: List[str]) -> None:
    parser = OmgArgumentParser(
        prog="omg config",
        description="omg config lets you read and change the settings stored in ~/.omg/config.json.\n\n"
                    "examples:\n"
                    "  omg config                     show every setting\n"
                    "  omg config theme latte         switch to the catppuccin latte flavour\n"
                    "  omg config nerd-font false     use plain unicode glyphs",
        epilog="See 'omg --help' to get further help")
    parser.add_argument("key", nargs="?", help="setting name")
    parser.add_argument("value", nargs="?", help="new value")
    args = parser.parse_args(argv)

    if args.key is None:
        values = config.get_configs()
        lines = key_values([(None, key, style(str(value), fg="peach" if key == "theme" else "text"))
                            for key, value in sorted(values.items())])
        lines += ["", f"{muted('palette')}  {_show_palette()}",
                  muted(f"flavours: {', '.join(FLAVOURS)}")]
        print()
        print(panel(lines, title="omg config", footer=config.CONFIG_PATH))
        print()
        return

    if args.value is None:
        print(config.get_config(args.key))
        return

    value = args.value
    if args.key == "theme" and value.lower() not in FLAVOURS:
        LOG_ERROR(f"Unknown flavour '{value}'. Choose one of: {', '.join(FLAVOURS)}")
        raise SystemExit(1)
    if args.key == "theme":
        value = value.lower()
    if args.key in BOOLEAN_FIELDS:
        value = value.lower() in ("1", "true", "yes", "on")

    config.set_config(args.key, value)
    config.save_config()
    LOG(f"{style(args.key, fg='mauve')} set to {pill(str(value), color='peach')}", level="success")
