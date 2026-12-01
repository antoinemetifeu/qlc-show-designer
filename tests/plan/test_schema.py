from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from qlc_show_designer.plan import colors, effects
from qlc_show_designer.plan.schema import Plan

PLAN = Path(__file__).parent.parent / "data" / "plans" / "rock_simple.yaml"


def test_round_trip():
    plan = Plan.model_validate(yaml.safe_load(PLAN.read_text()))
    again = Plan.model_validate(yaml.safe_load(yaml.safe_dump(plan.model_dump())))
    assert again == plan
    assert plan.rules.fallback_bpm == 100
    assert plan.songs[0].parts["verse"].level == 60
    assert plan.songs[0].parts["intro"].transition.type == "fade"


def test_defaults():
    p = Plan.model_validate(
        {"version": 1, "show": {"type": "dj_set"}, "songs": [{"id": "a", "title": "A", "audio": "a.wav", "parts": {"x": {}}}]}
    )
    part = p.songs[0].parts["x"]
    assert part.level == 70 and part.transition.type == "cut"
    assert p.show.dynamics.mode == "follow"


def test_extra_fields_forbidden():
    with pytest.raises(ValidationError):
        Plan.model_validate({"version": 1, "show": {"type": "x"}, "songs": [], "bogus": 1})


def test_effect_vocabulary():
    assert set(effects.EFFECTS) == {
        "static", "fade", "pulse", "chase", "color_cycle", "flash", "strobe", "sweep", "blackout",
    }
    assert effects.EFFECTS["strobe"].params["hz"].default == 4
    assert effects.EFFECTS["sweep"].params["amplitude"].default == 30
    assert effects.EFFECTS["sweep"].requires == {"pan_tilt"}
    text = effects.describe_effects()
    assert len(text.splitlines()) == 9
    assert "beats_per_color=4" in text


def test_parse_color():
    assert colors.BASE_COLORS["uv"] == (75, 0, 130)
    assert colors.parse_color("RED", {}) == (255, 0, 0)
    assert colors.parse_color("#00ff10", {}) == (0, 255, 16)
    assert colors.parse_color("Main", {"main": "#102030"}) == (16, 32, 48)
    assert colors.parse_color("hot", {"hot": "red"}) == (255, 0, 0)
    with pytest.raises(ValueError, match="unknown colour `puce`"):
        colors.parse_color("puce", {})
    with pytest.raises(ValueError, match="palette colour"):
        colors.parse_color("x", {"x": "nope"})


def test_default_strobe_cap_is_four_hz():
    from qlc_show_designer.plan.schema import Rules

    assert Rules().strobe_max_hz == 4
