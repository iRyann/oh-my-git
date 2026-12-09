from omg.core.command import Command
from omg.core.exceptions import OmgException
from omg.core.tui.colors import muted, style
from omg.core.tui.components import LOG, key_values, panel, pill
from omg.core.tui.theme import FLAVOURS

BOOLEAN_FIELDS = {"nerd-font"}
CHOICES = {"theme": list(FLAVOURS), "nerd-font": ["true", "false"], "clone-layout": ["flat", "host"],
           "clone-protocol": ["ssh", "https"]}
ACCENTS = ["rosewater", "flamingo", "pink", "mauve", "red", "maroon", "peach",
           "yellow", "green", "teal", "sky", "sapphire", "blue", "lavender"]


class ConfigCommand(Command):
    name = "config"
    icon = "config"
    group = "settings"
    order = 20
    help = "Settings: theme, editor, shell..."
    description = "omg config lets you read and change the settings stored in ~/.omg/config.json."
    examples = ["omg config", "omg config theme latte", "omg config nerd-font false",
                "omg config clone-root ~/src", "omg config clone-layout host"]
    json_capable = True

    def configure(self, parser):
        parser.add_argument("key", nargs="?", help="setting name")
        parser.add_argument("value", nargs="?", help="new value")
        parser.add_argument("--unset", action="store_true", help="remove the setting (back to its default)")

    def complete(self, ctx, previous, current):
        if not previous:
            return list(ctx.config.get_configs())
        if len(previous) == 1:
            return CHOICES.get(previous[0], [])
        return []

    def run(self, ctx, args):
        config = ctx.config
        if args.key is None:
            self.mode = "all"
            return config.get_configs()
        if args.unset:
            config.unset_config(args.key)
            config.save_config()
            self.mode = "unset"
            return {args.key: config.get_config(args.key)}
        if args.value is None:
            self.mode = "get"
            return config.get_config(args.key)
        value = args.value
        if args.key in CHOICES and args.key not in BOOLEAN_FIELDS and value.lower() not in CHOICES[args.key]:
            raise OmgException(f"Unknown value '{value}' for {args.key}. Choose one of: {', '.join(CHOICES[args.key])}")
        if args.key in CHOICES:
            value = value.lower()
        if args.key in BOOLEAN_FIELDS:
            value = value.lower() in ("1", "true", "yes", "on")
        config.set_config(args.key, value)
        config.save_config()
        self.mode = "set"
        self.key = args.key
        return {args.key: value}

    def render(self, ctx, result):
        if self.mode == "get":
            print(result)
        elif self.mode == "all":
            lines = key_values([(None, key, style(str(value), fg="peach" if key == "theme" else "text"))
                                for key, value in sorted(result.items())])
            lines += ["", f"{muted('palette')}  {' '.join(style('██', fg=name) for name in ACCENTS)}",
                      muted(f"flavours: {', '.join(FLAVOURS)}")]
            print()
            print(panel(lines, title="omg config", footer=ctx.config.CONFIG_PATH))
            print()
        else:
            for key, value in result.items():
                LOG(f"{style(key, fg='mauve')} set to {pill(str(value), color='peach')}", level="success")


COMMAND = ConfigCommand()
