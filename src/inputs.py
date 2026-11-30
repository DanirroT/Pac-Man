import sys
import json
import logging
from typing import Any
from pathlib import Path
from pydantic import BaseModel, Field, field_validator, ValidationError
from src import Coordinates


logger = logging.getLogger(__name__)

MIN_LEVELS = 10  # the subject asks for at least 10 levels


class ConfigError(Exception):
    """
    Raised when config file cannot be used
    """


def default_levels(count: int = MIN_LEVELS) -> list[Coordinates]:
    return [Coordinates(20 + i, 15 + i // 2) for i in range(count)]


def ensure_min_levels(levels: list[Coordinates]) -> list[Coordinates]:
    if len(levels) >= MIN_LEVELS:
        return levels
    logger.warning("Config has %d level(s), adding default levels "
                   "to reach %d", len(levels), MIN_LEVELS)
    return levels + default_levels()[len(levels):]


class PMArgs(BaseModel):
    highscore_filename: str = Field(min_length=1)
    # levels: list[Coordinates] = Field(min_length=10)
    # levels: list[Coordinates] = Field()
    levels: list[Coordinates] = Field(default_factory=default_levels)
    lives: int = Field(gt=0)
    pacgum: int = Field(gt=0)
    points_per_pacgum: int = Field(gt=0)
    points_per_super_pacgum: int = Field(gt=0)
    points_per_ghost: int = Field(gt=0)
    seed: int
    level_max_time: int = Field(gt=0)

    @field_validator("levels")
    @classmethod
    def _min_levels(cls, levels: list[Coordinates]) -> list[Coordinates]:
        """
        Add default levels when config has fewer than 10
        """
        return ensure_min_levels(levels)


def get_from_json_file(file_path: str | Path,
                       encoding: str | None = None) -> Any:

    try:
        with open(file_path, encoding=encoding) as file_obj:
            output = json.load(file_obj)
    except FileNotFoundError:
        print(f"File '{file_path}' not found. "
              "Please create the file and try again.")
        raise
    except OSError:
        print(f"File '{file_path}' is not accessible. "
              "Please check File Permissions.")
        raise FileNotFoundError
    except json.JSONDecodeError as e:
        print(f"File '{file_path}' is not valid JSON.", e, sep="\n")
        raise

    return output


CONFIG_DEFAULTS: dict[str, Any] = {
    "highscore_filename": "highscore.json",
    "levels": default_levels(),
    "lives": 3,
    "pacgum": 42,
    "points_per_pacgum": 10,
    "points_per_super_pacgum": 50,
    "points_per_ghost": 200,
    "seed": 42,
    "level_max_time": 90,
}


CONFIG_LIMITS: dict[str, tuple[int, int]] = {
    "lives": (1, 99),
    "pacgum": (1, 1000),
    "points_per_pacgum": (1, 100000),
    "points_per_super_pacgum": (1, 100000),
    "points_per_ghost": (1, 100000),
    "level_max_time": (1, 3600),
}


###
def remove_com(text: str) -> str:
    return "\n".join(
        "" if line.lstrip().startswith(("#", "//")) else line
        for line in text.splitlines())


def load_config(file_path: str | Path) -> dict[str, Any]:
    try:
        with open(file_path, encoding="utf-8-sig") as file_item:
            text = file_item.read()
    except FileNotFoundError:
        raise ConfigError(f"config file '{file_path}' not found") from None
    except UnicodeDecodeError:
        raise ConfigError(
            f"config file '{file_path}' is not correct file type"
                ) from None
    except OSError as a:
        raise ConfigError(
            f"cannot read config file '{file_path}': {a.strerror}"
                ) from a

    try:
        data = json.loads(remove_com(text))
    except json.JSONDecodeError as a:
        raise ConfigError(
            f"Config file '{file_path} is not a valid Json "
            f"(line {a.lineno}, column {a.colno}): {a.msg}"
            ) from a
    if not isinstance(data, dict):
        raise ConfigError(
            f"Config file '{file_path}' must contain a Json object"
            )
    return data


def _as_int(value: Any) -> int | None:
    """Return value as an int if it is a whole number (a bool is not)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _clean_number(name: str, value: Any) -> int:
    """
    Return a valid value for a numeric key: default or clamped
    """
    default = int(CONFIG_DEFAULTS[name])
    number = _as_int(value)
    if number is None:
        logger.warning("Config: '%s' must be a whole number, got %r; "
                       "using %d", name, value, default)
        return default
    if name in CONFIG_LIMITS:
        low, high = CONFIG_LIMITS[name]
        clamped = min(max(number, low), high)
        if clamped != number:
            logger.warning("Config: '%s' must be between %d and %d, got %d; "
                           "using %d", name, low, high, number, clamped)
        return clamped
    return number


def _clean_filename(value: Any) -> str:
    """
    Return a usable highscore file name, or the default
    """
    default = str(CONFIG_DEFAULTS["highscore_filename"])
    if isinstance(value, str) and value.strip():
        return value
    logger.warning("Config: 'highscore_filename' must be a non-empty text, "
                   "got %r; using %r", value, default)
    return default


def _clean_levels(value: Any) -> list[Coordinates]:
    """
    Keep the valid [width, height] pairs and complete them to 10 levels
    """
    if not isinstance(value, list):
        logger.warning("Config: 'levels' must be a list of [width, height] "
                       "pairs; using the default levels")
        return default_levels()
    levels: list[Coordinates] = []
    for position, entry in enumerate(value, start=1):
        pair = ([_as_int(n) for n in entry]
                if isinstance(entry, list) and len(entry) == 2 else [])
        if len(pair) == 2 and pair[0] is not None and pair[1] is not None:
            levels.append(Coordinates(pair[0], pair[1]))
        else:
            logger.warning("Config: level %d (%r) is not a [width, height] "
                           "pair of whole numbers; skipped", position, entry)
    return ensure_min_levels(levels)


def parse_data(raw: dict[str, Any]) -> dict[str, Any]:
    clean: dict[str, Any] = {}
    for name, default in CONFIG_DEFAULTS.items():
        if name not in raw:
            logger.warning("Config: missing key '%s', using the default",
                           name)
            clean[name] = list(default) if name == "levels" else default
        elif name == "levels":
            clean[name] = _clean_levels(raw[name])
        elif name == "highscore_filename":
            clean[name] = _clean_filename(raw[name])
        else:
            clean[name] = _clean_number(name, raw[name])
    return clean


def load_args(file_path: str | Path) -> PMArgs:
    parsed_data = parse_data(load_config(file_path))
    try:
        return PMArgs(**parsed_data)
    except ValidationError as a:
        raise ConfigError(f"invalid configuration: {a}") from a
###


def input_args() -> PMArgs:
    if len(sys.argv) != 2:
        print("Usage: python pac-man.py <config_file>")
        sys.exit(1)

    return load_args(sys.argv[1])
    # return PMArgs(**get_from_json_file(sys.argv[1]))
