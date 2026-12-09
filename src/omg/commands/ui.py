import sys

from omg.core.command import Command
from omg.core.exceptions import OmgException


class UiCommand(Command):
    name = "ui"
    icon = "window"
    group = "workspace"
    order = 5
    help = "Full screen interface"
    description = ("omg ui opens a full screen dashboard: every repository with its status, details,\n"
                   "recent commits, and keys to fetch (f/F), pull (p/P), filter (/), edit (e), open in\n"
                   "the browser (o) and jump into a repository (enter, with `omg init`).\n"
                   "Needs Textual: pip install 'omg[ui]'.")
    examples = ["omg ui"]

    def run(self, ctx, args):
        try:
            from omg.ui.app import OmgApp
        except ImportError as error:
            raise OmgException(f"omg ui needs Textual ({error.name} is missing): pip install 'omg[ui]'")
        import os
        path = OmgApp(ctx).run()
        if path and os.environ.get("OMG_CD_FILE"):
            # the shell integration changes directory once omg exits
            with open(os.environ["OMG_CD_FILE"], "w") as file:
                file.write(path)
        elif path:
            print(path)
        return None

    def render(self, ctx, result):
        pass


COMMAND = UiCommand()
