"""Lighting plan schema: what Claude writes (as YAML) at the musical level."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Dynamics(_Model):
    mode: Literal["follow", "restrained", "build", "contrast", "custom"] = "follow"
    description: str = ""


class ShowInfo(_Model):
    type: str
    artist: str = ""
    style: str = ""
    intent: str = ""
    dynamics: Dynamics = Dynamics()


class Rules(_Model):
    strobe_max_hz: float = 8
    fallback_bpm: float = 100
    avoid: list[str] = []


class Look(_Model):
    color: str | None = None
    intensity: int = Field(100, ge=0, le=100)


Sync = Literal["beat", "half_beat", "bar", "downbeat", "kick", "onset", "free"]


class Layer(_Model):
    effect: str = "static"
    color: str | None = None
    intensity: int | None = Field(None, ge=0, le=100)
    position: str | None = None
    sync: Sync = "beat"
    params: dict[str, StrictBool | float | str | list[str]] = {}


class Accent(_Model):
    effect: Literal["flash", "blackout", "color_hit"]
    groups: list[str] | Literal["all"]
    at: float | Literal["start", "end", "first_downbeat"]
    color: str | None = None
    beats: float = 1


class Transition(_Model):
    type: Literal["cut", "fade"] = "cut"
    beats: float = 0


class Part(_Model):
    level: int = Field(70, ge=0, le=100)
    look: Look | None = None
    groups: dict[str, Layer] = {}
    accents: list[Accent] = []
    transition: Transition = Transition()


class Song(_Model):
    id: str
    title: str
    audio: str
    intent: str = ""
    parts: dict[str, Part]


class Plan(_Model):
    version: Literal[1]
    show: ShowInfo
    palette: dict[str, str] = {}
    rules: Rules = Rules()
    songs: list[Song]


class Position(_Model):
    """Pan/tilt in degrees from the centre of the fixture's range."""

    pan: float
    tilt: float
