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
    """
    Remove lines that have # or // in beginning.
    Becomes empty line
    """
    lines = text.splitlines()
    result: list[str] = []

    for line in lines:
        if line.lstrip().startswith("#") or line.lstrip().startswith("//"):
            result.append("")
        else:
            result.append(line)

    return "\n".join(result)


def load_config(fp: str | Path) -> dict[str, Any]:
    """
    Read JSON config file (may contain comment lines)

    Args:
        file_path: Path of config file

    Returns:
        JSON object stored in file

    Raises:
        ConfigError:
        If file missing, unreadable, not valid JSON or not contain JSON object

    """
    try:
        with open(fp, encoding="utf-8-sig") as file_item:
            text = file_item.read()
    except FileNotFoundError:
        raise ConfigError(f"Config file {fp} not found") from None
    except UnicodeDecodeError:
        raise ConfigError(f"Config file {fp} not correct file type") from None
    except OSError as a:
        raise ConfigError(f"Cannot read config file {fp}: {a.strerror}") from a

    try:
        data: dict[str, Any] = json.loads(remove_com(text))
    except json.JSONDecodeError as a:
        raise ConfigError(
            f"Config file {fp} not a valid Json "
            f"(line {a.lineno}, column {a.colno}): {a.msg}"
            ) from a
    if not isinstance(data, dict):
        raise ConfigError(f"Config file {fp} must contain a Json object")
    return data


def _as_int(value: Any) -> int | None:
    """
    Return value as an int if it is a whole number (a bool is not)
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _clean_number(item: str, value: Any) -> int:
    """
    Return a valid value for a numeric key: default or clamped
    """
    default = int(CONFIG_DEFAULTS[item])
    number = _as_int(value)

    if number is None:
        logger.warning(
            f"Config: {item} must be a whole number,"
            f" got {value!r}; using {default}"
        )
        return default

    if item in CONFIG_LIMITS:
        a, b = CONFIG_LIMITS[item]
        if number < a:
            logger.warning(
                f"Config: {item} must be between {a} and {b}, "
                f"got {number}; using {a}"
            )
            return a

        if number > b:
            logger.warning(
                f"Config: {item} must be between {a} and {b}, "
                f"got {number}; using {b}"
            )
            return b
    return number


def _clean_filename(value: Any) -> str:
    """
    Return a usable highscore file name, or the default
    """
    default = str(CONFIG_DEFAULTS["highscore_filename"])

    if not isinstance(value, str) or not value.strip():
        logger.warning(
            "Config: 'highscore_filename' must be a non-empty text, "
            f"got {value!r}; using {default!r}"
        )
        return default

    return value


def _clean_levels(value: list[list[int]]) -> list[Coordinates]:
    """
    Keep the valid [width, height] pairs and complete them to 10 levels
    """
    if not isinstance(value, list):
        logger.warning(
            "Config: 'levels' must be list of [width, height]"
            " pairs; using the default"
        )
        return default_levels()

    levels: list[Coordinates] = []
    for position, entry in enumerate(value, start=1):
        if not isinstance(entry, list) or len(entry) != 2:
            logger.warning(
                f"Config: level {position} ({entry})"
                " is not a valid [width, height] pair; skipped"
            )
            continue

        width = _as_int(entry[0])
        height = _as_int(entry[1])
        if width is None or height is None:
            logger.warning(
                f"Config: level {position} ({entry}) must"
                " contain whole numbers; skipped"
            )
            continue

        levels.append(Coordinates(width, height))
    return ensure_min_levels(levels)


def parse_data(raw: dict[str, Any]) -> dict[str, Any]:
    """
    Build valid config from given file

    - Missing items get their default
    - Values of wrong type fall back to default
    - Out-of-range numbers are clamped
    - Unknown keys are ignored
    Every change logged as warning and game carries on

    Args:
        raw: The JSON object read from config file

    Returns:
        A dict with every key of ``CONFIG_DEFAULTS``, ready for PMArgs
    """

    clean: dict[str, Any] = {}
    for item, default in CONFIG_DEFAULTS.items():
        if item not in raw:
            logger.warning(f"Config: missing key '{item}', using the default")
            clean[item] = list(default) if item == "levels" else default
        elif item == "levels":
            clean[item] = _clean_levels(raw[item])
        elif item == "highscore_filename":
            clean[item] = _clean_filename(raw[item])
        else:
            clean[item] = _clean_number(item, raw[item])
    return clean


def load_args(file_path: str | Path) -> PMArgs:
    """Read, clean and validate config file

    Args:
        file_path: Path of config file

    Returns:
        Game settings

    Raises:
        ConfigError: If file cannot be used
    """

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
