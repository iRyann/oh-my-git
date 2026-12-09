import shlex
import subprocess
import webbrowser

import omg.core.config
from omg.core.command import Command
from omg.core.exceptions import OmgException
from omg.core.git import web_url
from omg.core.tui.colors import style
from omg.core.tui.components import LOG


def open_in_browser(url: str) -> None:
    browser = omg.core.config.get_config("prefered-web_browser")
    if browser:
        # the url is a separate argument: it is never interpreted by a shell
        try:
            subprocess.Popen(shlex.split(browser) + [url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        except OSError as error:
            raise OmgException(f"Could not start '{browser}': {error.strerror}. "
                               f"Change it with 'omg config prefered-web_browser <command>'")
    elif not webbrowser.open(url):
        raise OmgException("No web browser found. Set one with 'omg config prefered-web_browser <command>'")


class OriginCommand(Command):
    name = "origin"
    icon = "origin"
    group = "workspace"
    order = 30
    help = "Open / show the remote origin"
    description = "omg origin shows or opens (in your preferred web browser) the origin of a repository."
    repo_args = "one"
    json_capable = True

    def configure(self, parser):
        parser.add_argument("repository_alias", nargs="?", default=".", metavar="REPO", help="alias or path (default: here)")
        parser.add_argument("-s", "--show", action="store_true", help="only show the origin, without opening it")

    def run(self, ctx, args):
        alias, repository = ctx.repository(args.repository_alias)
        if not repository["origin"]:
            raise OmgException("This repository has no origin.")
        self.show = args.show or ctx.json
        return {"alias": alias, "origin": repository["origin"], "url": web_url(repository["origin"])}

    def render(self, ctx, result):
        if self.show:
            print(result["origin"])
            return
        LOG(f"Opening {style(result['url'], fg='sapphire', underline=True)}")
        open_in_browser(result["url"])


COMMAND = OriginCommand()
