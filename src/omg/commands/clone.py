from omg.core.tui.components import (
                                LOG,
                                LOG_WARNING,
                                LOG_ERROR,
                                LOG_SUCCESS,
                                ADDING_REPO_TO_REGISTER_MESSAGE,
                                REPOSITORY_NAME_ALREADY_EXISTS_MESSAGE,
                                NEW_REPOSITORY_NAME_QUESTION_ALIAS,
                                PROCEED_QUESTION_MESSAGE,
                                alias,
                                ask)
from omg.core.exceptions import RepositoryAlreadyExistsException
import omg.core.repositories
from typing import List
import omg.core.git
import argparse
from omg.core.tui.argparser import OmgArgumentParser
import os.path
import sys

def repository_name_from_url(url: str) -> str:
    """'git@github.com:me/my.github.io.git' -> 'my.github.io'."""
    name = url.rstrip("/").replace(":", "/").split("/")[-1]
    return name.removesuffix(".git") or "repository"


def entrypoint(argv : List[str])->None:
    # init parser
    parser = OmgArgumentParser(
                        prog='omg clone',
                        description='omg clone allows you to use basic cloning features of git,\nwhile performing additionnal treatments to include the cloned repository in the oh-my-git workflow',
                        epilog="See 'omg --help' to get further help")

    # add arguments
    parser.add_argument("remote_url",help="the url of the remote git repository to clone", type=str)
    parser.add_argument("-p","--path",help="set the path where the repository will be cloned",type=str)
    parser.add_argument("-a","--alias",help="set the the name of the repository",type=str)
    parser.add_argument("-t","--tags",help="set tags for the repository",nargs='*',type=str)

    # parse argv
    args = parser.parse_args(argv)
    
    # setting the default values
    default_name = repository_name_from_url(args.remote_url)
    if not args.path: args.path = default_name
    if not args.alias: args.alias = default_name
    
    # checking if the alias is available, handling the case if not
    while omg.core.repositories.check_repository(args.alias):
        LOG_WARNING(REPOSITORY_NAME_ALREADY_EXISTS_MESSAGE(args.alias))
        try:
            if not ask(PROCEED_QUESTION_MESSAGE):
                sys.exit(0)
            args.alias = input(NEW_REPOSITORY_NAME_QUESTION_ALIAS).strip() or args.alias
        except (EOFError, KeyboardInterrupt):
            print()
            sys.exit(1)

    # calling git to clone the repo
    error_code = omg.core.git.call(["clone", "--", args.remote_url, args.path])

    # exit with error 1 if 'git clone' failed
    if error_code != 0:
        LOG_ERROR(f"git clone failed for {args.remote_url}")
        sys.exit(1)

    # adding the repos to the register
    LOG(ADDING_REPO_TO_REGISTER_MESSAGE(args.remote_url, args.alias,args.tags))

    author = omg.core.git.get_author(args.path)
    
    omg.core.repositories.add_repository(args.alias,{
        "author": author,
        "origin": args.remote_url,
        "path" : os.path.realpath(args.path),
        "tags" : args.tags or [],
        "icons" : []
    })
    
    omg.core.repositories.save_repositories()
    LOG_SUCCESS(f"{alias(args.alias)} is ready. Try 'omg info {args.alias}'")
