"""User settings (~/.omg/config.json), loaded lazily."""
from typing import Any, Dict, Optional

from omg.core import paths, store

DEFAULT_CONFIG = {
    "prefered-shell": "/bin/bash",
    "prefered-editor": "vim",
    "prefered-web_browser": "",  # empty: use the system default browser
    # tui
    "theme": "mocha",        # catppuccin flavour: mocha, macchiato, frappe, latte
    "nerd-font": True,       # use Nerd Font glyphs (set to false for plain unicode)
    # cloning
    "clone-root": "",        # where `omg clone` puts repositories (empty: current directory)
    "clone-layout": "flat",  # flat: <root>/<repo>   host: <root>/<host>/<owner>/<repo>
    "clone-protocol": "ssh", # protocol used to expand shortcuts such as gh:owner/repo
}
DEFAUT_CONFIG = DEFAULT_CONFIG  # backward compatibility

_CONFIG: Optional[Dict[str, Any]] = None


def _load() -> Dict[str, Any]:
    global _CONFIG
    if _CONFIG is None:
        data = store.read_json(paths.config_path(), {})
        _CONFIG = data if isinstance(data, dict) else {}
    return _CONFIG


def reset() -> None:
    """Forget the cached configuration (used by tests)."""
    global _CONFIG
    _CONFIG = None


def get_config(config_field: str):
    config = _load()
    if config_field in config:
        return config[config_field]
    return DEFAULT_CONFIG.get(config_field, "")


def set_config(config_field: str, value) -> None:
    _load()[config_field] = value


def unset_config(config_field: str) -> None:
    _load().pop(config_field, None)


def get_configs() -> dict:
    return {**DEFAULT_CONFIG, **_load()}


def save_config() -> None:
    paths.ensure_home()
    store.write_json(paths.config_path(), _load())


def __getattr__(name: str):
    # backward compatibility: CONFIG / CONFIG_PATH used to be module constants
    if name == "CONFIG":
        return _load()
    if name == "CONFIG_PATH":
        return paths.config_path()
    if name == "OMG_DATA_PATH":
        return paths.omg_home()
    raise AttributeError(name)
