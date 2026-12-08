import json
from functools import lru_cache
from pathlib import Path
from typing import Any


QUICK_ACTIONS_PATH = Path(__file__).resolve().parents[1] / "data" / "quick_actions.json"


@lru_cache(maxsize=1)
def get_quick_actions_config() -> dict[str, Any]:
    try:
        with QUICK_ACTIONS_PATH.open(encoding="utf-8") as config_file:
            config = json.load(config_file)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Unable to load quick actions configuration: {exc}") from exc

    actions = config.get("actions")
    if not isinstance(actions, list) or not all(
        isinstance(action, dict) and isinstance(action.get("id"), str)
        for action in actions
    ):
        raise RuntimeError("Quick actions configuration must contain actions with string ids")
    if len({action["id"] for action in actions}) != len(actions):
        raise RuntimeError("Quick actions configuration contains duplicate ids")
    return config


def load_quick_actions_config() -> None:
    get_quick_actions_config()


def get_quick_action(action_id: str) -> dict[str, Any] | None:
    return next(
        (action for action in get_quick_actions_config()["actions"] if action["id"] == action_id),
        None,
    )
