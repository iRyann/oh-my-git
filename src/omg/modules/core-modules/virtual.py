from omg.core.tui.components import REPOSITORY_DOES_NOT_EXIST_MESSAGE,LOG_ERROR,LOG
from omg.core.tui.colors import blue
from omg.core.exceptions import RepositoryDoesNotExistsException
from omg.core.repositories import add_repository,save_repositories,check_repository
from typing import List
import omg.core.git as git
import argparse
import requests
import sys
import os

def add_virtual_repository(url : str):
    url_members = url.split("/")

    if len(url_members) > 1:    author = url_members[-2]
    else:   author = "Unknown"

    alias = url_members[-1]
    if alias[-4:] == ".git": alias = alias[:-4]

    while check_repository(alias):
        alias = f"{alias}-copy"

    add_repository(alias,{ 
        "author" : author, 
        "path" : None, 
        "origin" : url, 
        "tags" : [],
        "icons" : [],
        "virtual": True 
        }
    )

    return alias
        
def entrypoint(argv : List[str])->None:
    # init parser
    parser = argparse.ArgumentParser(
                        prog='omg virtual',
                        description="omg virtual allows you to manage repositories that are not on your disk",
                        epilog="See 'omg --help' to get further help")

    # add arguments
    parser.add_argument("--add",help="add a virtual repository from an url", type=str)
    parser.add_argument("--fetch-gh-starred",help="add starred repositories from github user",metavar="<github_username>", type=str)

    # parse argv
    args = parser.parse_args(argv)

    # fetch config
    if args.add and git.check_if_url_is_repository(args.add):

        alias = add_virtual_repository(args.add)

        save_repositories()

        print(f"added the virtual repository '{args.add}' as '{alias}'")


    if args.fetch_gh_starred:
        response = requests.get(f"https://api.github.com/users/{args.fetch_gh_starred}/starred")

        aliases = []
        added = []
        
        if response.status_code == 200:
            starred_repositories = response.json()  
            for repository in starred_repositories:
                added.append(repository["html_url"])
                aliases.append(add_virtual_repository(repository["html_url"]))

            save_repositories()

            LOG(f"Added {len(added)} starred repositories")
            for i in range(len(added)):
                print(f"Added '{added[i]}' as '{blue(aliases[i])}'")



        else:
            LOG_ERROR(f"An error occured while fetching the github api : code {response.status_code}.")

        # if args.remove:
        #     if args.remove in repository["icons"]:
        #         repository["icons"].remove(args.remove)
        #     else:
        #         # looking for the repository alias
        #         repository_name = next((repository_name
        #             for repository_name, repository_candidate in omg.core.repositories.get_repositories().items()
        #             if repository_candidate == repository)
        #             , None)

        #         LOG_ERROR(f"The icon '{args.remove}' is not one of the repository '{repository_name}'")
        #         sys.exit(1)


    # else:
    #     raise RepositoryDoesNotExistsException(REPOSITORY_DOES_NOT_EXIST_MESSAGE(args.repository_proxy))