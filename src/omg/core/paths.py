"""Filesystem locations used by omg.

Everything lives under OMG_HOME (default: ~/.omg). Paths are computed on demand so
that tests (and users) can point OMG_HOME elsewhere at any time.
"""
import os


def omg_home() -> str:
    return os.path.abspath(os.path.expanduser(os.environ.get("OMG_HOME") or os.path.join("~", ".omg")))


def ensure_home() -> str:
    home = omg_home()
    os.makedirs(home, exist_ok=True)
    return home


def config_path() -> str:
    return os.path.join(omg_home(), "config.json")


def repositories_path() -> str:
    return os.path.join(omg_home(), "repositories.json")


def plugins_dir() -> str:
    return os.path.join(omg_home(), "plugins")


def trusted_scripts_path() -> str:
    return os.path.join(omg_home(), "trusted-scripts.json")
