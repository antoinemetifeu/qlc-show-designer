# Plan reference

The lighting plan is one YAML document, saved with `write_plan`. Unknown keys are rejected. Everything below is checked by `write_plan` / `validate_plan`; read its messages, they say how to fix each problem. Keys, effect names and colour names are English; free text (`intent`, `title`, `description`) may be in the user's language. Explain everything to the user in their language.

## Top level

```
version: 1                 # required, must be 1
show: {...}                # required
palette: {name: colour}    # optional, default {}
rules: {...}               # optional
songs: [...]               # required, one entry per song, in set order
```

### show

| key | type | default | notes |
|---|---|---|---|
| `type` | text | required | free text: `concert`, `dj set`, `theatre`, `wedding`... |
| `artist` | text | `""` | |
| `style` | text | `""` | free text |
| `intent` | text | `""` | the overall intention, one or two sentences |
| `dynamics.mode` | `follow` \| `restrained` \| `build` \| `contrast` \| `custom` | `follow` | see `dynamics.md` |
| `dynamics.description` | text | `""` | the user's own words (for `custom`) |

### palette

Names for colours you reuse: `warm: warm_white`, `night: "#1a2aff"`. A palette value is a base colour name or a **quoted** hex.

Colours accepted everywhere (layers, look, accents, `colors` lists): a palette name, a base colour, or `"#rrggbb"` (six digits, quoted). Base colours: `red`, `orange`, `amber`, `yellow`, `green`, `cyan`, `blue`, `indigo`, `violet`, `magenta`, `pink`, `white`, `warm_white`, `cool_white`, `uv`.

### rules

| key | default | notes |
|---|---|---|
| `strobe_max_hz` | 4 | Cap for every strobe, and for the rate of `flash`, `pulse`, `chase` and `color_cycle` (the tools thin faster ones to it, with a build warning). Must be above 0 and at most 20 (hard safety limit, errors above). 4 Hz is about the 3-4 flashes per second usually advised for photosensitive safety. Raise only if the user explicitly asks, and warn them. |
| `fallback_bpm` | 100 | Tempo used when a song has no detectable tempo. |
| `avoid` | `[]` | Effect names never to use, e.g. `[strobe, flash]` for an audience that must not see strobes. Using one anyway is an error. Also applies to accents (`flash`, `blackout`, `color_hit`). `avoid: [strobe]` alone does not stop `flash`. |

## Song

| key | type | default |
|---|---|---|
| `id` | text | required: the song id returned by `analyze_song` (unique in the plan) |
| `title` | text | required: shown in QLC+ |
| `audio` | text | required: audio path, relative to the project folder or absolute |
| `intent` | text | `""`: the song's identity in a sentence |
| `parts` | mapping | required: part key -> part |

### Part keys

- A label returned by `analyze_song`: `intro`, `verse_1`, `chorus_2`... (repeated labels are numbered). Use them exactly.
- Or a range in seconds as a quoted key: `"72.0-98.5"`. It must end after it starts, stay within the song duration, and not overlap another part. Round the last end down to the song duration or below.
- Do not mix a label and a range that overlap (error). To subdivide a part use `correct_structure`, or use ranges for all parts.
- Parts not listed are dark.

## Part

| key | type | default | meaning |
|---|---|---|---|
| `level` | 0-100 | 70 | Master level of the part: multiplies every intensity in it (looks, layers, accents). |
| `look` | `{color, intensity}` | none | A base state for **every group of the rig**: colour (optional) and intensity 0-100 (default 100). Groups with their own layer override it. |
| `groups` | mapping group -> layer | `{}` | What each group does. Group names must match the rig's groups exactly (case and spaces). |
| `accents` | list | `[]` | One-off hits (flash, blackout, colour hit). |
| `transition` | `{type: cut\|fade, beats}` | `cut`, 0 | How the part is entered. `fade` with 0 beats behaves like `cut` (warning). |

How `look` and `groups` combine:
- With `look`: groups without a layer get the look; groups with a layer use the layer (its colour defaults to the look's colour).
- Without `look`: only groups listed in `groups` are lit; the others are dark. That is how you leave the back of the stage black.
- `transition: {type: fade, beats: N}` fades in looks, `static`, `strobe` and the light of a `sweep`. Chases, pulses and flashes start straight away.

## Layer (one group in one part)

| key | type | default | meaning |
|---|---|---|---|
| `effect` | name (table below) | `static` | |
| `color` | colour | the part's look colour, else none | Fixtures without colour mixing only use intensity (warning). |
| `intensity` | 0-100 | 100 | Multiplies again on top of `level`. Leave it alone unless you want a deliberately dim layer (e.g. `intensity: 60` on a face light). |
| `position` | named position | none | Where moving heads point (centre of a `sweep`). Group must have moving heads, and the position must exist for that group. |
| `sync` | `beat` \| `half_beat` \| `bar` \| `downbeat` \| `kick` \| `onset` \| `free` | `beat` | What the effect follows (see Sync). |
| `params` | mapping | `{}` | Parameters of the effect. Unknown names are errors. |

## Effects

Call `list_effects` for the live list. A group that lacks the capability gets an error with a suggested fallback.

| effect | what it does | params (default) | needs |
|---|---|---|---|
| `static` | hold colour and intensity | none | any light |
| `fade` | ramp from dark up to the level | `beats` (4, >=0) | any light |
| `pulse` | hit on each sync point then decay to a low level | `low` (20, 0-100 %), `decay` (0.5 beats, >0) | any light |
| `chase` | light the fixtures of the group one after another | `order` (`left_right`\|`right_left`\|`center_out`\|`out_center`\|`random`, default `left_right`), `division` (1, >0: step length in sync units), `background` (0, 0-100 %: level of the unlit fixtures) | any light; needs 2+ fixtures to be visible |
| `color_cycle` | step through colours | `colors` (**required**, list of colours), `beats_per_color` (4, >0) | colour mixing (rgb, cmy or colour wheel); fallback `static` |
| `flash` | short bright hit on each sync point | `length` (0.25 beats, >0) | any light (also strobe-only fixtures) |
| `strobe` | fast strobing at a fixed rate | `hz` (4, >0; capped by `rules.strobe_max_hz`) | a strobe channel with frequency; fallback `flash` |
| `sweep` | move the beams along a shape | `shape` (`circle`\|`eight`\|`line`, default `circle`), `amplitude` (30 degrees, 0-180), `bars` (2, >0: duration of one cycle), `center` (named position; defaults to the layer's `position`, else 0/0) | pan/tilt; fallback `chase` |
| `blackout` | everything off in that group | none | any light |

Notes that save debugging:
- `sweep` is movement only; its colour comes from the layer `color`. The layer `position` is the centre of the movement.
- A strobe-only fixture (a xenon strobe group) never lights as a wash: give it `strobe` or `flash` only. `static`/`pulse` on it stay dark.
- `chase` on one fixture does nothing visible; use `pulse` instead. `center_out`/`out_center` work from the fixtures' x position in the 3D view.
- Blinders and strobes are usually white-only (no colour mixing): give them no `color` (a colour on them only warns).
- The tools thin the rate of `flash`, `pulse`, `chase` and `color_cycle` to `strobe_max_hz` (dropping hits, doubling intervals or lengthening steps) and add one build warning per layer, but plan within the cap anyway: these effects follow the sync, BPM/60 per second on `beat`, twice on `half_beat`. Use `bar`/`downbeat` on fast songs; `validate_plan` warns when a layer's expected rate is above the cap.
- `level`, `intensity` and `look.intensity` are whole numbers. A `look` only sets colour and brightness: it does not aim moving heads (only a layer `position` does).
- Strobe parameters are never faster than the cap, whatever you write (a warning says so).

## Sync

What an effect (`pulse`, `flash`, `chase` step length, `color_cycle` steps) follows:
- `beat`: every beat. `half_beat`: twice per beat (eighth notes).
- `bar` or `downbeat`: the first beat of each bar.
- `kick`: detected kick drum hits (falls back to downbeats, with a warning, when none are detected: electronic or acoustic songs without a clear kick).
- `onset`: detected note attacks (irregular, follows the music's texture; good for sparse acoustic parts).
- `free`: treated exactly like `beat` by the build (every beat of the part, at the local tempo or the fallback tempo); it has no separate behaviour, so just use `beat`.

## Accents

One-off hits at a precise moment of a part, on named groups or `all`:

| key | type | default |
|---|---|---|
| `effect` | `flash` \| `blackout` \| `color_hit` | required |
| `groups` | list of group names, or `all` | required |
| `at` | `start`, `end`, `first_downbeat`, or seconds in the song | required |
| `color` | colour | none: always give one for `flash` and `color_hit` |
| `beats` | number > 0 | 1 |

- `flash`/`color_hit` light the groups at the part's level for `beats` beats; `blackout` cuts the layers of those groups for that time (use `at: end` for a blackout before the next part, `at: start` for a dark entry).
- `all` does not flash strobe-only groups: name them (`groups: [Strobe, Blinders]`) to include them. Only `flash` with named groups lights a strobe-only group; `color_hit` on it stays dark.
- Absolute seconds must be within the song duration.

## Named positions

Saved with `define_positions` (positions.yaml next to the project): name -> group -> pan/tilt in degrees from the centre of the head's range. Defaults, approximate (calibrated for hung heads, tilt 0 = straight down): `center` 0/0, `audience` 90/45, `floor_front` 90/20, `sky` 90/80, `stage_left` 0/35, `stage_right` 180/35. The user must check them in QLC+'s 3D view; add performer positions such as `singer`, `drummer` with `define_positions` (merged over the others). An unknown position is an error; a position without an angle for a group is a warning and is ignored.

## Example 1: acoustic ballad on the rock rig (restrained, no strobes or flashes)

Rig groups: Face, Contres, Lyres, Blinders, Strobe. Parts come from `analyze_song`. Positions `singer` and `guitar` were added with `define_positions`.

```yaml
version: 1
show:
  type: concert
  artist: Solo singer-songwriter
  style: acoustic ballad
  intent: Intimate, warm, nearly static. The voice is the light; a soft dusky tint appears in the choruses and grows a little in the last one.
  dynamics: {mode: restrained, description: never above 65}
palette:
  candle: "#ffb060"
  dusk: "#5a3070"
rules:
  avoid: [strobe, flash]
songs:
  - id: harbour-lights
    title: Harbour Lights
    audio: harbour-lights.flac
    intent: Candle-warm throughout; the choruses add a dusky tint and slow bar pulses, the last one a little more, then a slow fade out.
    parts:
      intro:
        level: 30
        groups:
          Face: {effect: fade, color: candle, params: {beats: 16}, intensity: 70}
      verse_1:
        level: 55
        look: {color: candle, intensity: 35}
        groups:
          Face: {effect: static, color: warm_white}
          Lyres: {effect: static, color: candle, position: singer, intensity: 60}
      chorus_1:
        level: 65
        look: {color: dusk, intensity: 45}
        groups:
          Face: {effect: static, color: warm_white}
          Contres: {effect: pulse, color: candle, sync: bar, params: {low: 40, decay: 2}}
          Lyres: {effect: static, color: candle, position: singer}
        transition: {type: fade, beats: 4}
      verse_2:
        level: 50
        groups:
          Face: {effect: static, color: warm_white}
          Lyres: {effect: static, color: candle, position: guitar, intensity: 60}
        transition: {type: fade, beats: 8}
      chorus_2:
        level: 65
        look: {color: dusk, intensity: 70}
        groups:
          Face: {effect: static, color: warm_white}
          Contres: {effect: pulse, color: amber, sync: bar, params: {low: 45, decay: 2}}
          Lyres: {effect: sweep, color: candle, position: singer, params: {shape: line, amplitude: 15, bars: 8}}
        transition: {type: fade, beats: 8}
      outro:
        level: 35
        groups:
          Face: {effect: fade, color: warm_white, params: {beats: 16}}
```

Why it works: face and warm colour carry the song, heads stay on the singer and guitarist, movement is limited to slow `bar` pulses on the backlights in the choruses and one tiny slow sweep in the last chorus, strobes and flashes are banned, the ceiling stays at 65 and the song ends on a slow fade-out of the face light.

## Example 2: techno set on the DJ rig (build, raised strobe cap, no face light)

Rig groups: Lyres beam, Barres pixel, Uplights, Strobes, Face (unused on purpose). Here the analysis found only the `intro` (0 to 32 s) and lumped everything after it into one long `part_2`, so the build, the drop and the outro are written as ranges taken from the seconds `analyze_song` printed (parts left unused do not matter, but listed parts must not overlap). Song length: 200 s, about 124 BPM: `half_beat` chase steps are about 4 per second, `kick` flashes about 2 per second, the strobe is 10 Hz, all within `strobe_max_hz: 12` (raised from the default 4 on the user's explicit request, after the warning).

```yaml
version: 1
show:
  type: dj set
  style: techno
  intent: Cold and mechanical. Hypnotic build in blue/white, one violent drop, then a long fade.
  dynamics: {mode: build}
palette:
  ice: "#9fd0ff"
  acid: "#b6ff00"
rules:
  strobe_max_hz: 12
songs:
  - id: night-shift
    title: Night Shift
    audio: night-shift.wav
    intent: Beams and pixel bars only; uplights stay for the drop; strobes withheld until the drop.
    parts:
      intro:
        level: 35
        groups:
          Uplights: {effect: fade, color: blue, params: {beats: 32}, intensity: 50}
          Lyres beam: {effect: sweep, color: ice, position: center, sync: bar, params: {shape: line, amplitude: 20, bars: 8}}
      "32.0-95.0":
        level: 60
        look: {color: blue, intensity: 40}
        groups:
          Barres pixel: {effect: chase, color: ice, sync: half_beat, params: {order: left_right, background: 15}}
          Lyres beam: {effect: sweep, color: white, position: stage_left, params: {shape: eight, amplitude: 30, bars: 4}}
        transition: {type: fade, beats: 8}
        accents:
          - {effect: blackout, groups: all, at: end, beats: 2}
      "95.0-160.0":
        level: 100
        groups:
          Barres pixel: {effect: flash, color: white, sync: kick, params: {length: 0.5}}
          Uplights: {effect: color_cycle, sync: bar, params: {colors: [acid, blue, white], beats_per_color: 4}}
          Lyres beam: {effect: sweep, color: white, position: audience, params: {shape: circle, amplitude: 60, bars: 1}}
          Strobes: {effect: strobe, params: {hz: 10}}
        accents:
          - {effect: color_hit, groups: all, at: start, color: white, beats: 1}
      "160.0-200.0":
        level: 25
        groups:
          Uplights: {effect: fade, color: blue, params: {beats: 16}, intensity: 40}
```

Why it works: no face light (the DJ is a silhouette), cold colours only until the drop, the strobes and the audience sweep are saved for it, and the `blackout` accent at the end of the build range makes the drop hit harder. Strobes at 10 Hz need `strobe_max_hz: 12` (the default cap is 4): only on the user's explicit request, after warning them. The `blackout` accent ends the build range.
