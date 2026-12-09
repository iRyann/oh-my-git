"""Events: let users react to what omg does.

Shell hooks: an executable file $OMG_HOME/hooks/<event> receives the event payload as
JSON on stdin and in environment variables (OMG_EVENT, OMG_REPO, OMG_PATH).
Python hooks: entry points of the group "omg.hooks", called as hook(event, payload).

Events: post_clone, post_register, pre_pull, post_pull, post_fetch, profile_applied,
post_materialize.
"""
import json
import os
import subprocess
from importlib.metadata import entry_points
from typing import Any, Dict

from omg.core import paths


def _python_hooks():
    try:
        return list(entry_points(group="omg.hooks"))
    except TypeError:  # python < 3.10 API
        return entry_points().get("omg.hooks", [])


def emit(event: str, **payload: Any) -> None:
    from omg.core.tui.components import LOG_WARNING
    hook_path = os.path.join(paths.omg_home(), "hooks", event)
    if os.path.isfile(hook_path) and os.access(hook_path, os.X_OK):
        env = {**os.environ, "OMG_EVENT": event,
               "OMG_REPO": str(payload.get("alias", "")), "OMG_PATH": str(payload.get("path", ""))}
        try:
            result = subprocess.run([hook_path], input=json.dumps({"event": event, **payload}, default=str),
                                    text=True, env=env, cwd=payload.get("path") if os.path.isdir(str(payload.get("path", ""))) else None,
                                    timeout=300)
            if result.returncode != 0:
                LOG_WARNING(f"hook '{event}' exited with code {result.returncode}")
        except (OSError, subprocess.TimeoutExpired) as error:
            LOG_WARNING(f"hook '{event}' failed: {error}")
    for entry in _python_hooks():
        try:
            entry.load()(event, payload)
        except Exception as error:  # a broken plugin must not break omg
            LOG_WARNING(f"python hook '{entry.name}' failed on '{event}': {error}")
