import json
import os

DEFAULT_CONFIG = {
    "prefered-shell": "/bin/bash",
    "prefered-editor": "vim",
    "prefered-web_browser": "google-chrome",
    # tui
    "theme": "mocha",        # catppuccin flavour: mocha, macchiato, frappe, latte
    "nerd-font": True,       # use Nerd Font glyphs (set to false for plain unicode)
}
DEFAUT_CONFIG = DEFAULT_CONFIG  # backward compatibility

OMG_DATA_PATH = os.path.join(os.path.expanduser("~"), ".omg")
CONFIG_PATH = os.path.join(OMG_DATA_PATH, "config.json")

# creating the ./omg directory if needed
if not os.path.isdir(OMG_DATA_PATH):
    os.mkdir(OMG_DATA_PATH)

# creating the ./omg/config.json if needed
if not os.path.isfile(CONFIG_PATH):
    open(CONFIG_PATH, "a").close()

# opening the file only once
with open(CONFIG_PATH, "r") as CONFIG_FILE:
    # parsing the json, creating the dict only once
    raw_json = CONFIG_FILE.read()
try:
    CONFIG = json.loads(raw_json)
except Exception:  # avoid crashing when the json is empty or wrong
    CONFIG = dict(DEFAULT_CONFIG)
    with open(CONFIG_PATH, "w") as CONFIG_FILE:
        CONFIG_FILE.write(json.dumps(CONFIG, indent=2))


def get_config(config_field: str):
    if config_field in CONFIG:
        return CONFIG[config_field]
    return DEFAULT_CONFIG.get(config_field, "")


def set_config(config_field: str, value) -> None:
    CONFIG[config_field] = value


def get_configs() -> dict:
    return {**DEFAULT_CONFIG, **CONFIG}


def save_config() -> None:
    with open(CONFIG_PATH, "w") as CONFIG_FILE:
        CONFIG_FILE.write(json.dumps(CONFIG, indent=2))
