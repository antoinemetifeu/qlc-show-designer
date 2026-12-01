import shutil
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from qlc_show_designer.rig.library import FixtureLibrary

ROOT = Path(__file__).parent.parent
DATA = Path(__file__).parent / "data"
sys.path.insert(0, str(Path(__file__).parent / "qlc"))
sys.path.insert(0, str(Path(__file__).parent))

from fake_qlc import FakeQlc  # noqa: E402
from real_library import have_real_library  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_cache_dir(tmp_path_factory, monkeypatch):
    """Tests must never touch the real user cache."""
    monkeypatch.setenv("QSD_CACHE_DIR", str(tmp_path_factory.mktemp("user-cache")))


@pytest.fixture
def data() -> Path:
    return DATA


@pytest.fixture
def qxf() -> Path:
    return DATA / "qxf"


@pytest.fixture
def rock_rig():
    from qlc_show_designer.rig.model import build_rig

    if not have_real_library():
        pytest.skip("real fixture library unavailable (install QLC+ or set QSD_FIXTURE_DIRS)")
    return build_rig(ROOT / "examples/rigs/rock.qxw", FixtureLibrary())


@pytest.fixture
def library() -> FixtureLibrary:
    return FixtureLibrary([DATA])


@pytest.fixture
def rig_in_accented_dir(tmp_path: Path) -> Path:
    target = tmp_path / "Été avec espaces" / "rig_simple.qxw"
    target.parent.mkdir()
    shutil.copy(DATA / "rig_simple.qxw", target)
    return target


SR = 22050


@pytest.fixture
def click120(tmp_path: Path) -> Path:
    """30 s click track at 120 BPM (10 ms 1 kHz pulses every 0.5 s)."""
    n = 30 * SR
    y = np.zeros(n, dtype=np.float32)
    pulse_len = int(0.01 * SR)
    pulse = 0.8 * np.sin(2 * np.pi * 1000 * np.arange(pulse_len) / SR)
    for k in range(60):
        start = int(k * 0.5 * SR)
        y[start : start + pulse_len] = pulse[: n - start][:pulse_len]
    target = tmp_path / "Mes morceaux" / "Été 120.wav"
    target.parent.mkdir()
    sf.write(target, y, SR)
    return target


@pytest.fixture
def silence3s(tmp_path: Path) -> Path:
    target = tmp_path / "silence.wav"
    sf.write(target, np.zeros(3 * SR, dtype=np.float32), SR)
    return target


@pytest.fixture
def pink20s(tmp_path: Path) -> Path:
    rng = np.random.default_rng(0)
    n = 20 * SR
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.arange(len(spec), dtype=float)
    f[0] = 1
    y = np.fft.irfft(spec / np.sqrt(f), n)
    y = (0.5 * y / np.max(np.abs(y))).astype(np.float32)
    target = tmp_path / "pink.wav"
    sf.write(target, y, SR)
    return target


@pytest.fixture
def silence10s(tmp_path: Path) -> Path:
    target = tmp_path / "silence10.wav"
    sf.write(target, np.zeros(10 * SR, dtype=np.float32), SR)
    return target


@pytest.fixture
def pad10s(tmp_path: Path) -> Path:
    """10 s sustained 220 Hz sine with slow fades: no pulse."""
    t = np.arange(10 * SR) / SR
    y = 0.4 * np.sin(2 * np.pi * 220 * t) * np.minimum(1, np.minimum(t, 10 - t))
    target = tmp_path / "pad10.wav"
    sf.write(target, y.astype(np.float32), SR)
    return target


def _kick_track(path: Path, gain=lambda beat: 1.0) -> Path:
    """30 s at 120 BPM: 60 Hz kick on beats 1 and 3 of each bar, 8 kHz hat on every beat.

    gain(beat_index) scales kick and hat of that beat.
    """
    n = 30 * SR
    y = np.zeros(n, dtype=np.float32)
    rng = np.random.default_rng(1)
    kl = int(0.12 * SR)
    kt = np.arange(kl) / SR
    kick = 0.9 * np.sin(2 * np.pi * 60 * kt) * np.exp(-kt / 0.04)
    hl = int(0.02 * SR)
    ht = np.arange(hl) / SR
    hat = 0.3 * np.sin(2 * np.pi * 8000 * ht) * rng.uniform(0.5, 1, hl) * np.exp(-ht / 0.008)
    for k in range(60):
        start = int(k * 0.5 * SR)
        g = gain(k)
        if k % 4 in (0, 2):
            seg = kick[: n - start]
            y[start : start + len(seg)] += g * seg
        seg = hat[: n - start]
        y[start : start + len(seg)] += g * seg
    path.parent.mkdir()
    sf.write(path, y, SR)
    return path


@pytest.fixture
def kick_and_hat(tmp_path: Path) -> Path:
    return _kick_track(tmp_path / "Mes morceaux" / "Été kick.wav")


@pytest.fixture
def kick_one_loud(tmp_path: Path) -> Path:
    """Same pattern, but one kick (beat 20) at 3x amplitude."""
    return _kick_track(tmp_path / "Mes morceaux" / "Été loud.wav", lambda k: 3.0 if k == 20 else 1.0)


@pytest.fixture
def kick_quiet_then_loud(tmp_path: Path) -> Path:
    """First 15 s at -6 dB, then full level (the beat tracker drops anything quieter)."""
    return _kick_track(tmp_path / "Mes morceaux" / "Été quiet.wav", lambda k: 0.5 if k < 30 else 1.0)


@pytest.fixture
def kick_loud_then_quiet(tmp_path: Path) -> Path:
    """First 15 s at full level, then -6 dB (the beat tracker drops anything quieter)."""
    return _kick_track(tmp_path / "Mes morceaux" / "Été fade.wav", lambda k: 1.0 if k < 30 else 0.5)


@pytest.fixture
async def fake_qlc():
    server = FakeQlc()
    await server.start()
    try:
        yield server
    finally:
        await server.stop()
