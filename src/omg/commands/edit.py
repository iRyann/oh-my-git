from omg.core.tui.components import REPOSITORY_DOES_NOT_EXIST_MESSAGE
from omg.core.exceptions import RepositoryDoesNotExistsException
import omg.core.repositories
from typing import List
import omg.core.config
import argparse
from omg.core.tui.argparser import OmgArgumentParser
import sys
import os

def entrypoint(argv : List[str])->None:
    # init parser
    parser = OmgArgumentParser(
                        prog='omg edit',
                        description="omg edit opens a repository in your preferred editor (see `omg config prefered-editor`).",
                        epilog="See 'omg --help' to get further help")

    # add arguments
    parser.add_argument("repository_alias",help="select the repository by its alias",type=str,default=None)

    # parse argv
    args = parser.parse_args(argv)

    # fetch config
    prefered_editor = omg.core.config.get_config("prefered-editor")

    if omg.core.repositories.check_repository(args.repository_alias):
        os.chdir(omg.core.repositories.get_repository(args.repository_alias)["path"])
        os.system(f"{prefered_editor} .")
    else:
        raise RepositoryDoesNotExistsException(REPOSITORY_DOES_NOT_EXIST_MESSAGE(args.repository_alias))