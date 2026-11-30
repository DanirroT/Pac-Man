from src import PacMan, input_args
from src.inputs import ConfigError
import json
import sys


def main() -> int:
    try:
        args = input_args()
        game = PacMan(args)
        game.run_program()
        game.save_highscore()
    except ConfigError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1
    except (FileNotFoundError, json.JSONDecodeError):
        return 1
    return 0


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nProgram was forcefully stopped by the user.")
        exit(0)
