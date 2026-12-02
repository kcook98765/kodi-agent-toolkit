"""Presentation timing shared by checked replay and live Kodi walkthroughs."""

from collections.abc import Callable
from dataclasses import dataclass, fields, replace
from time import sleep

from . import walkthrough


@dataclass(frozen=True)
class Pacing:
    navigation_ms: int = 230
    selection_ms: int = 1750
    dialog_ms: int = 850
    keyboard_ms: int = 1750
    confirmation_ms: int = 1750
    result_ms: int = 4200
    caption_chars_per_second: int = 20
    caption_detail: str = "meaningful"


PRESETS = {
    "concise": Pacing(170, 1500, 650, 1500, 1500, 2700, 24, "essential"),
    "standard": Pacing(),
    "beginner": Pacing(310, 2200, 1250, 2200, 2200, 5800, 16, "detailed"),
}
PHASES = {
    "selection": "selection_ms", "dialog": "dialog_ms", "keyboard-entry": "keyboard_ms",
    "keyboard-confirm": "confirmation_ms", "result": "result_ms", "navigation": "navigation_ms",
}
DETAILS = ("essential", "meaningful", "detailed")
LIMITS = {"navigation_ms": (100, 1500), "caption_chars_per_second": (10, 30)}


def resolve(value: dict | None = None) -> Pacing:
    if value is None:
        return PRESETS["standard"]
    if not isinstance(value, dict):
        raise TypeError("Pacing must be an object with a preset and optional overrides")
    preset = value.get("preset", "standard")
    if not isinstance(preset, str) or preset not in PRESETS:
        raise ValueError("Pacing preset must be concise, standard or beginner")
    overrides = {key: setting for key, setting in value.items() if key != "preset"}
    if overrides.keys() - {item.name for item in fields(Pacing)}:
        raise ValueError("Unknown walkthrough pacing override")
    for key, setting in overrides.items():
        if key == "caption_detail":
            if setting not in DETAILS:
                raise ValueError("Caption detail must be essential, meaningful or detailed")
        else:
            low, high = LIMITS.get(key, (500, 15000))
            if type(setting) is not int or not low <= setting <= high:
                raise ValueError(f"Invalid pacing override for {key}")
    return replace(PRESETS[preset], **overrides)


def visible_caption(step: dict, pacing: Pacing) -> str | None:
    if DETAILS.index(step.get("caption_detail", "essential")) <= DETAILS.index(pacing.caption_detail):
        return step.get("caption")
    return None


class Pacer:
    """Stamp the visible caption anchor and activation from the same recording clock."""

    def __init__(self, setting: Pacing, anchor: str | None = None, *,
                 wait: Callable[[float], None] = sleep):
        self.setting = setting
        self.anchor = anchor
        self.wait = wait

    def navigation(self) -> None:
        self.wait(self.setting.navigation_ms / 1000)

    def transition(self, before: dict, after: dict, *, render: bool) -> None:
        """Allow a newly verified window to settle before the next direction."""
        if render and before.get("window") != after.get("window"):
            self.wait(self.setting.dialog_ms / 1000)

    def show(self, step: dict, observe: walkthrough.Gui,
             dispatch: Callable[[], None] | None = None, *, render: bool = True) -> dict:
        phase = step["pause"]
        expected = step.get("before", step["expect"])
        actual = observe()
        if not walkthrough._matches(expected, actual):
            raise ValueError(f"GUI checkpoint failed for {step['id']} before presentation")
        if phase in {"dialog", "keyboard-entry"}:
            self.wait(self.setting.dialog_ms / 1000)
            actual = observe()
            if not walkthrough._matches(expected, actual):
                raise ValueError(f"GUI changed while {step['id']} rendered")
        event = {"id": step["id"], "observed": {key: actual[key] for key in expected}}
        if self.anchor is not None:
            event["ms"] = walkthrough.timestamp(self.anchor)
        hold_ms = max(getattr(self.setting, PHASES[phase]), step.get("hold_ms", 0))
        caption = visible_caption(step, self.setting)
        if render and caption:
            readable = round(1000 * len(caption) / self.setting.caption_chars_per_second)
            hold_ms = max(hold_ms, 1800, readable)
        self.wait(hold_ms / 1000 if render else .12)
        if dispatch is not None:
            actual = observe()
            if not walkthrough._matches(expected, actual):
                raise ValueError(f"GUI focus changed before activating {step['id']}")
            if self.anchor is not None:
                event["activation_ms"] = walkthrough.timestamp(self.anchor)
            dispatch()
        return event
