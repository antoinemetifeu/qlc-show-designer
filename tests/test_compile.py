import re
import shutil
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
import yaml

from qlc_show_designer.audio.analysis import SongAnalysis
from qlc_show_designer.audio.structure import Section
from qlc_show_designer.compile import BuildReport, compile_project
from qlc_show_designer.manifest import Manifest
from qlc_show_designer.plan.schema import Plan, Position
from qlc_show_designer.plan.validate import validate_plan
from qlc_show_designer.project import Companion
from qlc_show_designer.qlc.workspace import Workspace, q
from qlc_show_designer.rig.library import FixtureLibrary
from qlc_show_designer.rig.model import build_rig
from real_library import have_real_library

ROOT = Path(__file__).parent.parent
PLANS = Path(__file__).parent / "data" / "plans"

POSITIONS = {
    "audience": {"Lyres": Position(pan=0, tilt=-30), "Lyres beam": Position(pan=0, tilt=-20)},
    "sky": {"Lyres beam": Position(pan=0, tilt=60)},
}
SETUPS = {  # plan -> (rig, song id, part names, part edges)
    "rock_full": ("rock", "anthem", ["intro", "verse", "chorus", "outro"], [0, 10, 30, 50, 60]),
    "dj_full": ("dj", "club", ["intro", "build", "drop", "outro"], [0, 10, 30, 50, 60]),
    "acoustic": ("rock", "ballad", ["intro", "verse", "chorus", "outro"], [0, 10, 30, 50, 60]),
}


@pytest.fixture(scope="module")
def lib() -> FixtureLibrary:
    if not have_real_library():
        pytest.skip("real fixture library unavailable (install QLC+ or set QSD_FIXTURE_DIRS)")
    return FixtureLibrary()


def make_analysis(names, edges, duration=60.0, tempo=120.0) -> SongAnalysis:
    beats = [i * 0.5 for i in range(int(duration / 0.5))] if tempo > 0 else []
    return SongAnalysis(
        path="song.wav", duration=duration, tempo=tempo, beats=beats, downbeats=beats[::4],
        sections=[Section(label=n, start=a, end=b) for n, a, b in zip(names, edges, edges[1:])],
        energy=[0.5] * len(beats), onsets=[b + 0.25 for b in beats[::3]], kicks=beats[::2],
        structure_source="librosa",
    )


def write_wav(path: Path, seconds: float) -> Path:
    sf.write(path, np.zeros(int(seconds * 8000), dtype=np.int16), 8000, subtype="PCM_16")
    return path


class Setup:
    def __init__(self, tmp: Path, name: str, raw: dict | None = None, tempo=120.0, audio_s=60.0, folder="show"):
        rig, self.song, names, edges = SETUPS[name]
        self.raw = raw if raw is not None else load_raw(name)
        self.dir = tmp / folder
        self.dir.mkdir(parents=True, exist_ok=True)
        self.project = self.dir / f"{rig}.qxw"
        shutil.copy(ROOT / "examples" / "rigs" / f"{rig}.qxw", self.project)
        audio = self.raw["songs"][0]["audio"]
        write_wav(self.dir / audio, audio_s)
        self.analyses = {self.song: make_analysis(names, edges, tempo=tempo)}

    @property
    def plan(self) -> Plan:
        return Plan.model_validate(self.raw)

    def build(self, lib) -> BuildReport:
        return compile_project(self.project, self.plan, None, self.analyses, POSITIONS, library=lib)

    def ws(self) -> Workspace:
        return Workspace.load(self.project)

    def manifest(self) -> Manifest:
        return Manifest.load(Companion(self.project).manifest_path)

    def fn(self, key: str):
        return self.ws().function_element(self.manifest().entries[key].function_id)

    def show(self):
        return self.fn(f"{self.song}/show")

    def tracks(self) -> dict[str, list[tuple[int, int, int]]]:
        return {
            t.get("Name"): [(int(sf_.get("ID")), int(sf_.get("StartTime")), int(sf_.get("Duration")))
                            for sf_ in t.findall(q("ShowFunction"))]
            for t in self.show().findall(q("Track"))
        }


def load_raw(name: str) -> dict:
    return yaml.safe_load((PLANS / f"{name}.yaml").read_text())


def scene_values(el) -> dict[int, dict[int, int]]:
    out = {}
    for fv in el.findall(q("FixtureVal")):
        nums = [int(x) for x in (fv.text or "").split(",") if x]
        out[int(fv.get("ID"))] = dict(zip(nums[::2], nums[1::2]))
    return out


def chaser_steps(el) -> list[tuple[int, int, int, int]]:
    return [(int(s.text), int(s.get("FadeIn")), int(s.get("Hold")), int(s.get("FadeOut")))
            for s in el.findall(q("Step"))]


def lit(scene, dimmer_ch=0) -> set[int]:
    return {fid for fid, chans in scene_values(scene).items() if chans.get(dimmer_ch, 0) > 0}


# --- the three plans -----------------------------------------------------------------------


def test_rock_full_builds(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    problems = validate_plan(s.raw, build_rig(s.project, lib), s.analyses, POSITIONS)
    assert [p for p in problems if p.severity == "error"] == []
    assert any(p.severity == "warning" for p in problems)  # strobe 12 Hz > 8: a plan with only warnings
    report = s.build(lib)
    assert report.errors == []
    assert report.shows == {"anthem": "AI/anthem/Anthem"}
    m = s.manifest()
    assert report.created == len(m.entries) and report.reused == 0
    ws = s.ws()
    types = {t for _, t, _ in ws.functions()}
    assert {"Scene", "Chaser", "EFX", "Audio", "Show"} <= types
    for key, entry in m.entries.items():
        el = ws.function_element(entry.function_id)
        assert el is not None and el.get("Path").startswith("AI/anthem"), key
    assert s.fn("anthem/verse/Face/static").get("Path") == "AI/anthem/verse"
    assert s.fn("anthem/verse/Contres/chase").get("Name") == "Contres – chase"
    assert s.fn("anthem/verse/Contres/chase/step-3").get("Name") == "Contres – chase step 3"
    show = s.show()
    assert (show.get("Path"), show.get("Name"), show.get("Type")) == ("AI/anthem", "Anthem", "Show")
    names = list(s.tracks())
    assert names[0] == "Audio"
    assert {"Face", "Contres", "Lyres", "Blinders", "Strobe", "Accents", "Face – pulse", "Lyres – sweep"} <= set(names)
    assert list(s.dir.glob("rock.*.bak.qxw"))  # backup before writing


def test_dj_full_builds(tmp_path, lib):
    s = Setup(tmp_path, "dj_full")
    problems = validate_plan(s.raw, build_rig(s.project, lib), s.analyses, POSITIONS)
    assert [p for p in problems if p.severity == "error"] == []
    report = s.build(lib)
    assert report.errors == [] and report.shows == {"club": "AI/club/Club track"}
    assert not any("Strobes" in w and "definition" in w for w in report.warnings)  # strobes resolve in QLC+
    efx = s.fn("club/build/Lyres beam/sweep")
    assert efx.findtext(q("Algorithm")) == "Line"
    assert int(efx.find(q("Speed")).get("Duration")) == 4 * 4 * 500
    # center_out: the two middle bars first, then the outer ones
    chaser = s.fn("club/build/Barres pixel/chase")
    steps = chaser_steps(chaser)
    assert len(steps) == 2 and steps[0][2] == 250  # half_beat at 120 BPM
    ws = s.ws()
    assert lit(ws.function_element(steps[0][0])) == {7, 8}
    assert lit(ws.function_element(steps[1][0])) == {6, 9}
    cycle = chaser_steps(s.fn("club/build/Uplights/color_cycle"))
    assert len(cycle) == 3 and all(st[2] == 2000 for st in cycle)
    # flash on downbeats: one item per downbeat of the drop on a dedicated track
    tracks = s.tracks()
    starts = [st for _, st, _ in tracks["Barres pixel – flash"]]
    assert starts == [30000 + 2000 * i for i in range(10)]


def test_acoustic_is_restrained(tmp_path, lib):
    s = Setup(tmp_path, "acoustic")
    problems = validate_plan(s.raw, build_rig(s.project, lib), s.analyses, POSITIONS)
    assert problems == []
    report = s.build(lib)
    assert report.errors == []
    ws = s.ws()
    rig = build_rig(s.project, lib)
    m = s.manifest()
    assert not any("strobe" in k for k in m.entries)
    for key, entry in m.entries.items():
        el = ws.function_element(entry.function_id)
        if el.get("Type") != "Scene":
            continue
        for fid, chans in scene_values(el).items():
            fx = rig.fixtures[fid]
            for ch, v in chans.items():
                if fx.channels[ch].kind == "dimmer":
                    assert v <= round(255 * 0.45), key
                if fx.channels[ch].kind == "strobe":
                    assert v == 0, key  # never strobing
                if fx.definition is not None and fx.definition.type.lower() == "strobe":
                    assert v == 0, key  # strobe-only fixtures stay dark


# --- translation rules ---------------------------------------------------------------------


def test_level_scales_intensity(tmp_path, lib):
    values = {}
    for level in (100, 30):
        raw = load_raw("rock_full")
        raw["songs"][0]["parts"]["verse"]["level"] = level
        s = Setup(tmp_path, "rock_full", raw, folder=f"l{level}")
        s.build(lib)
        values[level] = scene_values(s.fn("anthem/verse/Face/static"))[0][0]  # Face 1 dimmer
    assert values[100] == 255
    assert values[30] == round(255 * 0.3)


def test_chase_left_right_follows_x(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    text = s.project.read_text(encoding="utf-8")
    text = text.replace('<FxItem ID="2" XPos="1000"', '<FxItem ID="2" XPos="9500"')
    s.project.write_text(text, encoding="utf-8")
    s.build(lib)
    ws = s.ws()
    steps = chaser_steps(s.fn("anthem/verse/Contres/chase"))
    order = [lit(ws.function_element(sid)) for sid, *_ in steps]
    assert order == [{3}, {4}, {5}, {6}, {7}, {2}]
    assert all(hold == 500 for _, _, hold, _ in steps)


def test_strobe_capped_and_static_never_strobes(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    report = s.build(lib)
    assert any("capped to 8 Hz" in w for w in report.warnings)
    strobe = scene_values(s.fn("anthem/chorus/Strobe/strobe"))[14]
    assert strobe[0] == 68  # channel without capabilities: 0-30 Hz assumed over 0-255, never above the request
    look = scene_values(s.fn("anthem/verse/look/Strobe"))[14]
    assert look[0] == 0  # a look never sets an unknown strobe channel to its fastest value
    face = scene_values(s.fn("anthem/verse/Face/static"))
    assert face[0][1] == 0


def test_sweep_on_par_degrades_to_static(tmp_path, lib):
    raw = load_raw("rock_full")
    raw["songs"][0]["parts"]["verse"]["groups"]["Contres"] = {"effect": "sweep", "color": "red"}
    s = Setup(tmp_path, "rock_full", raw)
    report = s.build(lib)
    assert report.errors == []
    m = s.manifest()
    assert "anthem/verse/Contres/static" in m.entries
    assert "anthem/verse/Contres/sweep" not in m.entries
    assert any("Contres" in w and "static" in w and "sweep" in w for w in report.warnings)
    vals = scene_values(s.fn("anthem/verse/Contres/static"))
    assert vals[2][1] > 0 and vals[2][2] == 0  # red at the verse level


def test_tempo_zero_uses_fallback_bpm(tmp_path, lib):
    s = Setup(tmp_path, "rock_full", tempo=0)
    report = s.build(lib)
    assert report.errors == []
    assert any("fallback_bpm" in w and "100 BPM" in w for w in report.warnings)
    steps = chaser_steps(s.fn("anthem/verse/Contres/chase"))
    assert all(hold == 600 for _, _, hold, _ in steps)
    # kicks fall back to downbeats, themselves on the fallback grid (every 4 beats = 2.4 s)
    starts = [st for _, st, _ in s.tracks()["Face – pulse"]]
    assert starts[:3] == [30000, 32400, 34800]


def test_show_lasts_as_long_as_the_audio(tmp_path, lib):
    s = Setup(tmp_path, "rock_full", audio_s=58.0)
    s.build(lib)
    tracks = s.tracks()
    audio_id = s.manifest().entries["anthem/audio"].function_id
    assert tracks["Audio"] == [(audio_id, 0, 58000)]
    ends = [start + dur for items in tracks.values() for _, start, dur in items]
    assert max(ends) == 58000
    assert int(s.fn("anthem/audio").find(q("Speed")).get("Duration")) == 58000


def test_fades_and_sweep_values(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    s.build(lib)
    speed = lambda key: s.fn(key).find(q("Speed"))  # noqa: E731
    assert speed("anthem/intro/Face/fade").get("FadeIn") == "4000"  # 8 beats at 120 BPM
    assert speed("anthem/verse/Face/static").get("FadeIn") == "1000"  # transition: fade 2 beats
    assert speed("anthem/verse/look/Blinders").get("FadeIn") == "1000"
    assert speed("anthem/chorus/Face/pulse").get("FadeIn") == "0"  # chorus is a cut
    efx = s.fn("anthem/verse/Lyres/sweep")
    assert efx.findtext(q("Algorithm")) == "Circle"
    assert int(efx.find(q("Speed")).get("Duration")) == 2 * 4 * 500
    assert efx.findtext(q("Width")) == str(round(30 / 540 * 255))
    assert efx.findtext(q("Height")) == str(round(30 / 235 * 255))
    axes = {a.get("Name"): a.findtext(q("Offset")) for a in efx.findall(q("Axis"))}
    assert axes == {"X": "128", "Y": str(round((-30 / 235 + 0.5) * 255))}
    light = scene_values(s.fn("anthem/verse/Lyres/sweep/light"))
    assert all(ch not in light[8] for ch in (0, 1, 2, 3))  # the EFX owns pan/tilt


def test_pulse_on_kick_and_blackout_accent(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    s.build(lib)
    m = s.manifest()
    tracks = s.tracks()
    flash = m.entries["anthem/chorus/Face/pulse/flash"].function_id
    items = tracks["Face – pulse"]
    assert {fid for fid, _, _ in items} == {flash}
    assert [st for _, st, _ in items][:3] == [30000, 31000, 32000]
    # the blackout accent at the end of the chorus (half a beat) cuts the groups' items
    low = m.entries["anthem/chorus/Face/pulse"].function_id
    [(_, start, dur)] = [it for it in tracks["Face"] if it[0] == low]
    assert (start, start + dur) == (30000, 49750)
    accents = [fid for name, its in tracks.items() if name.startswith("Accents") for fid, _, _ in its]
    assert m.entries["anthem/chorus/accent-1/Face"].function_id in accents
    assert m.entries["anthem/verse/accent-1/Blinders"].function_id in accents
    # regular pulse: a two-step chaser (hit with fade-out, rest at the low level)
    steps = chaser_steps(s.fn("anthem/outro/Contres/pulse"))
    assert len(steps) == 2 and steps[0][3] > 0 and steps[0][2] + steps[1][2] == 500


# --- determinism and protection of hand edits ------------------------------------------------


def test_deterministic_bytes(tmp_path, lib):
    a = Setup(tmp_path / "a", "dj_full")
    b = Setup(tmp_path / "b", "dj_full")
    a.build(lib)
    b.build(lib)
    assert a.project.read_bytes() == b.project.read_bytes()
    assert Companion(a.project).manifest_path.read_text() == Companion(b.project).manifest_path.read_text()


def test_second_build_reuses_everything(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    first = s.build(lib)
    before = s.project.read_bytes()
    second = s.build(lib)
    assert second.created == 0 and second.reused == first.created
    assert second.detached == [] and second.removed_by_user == []
    assert second.text().splitlines()[0] == f"Built 1 song(s): 0 function(s) created, {first.created} reused."
    assert s.project.read_bytes() == before


def test_hand_edited_scene_is_kept_and_still_in_the_show(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    s.build(lib)
    key = "anthem/verse/Face/static"
    ws = s.ws()
    fid = s.manifest().entries[key].function_id
    fv = ws.function_element(fid).find(q("FixtureVal"))
    fv.text = "0,12"
    ws.save(s.project, backup=False)
    report = s.build(lib)
    assert key in report.detached
    assert key in report.text()
    el = s.fn(key)
    assert el.find(q("FixtureVal")).text == "0,12"
    assert any(i == fid for i, _, _ in s.tracks()["Face"])
    third = s.build(lib)  # still detached, not reported again as new, still referenced
    assert third.detached == [] and third.created == 0
    assert s.fn(key).find(q("FixtureVal")).text == "0,12"
    assert any(i == fid for i, _, _ in s.tracks()["Face"])


def test_hand_edited_chaser_with_deleted_step_stays_in_the_show(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    s.build(lib)
    m = s.manifest()
    step = m.entries["anthem/verse/Contres/chase/step-2"].function_id
    chaser = m.entries["anthem/verse/Contres/chase"].function_id
    ws = s.ws()
    ws.remove_function(step)
    el = ws.function_element(chaser)
    for st in list(el.findall(q("Step"))):
        if int(st.text) == step:
            el.remove(st)  # what QLC+ does when a used function is deleted
    ws.save(s.project, backup=False)
    report = s.build(lib)
    assert "anthem/verse/Contres/chase" in report.detached
    assert s.ws().function_element(chaser) is not None
    assert any(i == chaser for i, _, _ in s.tracks()["Contres"])
    assert s.build(lib).errors == []
    assert any(i == chaser for i, _, _ in s.tracks()["Contres"])


def test_audio_rewritten_by_qlc_is_not_reported_as_edited(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    s.build(lib)
    ws = s.ws()
    audio = next(e for k, e in s.manifest().entries.items() if k.endswith("/audio"))
    speed = ws.function_element(audio.function_id).find(q("Speed"))
    speed.set("Duration", str(int(speed.get("Duration")) + 321))
    ws.save(s.project, backup=False)
    report = s.build(lib)
    assert report.detached == []


def test_strobe_only_fixtures_stay_dark_unless_strobed(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    s.build(lib)
    ws, rig, m = s.ws(), build_rig(s.project, lib), s.manifest()
    seen = False
    for key, entry in m.entries.items():
        el = ws.function_element(entry.function_id)
        if el.get("Type") != "Scene":
            continue
        for fid, chans in scene_values(el).items():
            fx = rig.fixtures[fid]
            if fx.definition is not None and fx.definition.type.lower() == "strobe":
                seen = True
                if "/look/" in key:  # the explicit flash accent on Blinders may light them
                    assert all(v == 0 for v in chans.values()), key
    assert seen


def test_blocked_song_with_pending_reattach_is_not_stale(tmp_path, lib):
    from qlc_show_designer.manifest import reattach
    s = Setup(tmp_path, "rock_full")
    s.build(lib)
    key = "anthem/verse/Face/static"
    ws = s.ws()
    ws.function_element(s.manifest().entries[key].function_id).find(q("FixtureVal")).text = "0,12"
    ws.save(s.project, backup=False)
    s.build(lib)
    m = s.manifest()
    reattach(m, [key])
    m.save(Companion(s.project).manifest_path)
    (s.dir / "anthem.wav").unlink()
    report = s.build(lib)
    assert report.stale == []
    assert s.manifest().entries[key].reattach_pending


def test_step_deleted_by_hand_skips_its_chaser(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    s.build(lib)
    step = "anthem/verse/Contres/chase/step-2"
    ws = s.ws()
    ws.remove_function(s.manifest().entries[step].function_id)
    ws.save(s.project, backup=False)
    report = s.build(lib)
    assert step in report.removed_by_user
    assert any("anthem/verse/Contres/chase" in k for k in report.skipped)
    m = s.manifest()
    assert m.entries[step].detached
    assert "anthem/verse/Contres/chase" not in m.entries
    assert not [f for f in s.ws().functions() if f[2] == "AI/anthem/verse/Contres – chase"]
    assert s.build(lib).errors == []  # stays skipped, no crash


def test_missing_audio_skips_the_song_and_keeps_its_functions(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    s.build(lib)
    before = sorted(s.ws().functions())
    (s.dir / "anthem.wav").unlink()
    report = s.build(lib)
    assert any("anthem.wav" in e for e in report.errors)
    assert report.shows == {}
    assert sorted(s.ws().functions()) == before
    assert not any(e.detached for e in s.manifest().entries.values())
    write_wav(s.dir / "anthem.wav", 60)
    again = s.build(lib)
    assert again.errors == [] and again.created == 0 and again.detached == []


def test_missing_analysis_is_an_error_not_an_exception(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    s.analyses = {}
    report = s.build(lib)
    assert report.shows == {} and any("analysis" in e for e in report.errors)


def test_parts_removed_from_the_plan_are_removed(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    s.build(lib)
    raw = load_raw("rock_full")
    del raw["songs"][0]["parts"]["outro"]
    s.raw = raw
    report = s.build(lib)
    assert report.removed > 0
    assert not [k for k in s.manifest().entries if k.startswith("anthem/outro/")]
    assert not [f for f in s.ws().functions() if "/outro" in f[2]]
    assert s.build(lib).detached == []


def test_overwritten_project_is_reported_in_one_line(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    s.build(lib)
    ws = s.ws()
    for entry in s.manifest().entries.values():
        ws.remove_function(entry.function_id)  # the project was replaced by an older copy
    ws.save(s.project, backup=False)
    report = s.build(lib)
    assert report.removed_by_user == [] and report.overwritten > 10
    text = report.text()
    assert "looks overwritten since the last build" in text and f"({report.overwritten} elements missing)" in text
    assert 'reattach with ["all"]' in text and "Deleted by hand" not in text


def test_backup_rotation_orders_suffixed_names(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    for i in range(1, 12):
        (s.dir / f"rock.20200101-000000-{i + 1}.bak.qxw").write_text("old")
    (s.dir / "rock.20200101-000000.bak.qxw").write_text("old")
    s.build(lib)
    baks = {p.name for p in s.dir.glob("rock.*-*.bak.qxw")}
    assert len(baks) == 10
    assert "rock.20200101-000000.bak.qxw" not in baks  # the oldest (no suffix) went first


def test_backups_are_rotated(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    for i in range(12):
        (s.dir / f"rock.20200101-0000{i:02d}.bak.qxw").write_text("old")
    (s.dir / "rock.other.bak.qxw").write_text("not ours")
    s.build(lib)
    baks = sorted(p.name for p in s.dir.glob("rock.*-*.bak.qxw"))
    assert len(baks) == 10
    assert "rock.20200101-000000.bak.qxw" not in baks and "rock.20200101-000011.bak.qxw" in baks
    assert (s.dir / "rock.other.bak.qxw").exists()


def test_report_text(tmp_path, lib):
    s = Setup(tmp_path, "rock_full")
    report = s.build(lib)
    text = report.text()
    lines = text.splitlines()
    assert re.fullmatch(r"Built 1 song\(s\): \d+ function\(s\) created, 0 reused\.", lines[0])
    show_id = s.manifest().entries["anthem/show"].function_id
    assert f"Show: AI/anthem/Anthem (id {show_id})" in lines
    assert len(lines) <= 40


def test_report_text_summarises_long_lists():
    report = BuildReport(created=1, reused=2, detached=[f"s/p/g{i}/static" for i in range(30)],
                         warnings=[f"warning {i}" for i in range(50)], shows={})
    lines = report.text().splitlines()
    assert len(lines) <= 40
    assert any("and 2" in line and "more" in line for line in lines)
    assert any("more warning" in line for line in lines)
