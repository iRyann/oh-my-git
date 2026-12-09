"""Everything a command needs, built once in main() and passed to Command.run()."""
from functools import cached_property
from typing import List, Optional

import omg.core.config as config
import omg.core.git as git
import omg.core.repositories as repositories
from omg.core import hooks
from omg.core.selector import Selector, selector_from_args


class Context:
    def __init__(self, json: bool = False, profile: Optional[str] = None, debug: bool = False):
        self.json = json
        self.profile = profile      # forced profile (global --profile), None = resolved per repository
        self.debug = debug
        self.config = config
        self.repos = repositories
        self.git = git

    # services are created on first use
    @cached_property
    def status(self):
        import omg.services.status as status
        return status

    @cached_property
    def sync(self):
        import omg.services.sync as sync
        return sync

    @cached_property
    def profiles(self):
        from omg.services.profiles import ProfileService
        return ProfileService(forced=self.profile)

    @cached_property
    def forges(self):
        from omg.services.forges import ForgeService
        return ForgeService(self.profiles)

    @cached_property
    def vfs(self):
        from omg.services.vfs import VirtualRepositoryService
        return VirtualRepositoryService(self)

    def select(self, args_or_selector, default_all: bool = True) -> List[str]:
        selector = args_or_selector if isinstance(args_or_selector, Selector) else selector_from_args(args_or_selector)
        return selector.select(self.repos.get_repositories(), self.status.states, default_all=default_all)

    def repository(self, proxy: str = "."):
        """(alias, data) of the repository designated by an alias or a path inside it."""
        from omg.core.exceptions import RepositoryDoesNotExistsException
        from omg.core.tui.components import REPOSITORY_DOES_NOT_EXIST_MESSAGE
        alias = self.repos.resolve(proxy)
        if alias is None:
            raise RepositoryDoesNotExistsException(REPOSITORY_DOES_NOT_EXIST_MESSAGE(proxy))
        return alias, self.repos.get_repository(alias)

    def emit(self, event: str, **payload) -> None:
        hooks.emit(event, **payload)
