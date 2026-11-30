# Dynamics

`show.dynamics.mode` records the dynamics the user asked for. It does not change the compiler by itself: **you** translate it into `level`, the density of effects and the use of strobes/blackouts, part by part. Always tell the user which mode you applied ("I'm following the music's energy with strong contrast"). If they did not ask for one, propose a default (usually `follow` for a concert, `build` for a DJ set, `restrained` for a quiet or acoustic show) and say so.

All numbers below are `level` values (0-100) and are starting points. `level` multiplies everything in the part; leave layer `intensity` at its default.

## Reading the analysis

`analyze_song` gives per part: mean energy (0-1), attacks per second, number of kicks. Use them to rank parts:
- Energy relative to the song matters more than the absolute value: the quietest part is the floor, the loudest the ceiling.
- Attacks per second tell you the density of the music (sparse ~ 0-2/s, busy 4+/s): sparse parts get slow, long effects, busy parts can take faster ones.
- Parts with generic labels (`part_1`...) or no verse/chorus: rank them by mean energy and attacks/s and assign levels by rank.
- Kicks present: `kick` sync is available; none: use `beat`, `bar` or `onset`.

## Modes

### follow
Light mirrors the music. Map energy rank to level, keep the song's own proportions.
- Lowest-energy parts (intro, bridge, outro): 30-50.
- Verses: 60-75. Pre-choruses: 70-85, rising.
- Choruses: 90-100. The loudest chorus or the final one: 100.
- Effect density follows attacks/s: sparse part = static or slow fades, one slow effect; mid = pulse/chase on `beat`; busy = `half_beat`/`kick` effects, accents at part starts.
- Strobes only where the style calls for them, on the highest-energy parts.

### restrained
Understated, elegant, intimate; for ballads, acoustic shows, theatre, corporate, "everything held back".
- **Ceiling 60** for every part, 65 at most for the single final climax (and say so). Typical: intro 20-30, verses 40-55, choruses 55-60.
- Slow effects only: `static`, `fade` (8-16 beats), `pulse` with long `decay` (2+) on `bar` or `onset`, `sweep` with `amplitude` <= 20 and `bars` >= 8, or no sweep. Few simultaneous effects: 1-2 groups moving at once.
- No strobes or flashes (`rules.avoid: [strobe, flash]`), no hard blackouts: use fades to dark.
- Few colours (one family), mostly warm; transitions `fade` over 4-8 beats.
- The contrast comes from small steps (45 to 60), and from silence/darkness, not from loudness.

### build
Progressive growth over the song or, more often, over the set (DJ sets, long tracks, a concert that must end on top).
- Within a song: levels rise part after part, e.g. 30, 40, 50, 65, 80, 100, never reaching the ceiling before the last third. Early parts use `fade`, `static` and slow `pulse`; effect count and speed grow with each part (one group, then two, then everything).
- Heavy effects (strobes, flashes, audience sweeps, `color_hit` accents) are reserved for the last 20-25 % and the climax. A short blackout just before the peak is a classic.
- Repeated parts must be visibly bigger each time: second chorus > first.
- Across a set: song 1 peaks at 70-80, middle songs 80-90, last song 100 with everything held back until then. Use `fade` transitions and sync changes (from `bar` to `beat` to `half_beat`) to raise the tension.

### contrast
Big differences between quiet and loud.
- Quiet parts (intro, verses before a hit, breakdowns, bridges): **20-30**, sometimes with only the face light and one colour; near-dark is welcome.
- Peaks (choruses, drops, last chorus): **100**, with strong effects and accents.
- A `blackout` accent (`at: end`, 1-2 beats) before most choruses/drops; enter peaks with a `cut` transition and a `color_hit` or `flash` accent at `start`.
- Avoid the middle: very few parts between 40 and 80. If a part is "medium", push it to one side.
- Strobes (if the style allows) only on the peaks, in short bursts.

### custom
Follow the user's description literally (it is stored in `dynamics.description`), then explain your translation in plain words and check it ("by 'tense, then explosive' I understand: low and cold until the last chorus, then full level and strobes - right?"). Combine the modes above as building blocks. If the description conflicts with the genre's habits, the user wins.

## Applying dynamics to a whole evening

- Draw the arc first, one line per song: role (opener, build, peak, breath, finale), ceiling level, signature colour, what is held back. Show it to the user before the per-part tables.
- Do not give the first song your best effects. Typical ceilings for a 10-song set in `follow`/`build`: opener 80, growth 85-95, a mid-set ballad at 60-70 as a breath (different palette, fewer effects), then 95-100 for the last two or three songs. Encore: a contrasting colour, a different look.
- In `restrained`, the ceiling holds for the whole evening; vary by palette and movement instead of level.
- In `contrast`, alternate loud and quiet songs; do not make every song both.
- Keep a common palette family across the set (shared base colours and the face light), but give each song a different dominant colour and signature effect, so the show feels coherent and varied.
- Hold the highest-intensity tools (strobe runs, audience sweeps, 100 %) for the final third; in the early songs use at most one per song.
- Between songs, the light does not need to continue: each song starts from its own first part (usually a fade-in, or a held colour). Tell the user the shows are built per song and played one after another.
