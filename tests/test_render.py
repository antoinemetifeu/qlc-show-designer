from pathlib import Path

import pytest

from qlc_show_designer.plan.schema import Position
from qlc_show_designer.render import BASE_COLORS, look_values, parse_color, scale_intensity
from qlc_show_designer.rig.fixture_def import Capability, ChannelDef, FixtureDef, parse_fixture_def
from qlc_show_designer.rig.model import Fixture
from real_library import real_library_dir

QXF = Path(__file__).parent / "data" / "qxf"
LIBRARY = real_library_dir() or Path("/nonexistent")


def make(kinds, fdef=None, caps=None):
    caps = caps or {}
    channels = [ChannelDef(k, k, caps.get(i, [])) for i, k in enumerate(kinds)]
    return Fixture(1, "f", "m", "x", "m", 0, 0, channels, set(), definition=fdef)


def from_qxf(name):
    fdef = parse_fixture_def(QXF / name)
    mode = next(iter(fdef.modes))
    return Fixture(1, "f", "m", "x", mode, 0, 0, fdef.modes[mode], set(), definition=fdef)


def test_reexports():
    assert BASE_COLORS["red"] == (255, 0, 0)
    assert parse_color("#ff0000", {}) == (255, 0, 0)


def test_rgb_par_scaled_by_intensity():
    fx = make(["red", "green", "blue"])
    assert look_values(fx, (255, 100, 0), 0.5) == {0: 128, 1: 50, 2: 0}


def test_rgb_with_dimmer_keeps_colour_full():
    fx = make(["dimmer", "red", "green", "blue"])
    assert look_values(fx, (255, 100, 0), 0.5) == {0: 128, 1: 255, 2: 100, 3: 0}


def test_no_colour_is_white_at_intensity():
    assert look_values(make(["red", "green", "blue"]), None, 0.5) == {0: 128, 1: 128, 2: 128}


def test_dimmer_only_fixture():
    assert look_values(make(["dimmer"]), (255, 0, 0), 0.25) == {0: 64}


def test_rgbw_white_extraction():
    fx = make(["red", "green", "blue", "white"])
    assert look_values(fx, (255, 200, 100), 1.0) == {0: 155, 1: 100, 2: 0, 3: 100}
    assert look_values(fx, (255, 255, 255), 1.0) == {0: 0, 1: 0, 2: 0, 3: 255}


def test_amber_for_warm_colours_only():
    fx = make(["red", "green", "blue", "amber"])
    assert look_values(fx, (255, 160, 0), 1.0) == {0: 95, 1: 0, 2: 0, 3: 160}
    assert look_values(fx, (0, 255, 0), 1.0)[3] == 0
    assert look_values(fx, (255, 0, 255), 1.0)[3] == 0


def test_uv_heuristic():
    fx = make(["red", "green", "blue", "uv"])
    assert look_values(fx, (150, 0, 255), 1.0)[3] == 255
    assert look_values(fx, (255, 0, 0), 1.0)[3] == 0


def test_cmy():
    fx = from_qxf("Test-CMY.qxf")
    out = look_values(fx, (255, 100, 0), 1.0)
    kinds = {i: c.kind for i, c in enumerate(fx.channels)}
    by_kind = {kinds[i]: v for i, v in out.items()}
    assert by_kind == {"cyan": 0, "magenta": 155, "yellow": 255, "dimmer": 255}


def test_wheel_nearest_slot_and_open_default():
    fx = from_qxf("Test-WheelStrobe.qxf")
    idx = {c.kind: i for i, c in enumerate(fx.channels)}
    assert look_values(fx, (250, 10, 10), 1.0)[idx["color_wheel"]] == 14  # red slot 10-19
    assert look_values(fx, (0, 0, 255), 1.0)[idx["color_wheel"]] == 34
    assert look_values(fx, None, 1.0)[idx["color_wheel"]] == 4  # white slot 0-9
    assert look_values(fx, (255, 255, 255), 1.0)[idx["color_wheel"]] == 4


def test_shutter_open_default_and_strobe():
    fx = from_qxf("Test-WheelStrobe.qxf")
    s = next(i for i, c in enumerate(fx.channels) if c.kind == "strobe")
    assert look_values(fx, None, 1.0)[s] == 0
    # 1..20 Hz over 11..255: 6 Hz -> 11 + 5/19*244 = 75.2
    assert look_values(fx, None, 1.0, strobe_hz=6, max_hz=8)[s] == 75
    # capped by max_hz
    assert look_values(fx, None, 1.0, strobe_hz=15, max_hz=8)[s] == look_values(fx, None, 1.0, strobe_hz=8, max_hz=8)[s]
    # capped at 20 Hz
    assert look_values(fx, None, 1.0, strobe_hz=50, max_hz=100)[s] == 255


def test_shutter_open_by_preset_or_label_else_zero():
    caps = {0: [Capability(0, 20, label="Shutter Open"), Capability(21, 255, preset="StrobeSlowToFast")]}
    fx = make(["strobe"], caps=caps)
    assert look_values(fx, None, 1.0) == {0: 0}
    assert look_values(fx, None, 1.0, strobe_hz=10, max_hz=20) == {0: 99}  # 21 + 10/30 * 234
    preset = {0: [Capability(0, 9, label="x"), Capability(10, 20, preset="ShutterOpen"), Capability(21, 255, preset="StrobeSlowToFast")]}
    assert look_values(make(["strobe"], caps=preset), None, 1.0) == {0: 10}


def test_shutter_without_open_value_is_never_a_strobing_value():
    # No capabilities, or only strobing ranges: 0, never 255.
    assert look_values(make(["strobe"]), None, 1.0) == {0: 0}
    only_strobe = {0: [Capability(0, 9, label="No function"), Capability(10, 255, preset="StrobeSlowToFast")]}
    assert look_values(make(["strobe"], caps=only_strobe), None, 1.0) == {0: 0}  # "No function" is a real open value
    for caps in (
        [Capability(0, 255, preset="StrobeRandom")],
        [Capability(0, 255, preset="StrobeRandomSlowToFast")],
        [Capability(0, 255, label="")],
        [Capability(0, 255, label="Pulse opening slow to fast")],
        [Capability(0, 255, label="Random strobe")],
    ):
        assert look_values(make(["strobe"], caps={0: caps}), None, 1.0) == {0: 0}
    # a strobe request on a range that is not a recognised strobe preset stays at 0
    odd = {0: [Capability(0, 255, preset="StrobeRandom")]}
    assert look_values(make(["strobe"], caps=odd), None, 1.0, strobe_hz=5, max_hz=20) == {0: 0}


def test_no_strobe_label_counts_as_open():
    caps = {0: [Capability(0, 9, label="No strobe"), Capability(10, 255, preset="StrobeSlowToFast")]}
    assert look_values(make(["strobe"], caps=caps), None, 1.0) == {0: 0}
    caps = {0: [Capability(0, 30, label="Strobe"), Capability(31, 60, label="Off"), Capability(61, 255, preset="StrobeSlowToFast")]}
    assert look_values(make(["strobe"], caps=caps), None, 1.0) == {0: 31}


def test_strobe_without_ranges_maps_hz_linearly_over_30hz():
    fx = make(["strobe"])
    assert look_values(fx, None, 1.0, strobe_hz=10, max_hz=20) == {0: 85}
    assert look_values(fx, None, 1.0, strobe_hz=50, max_hz=8) == {0: 68}
    assert look_values(fx, None, 1.0, strobe_hz=50, max_hz=100) == {0: 170}  # 20 Hz ceiling over a 30 Hz span


@pytest.mark.skipif(not LIBRARY.is_dir(), reason="real fixture library unavailable")
def test_library_scan_ordinary_look_never_strobes():
    bad = []
    for path in sorted(LIBRARY.rglob("*.qxf")):
        try:
            fdef = parse_fixture_def(path)
        except Exception:
            continue
        for mode, chans in fdef.modes.items():
            fx = Fixture(1, "f", fdef.manufacturer, fdef.model, mode, 0, 0, chans, set(), definition=fdef)
            vals = look_values(fx, (255, 0, 0), 1.0)
            for i, ch in enumerate(chans):
                if ch.kind != "strobe":
                    continue
                v = vals[i]
                for cap in ch.capabilities:
                    if v == 0 or not cap.min <= v <= cap.max:
                        continue  # 0 is the least we can send: a 0 Hz range start is not a strobe
                    label = cap.label.lower()
                    harmless = cap.preset == "ShutterOpen" or any(w in label for w in ("open", "no ", "off", "null"))
                    strobing = cap.preset.startswith(("Strobe", "ShutterStrobe", "Pulse", "Random")) or any(
                        w in label for w in ("strobe", "pulse", "random")
                    )
                    if strobing and not harmless:
                        bad.append((fdef.manufacturer, fdef.model, mode, ch.name, v, cap.preset, cap.label))
    assert bad == []


def test_position_centre_and_bounds():
    fdef = FixtureDef("m", "x", "Moving Head", pan_max=540, tilt_max=270)
    fx = make(["pan", "pan_fine", "tilt"], fdef)
    out = look_values(fx, None, 1.0, Position(pan=0, tilt=0))
    assert (out[0] << 8 | out[1]) == round(0.5 * 65535)
    assert out[2] == 128
    out = look_values(fx, None, 1.0, Position(pan=270, tilt=-135))
    assert (out[0], out[1], out[2]) == (255, 255, 0)
    out = look_values(fx, None, 1.0, Position(pan=-1000, tilt=1000))
    assert (out[0], out[2]) == (0, 255)


def test_position_unknown_max_falls_back():
    fdef = FixtureDef("m", "x", "Moving Head")
    fx = make(["pan", "tilt"], fdef)
    out = look_values(fx, None, 1.0, Position(pan=270, tilt=135))
    assert out == {0: 255, 1: 255}


def test_scale_intensity_leaves_pan_tilt_and_shutter():
    fx = make(["dimmer", "pan", "tilt", "strobe", "red"])
    vals = {0: 200, 1: 128, 2: 128, 3: 0, 4: 255}
    assert scale_intensity(vals, fx, 0.5) == {0: 100, 1: 128, 2: 128, 3: 0, 4: 255}


def test_scale_intensity_without_dimmer_scales_colours():
    fx = make(["pan", "red", "green", "blue"])
    assert scale_intensity({0: 90, 1: 200, 2: 100, 3: 0}, fx, 0.5) == {0: 90, 1: 100, 2: 50, 3: 0}


def test_rock_rig_spot(rock_rig):
    spot = next(f for f in rock_rig.fixtures.values() if "Auro Spot 200" in f.model)
    out = look_values(spot, parse_color("red", {}), 1.0, Position(pan=0, tilt=0), strobe_hz=6)
    assert all(0 <= v <= 255 for v in out.values())
    assert out


def _hz_channel(*ranges):
    caps = [Capability(0, 4, preset="ShutterOpen", label="Open")]
    for lo, hi, a, b in ranges:
        caps.append(Capability(lo, hi, preset="StrobeFreqRange", res1=str(a), res2=str(b)))
    return make(["strobe"], caps={0: caps})


def _rate(lo, hi, a, b, value):
    """Real rate (Hz) of a DMX value inside the range lo..hi mapping a..b."""
    return a + (value - lo) / (hi - lo) * (b - a)


def test_strobe_ascending_range_never_faster_than_request():
    fx = _hz_channel((5, 255, 1, 20))
    for hz in (1, 3, 6, 9.5, 14, 20):
        v = look_values(fx, None, 1.0, strobe_hz=hz, max_hz=20)[0]
        assert _rate(5, 255, 1, 20, v) <= hz + 1e-9
        assert _rate(5, 255, 1, 20, v) > hz - 0.2


def test_strobe_descending_range_is_interpolated_in_its_real_direction():
    # Martin MAC 301 Wash: DMX 90..100 runs 30 -> 10 Hz
    fx = _hz_channel((90, 100, 30, 10))
    v = look_values(fx, None, 1.0, strobe_hz=20, max_hz=20)[0]
    assert v == 95  # 20 Hz is the middle
    v = look_values(fx, None, 1.0, strobe_hz=12, max_hz=20)[0]
    assert _rate(90, 100, 30, 10, v) <= 12
    # Showtec Dominator: 30 -> 0 Hz over 6..255
    fx = _hz_channel((6, 255, 30, 0))
    for hz in (1, 6, 12, 20):
        v = look_values(fx, None, 1.0, strobe_hz=hz, max_hz=20)[0]
        assert 6 <= v <= 255
        assert _rate(6, 255, 30, 0, v) <= hz + 1e-9


def test_strobe_request_below_every_range_gives_the_open_value():
    fx = _hz_channel((90, 100, 30, 10))
    assert look_values(fx, None, 1.0, strobe_hz=6, max_hz=20)[0] == 0  # open, not 30 Hz
    fx = _hz_channel((10, 255, 8, 20))
    assert look_values(fx, None, 1.0, strobe_hz=3, max_hz=20)[0] == 0


def test_strobe_picks_the_range_containing_the_request():
    fx = _hz_channel((10, 100, 1, 5), (101, 200, 6, 20))
    v = look_values(fx, None, 1.0, strobe_hz=10, max_hz=20)[0]
    assert 101 <= v <= 200
    assert _rate(101, 200, 6, 20, v) <= 10
    v = look_values(fx, None, 1.0, strobe_hz=5.5, max_hz=20)[0]
    assert 10 <= v <= 100  # between the ranges: the slower one's fast end
