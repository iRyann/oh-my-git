import shlex
import subprocess
import webbrowser
from typing import List

import omg.core.config
import omg.core.repositories
from omg.core.exceptions import OmgException, RepositoryDoesNotExistsException
from omg.core.git import web_url
from omg.core.tui.argparser import OmgArgumentParser
from omg.core.tui.components import LOG, REPOSITORY_DOES_NOT_EXIST_MESSAGE
from omg.core.tui.colors import style

DESCRIPTION = "open / show the remote origin"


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


def entrypoint(argv: List[str]) -> None:
    parser = OmgArgumentParser(
        prog='omg origin',
        description="omg origin shows or opens (in your preferred web browser) the origin of a repository.",
        epilog="See 'omg --help' to get further help")
    parser.add_argument("repository_alias", help="select the repository by its alias", nargs="?", type=str, default=".")
    parser.add_argument("-s", "--show", help="only show the origin in the terminal, without opening it",
                        action="store_true")
    args = parser.parse_args(argv)

    repository = omg.core.repositories.get_repository_from_proxy(args.repository_alias)
    if not repository:
        raise RepositoryDoesNotExistsException(REPOSITORY_DOES_NOT_EXIST_MESSAGE(args.repository_alias))
    if not repository["origin"]:
        raise OmgException("This repository has no origin.")

    if args.show:
        print(repository["origin"])
        return
    url = web_url(repository["origin"])
    LOG(f"Opening {style(url, fg='sapphire', underline=True)}")
    open_in_browser(url)
