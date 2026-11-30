# Genres

Start with the generic method: it works for any music, including genres not listed and mixed styles. The sheets are indicative starting points, not rules. If the user's description or the analysis disagrees with a sheet, follow them.

## Generic method (any genre)

1. **Measure.** From `analyze_song`: tempo, structure, per-part energy, attacks/s, kicks.
   - Tempo: < 80 slow, 80-110 mid, 110-140 driving, 140+ fast. For half-time grooves (a 140 BPM track that feels like 70) use `bar` or `beat` with slower cycles.
   - Energy: rank parts from quietest to loudest; the spread is your contrast. A song with a small spread needs smaller steps and more colour/movement variety; a big spread wants blackouts and level jumps.
   - Density (attacks/s): sparse (< 2/s) = long fades, static washes, slow `pulse` on `onset`/`bar`; medium (2-4/s) = `beat` effects; dense (4+/s) = `half_beat`/`kick`, accents, but keep the base calm.
   - Kicks: if present, `kick` sync gives the tightest pulse/flash; if absent (acoustic, ambient, classical), use `onset` or `bar`.
2. **Decide the character** in a sentence: what the music feels like (warm/cold, close/distant, tense/relaxed, aggressive/tender, mechanical/organic). If the genre is unknown, ask the user for three adjectives or a reference artist, or infer from the numbers.
3. **Choose the palette** from the character (see `principles.md`: temperature, complements). 2-3 colours plus an accent, named in `palette:`.
4. **Choose the speed.** Slow music or low density: effects of 4-16 beats (`fade`, `color_cycle` with `beats_per_color` 4-8, `sweep` `bars` 4-8). Fast or dense: 0.5-2 beats. Never faster than the music can justify.
5. **Choose the density.** How many groups move simultaneously: quiet part = 0-1, medium = 1-2, peak = most. Keep one group steady as an anchor.
6. **Choose the heads' job** (stage wash / performer spots / floor fan / slow sweep / audience punctuation / off) and the strobe policy (see sheet; default: sparing; only if the user accepted strobes/flashes, and keep flash rates within the strobe cap).
7. **Reserve** something for the climax and **draw the arc**: parts ranked by energy get levels from `dynamics.md`.
8. **Make it different** from the previous song: change at least palette, signature effect and the heads' job.

Ways to find variety inside one style: change which group carries the signature effect (backlights this song, uplights or pixel bars the next); change sync (`bar` / `beat` / `half_beat` / `onset` / `kick`); change effect shape (`chase` order, `sweep` shape, `color_cycle` length); change the palette's dominant colour; change the heads' role; change how the climax is announced (blackout, fade, silence, `color_hit`).

## Sheets

Each sheet: feel / palette / face and backlights / heads / strobes / signature ideas / avoid.

Flash safety applies to every sheet: strobes and flashes only if the user accepted them. The tools thin `flash`, `pulse`, `chase` and `color_cycle` rates to `strobe_max_hz` (default 4 Hz), but plan them within it anyway: rate = BPM/60 per second on `beat`/`kick`, twice that on `half_beat`. On fast songs (about 150 BPM and up) use `bar`/`downbeat` sync, or `beat` only in short bursts. Never present `flash` as a gentle alternative to a strobe.

### Rock
Feel: direct, physical. Palette: saturated primaries and warm amber, white hits; red/blue/amber for classic, one colour per song for identity. Face: warm, on all song, dips for intros. Backlights carry colour, `pulse` on `kick` in verses, `chase` or `color_cycle` in choruses. Heads: lighting the band (singer, drummer, guitarists) in verses; fans and sweeps up to the audience on chorus hits. Strobes: generous on chorus hits, drum fills and the final chorus, with blinders. Ideas: blackout before the last chorus, a solo with a single heads spot on the soloist and cooler backlight. Avoid: constant sweeping and full level from the first song.

### Metal
Feel: dark, heavy, aggressive. Palette: red, deep blue, white, sometimes UV/green or cold white. Face: low and cold-ish or minimal; silhouettes are welcome. Backlights hard: `flash` or `pulse` on `kick` only where the kicks are not double-time (double-kick passages: `bar`/`downbeat` for flashes, `chase` `out_center` at a slow division). Heads: aggressive, wide circles, beams crossing the audience in breakdowns. Strobes: generous, rapid bursts on breakdowns and the final riff (respect the cap). Ideas: complete blackout then a single hit on each breakdown; slow cold wash on clean intros. Avoid: warm pastel colours, long soft fades.

### Punk
Feel: fast, raw, fun. Palette: few and loud (red + white, black and yellow, hot pink + cyan). Face: bright white-ish, basic. Backlights: `chase` or `flash` on `beat` (on `bar`/`downbeat` when the song is very fast; `half_beat` only for chases within the cap); keep it simple, few parts. Heads: static spots and quick lines, cheeky audience sweeps. Strobes: lots, short, on every chorus; blinders on every hit. Ideas: near-black breakdown, then everything. Avoid: elegance (fine fades, slow cycles).

### Pop
Feel: bright, polished, colourful. Palette: saturated candy colours in pairs (magenta + cyan, orange + blue, pink + violet) with white sparkle. Face: warm, constant, present (artist in focus). Backlights: `color_cycle`, `chase`, `pulse` on `beat`. Heads: tidy choreography: fans, symmetrical sweeps, circles on the chorus; stage first, audience on the hook. Strobes: occasional, white `flash` on the hook/last chorus. Ideas: colour change per section, a verse in one colour and the chorus its complement. Avoid: dirty colours (dark red + green), strobing every chorus.

### Chanson / singer-songwriter
Feel: words first, intimate. Palette: warm amber, candle, deep blue night, one soft accent. Face: warm, the main light, never off. Backlights: soft wash, slow `fade`/`pulse` on `onset` or `bar`. Heads: static spots on the singer, the guitar, the pianist; at most a tiny slow sweep once. Strobes: none (`rules.avoid: [strobe, flash]`). Ideas: darken for a quiet verse, a gradual rise of colour on the last chorus, a long fade to dark. Avoid: chases, flash, audience beams. Often suits `restrained`.

### Folk / acoustic
Feel: organic, natural, communal. Palette: earthy ambers, greens, soft blues, warm whites. Face: warm, wide and gentle. Backlights: slow `color_cycle` (8+ beats per colour) or static washes in tune with the mood; light that "breathes" (`pulse` `low` 40, long `decay`). Heads: stage wash, instrument spots. Strobes: none; flash only on exuberant dance numbers. Ideas: tonal changes like daylight to dusk across the set. Avoid: neon, hard sweeps.

### Jazz
Feel: smoky, sophisticated, improvised. Palette: amber, deep blue, burgundy, violet; a muted accent. Face: warm, soft, maybe slightly low. Backlights: slow washes; shifts follow solos rather than the beat. Heads: performer spots (`singer`, `sax`, `piano`...), slow movement. Strobes: none. Ideas: raise a spot on the soloist, drop the rest; slow colour drifts. Avoid: beat-synced chases (jazz swings and the tempo drifts); prefer `onset` or `free`. Use ranges for solos if the analysis splits them badly.

### Blues
Feel: raw, warm, late-night. Palette: deep blue, amber, red, little white. Face: warm, slightly low. Backlights: slow `pulse` on `bar`, blue/amber contrast. Heads: spots on the guitarist during solos. Strobes: none or one flash on a big turnaround. Ideas: blue verses, red or amber on the solo, the last chorus a bit brighter. Avoid: bright neon, fast cycles.

### Soul / funk
Feel: groove, warmth, swagger. Palette: amber, magenta, purple, gold, with warm whites; funk can go brighter (orange, green, magenta). Face: warm and bright. Backlights: `pulse` on `beat`/`kick`, `chase` locked to the groove (syncopated `half_beat` only while the resulting rate stays within the cap). Heads: swaying `line` sweeps on stage, fans on horn hits. Strobes: rare, white flashes on horn stabs. Ideas: accents (`flash`) on stabs and breaks, build the last vamp. Avoid: cold colours, random chaos.

### Reggae
Feel: relaxed, sunny, rolling. Palette: green, yellow, red (use sparingly or if the user wants it), warm amber, golden. Face: warm, generous. Backlights: slow `pulse` on `bar` or `beat` (half-time groove), gentle colour steps (`beats_per_color` 8). Heads: slow `line` or `circle` with small amplitude, mostly on stage. Strobes: none. Ideas: sun-like washes, a dub passage with echo-like fades. Avoid: fast chases, aggressive colours.

### Hip-hop / rap
Feel: punchy, rhythmic, urban. Palette: purple, magenta, cyan, red, white; high contrast, often darker stages. Face: front on the MC, bright and clean; vocals first. Backlights: hard `pulse`/`flash` on `kick`, `chase` on 808 patterns, blackouts on stops/drops. Heads: sharp positions (snap to a spot), `line` sweeps in the hook, audience sweeps at drops. Strobes: moderate, on drops and ad-lib hits. Ideas: blackout in the beat's gaps, a hard cut on the first beat of the hook. Avoid: soft washes that blur the rhythm, effects drowning the lyrics.

### R&B
Feel: smooth, sensual, modern. Palette: deep magenta, violet, blue, warm gold, rose; low-key. Face: warm and flattering. Backlights: slow `fade`, `pulse` on `bar`, gentle `color_cycle`. Heads: slow `eight`/`circle` of small amplitude, light on the singer. Strobes: none or rare. Ideas: low level, slow colour glides, a lift on the bridge. Avoid: harsh white, fast chases.

### Electronic (general)
Feel: hypnotic, designed. Palette: strong, often limited (blue/white; magenta/cyan; acid green; UV). Face: usually none (see `show-types.md`). Backlights/uplights/pixel bars as the main players. Heads: beams with `sweep` as the signature; audience sweeps are normal in this style. Strobes: generous on drops, with the cap clearly agreed. Ideas: builds with rising sync speed (`bar` -> `beat` -> `half_beat`), a blackout then a drop hit, breakdowns with static colour.

- **House**: warm, groovy, 120-128 BPM. Palette: magenta, orange, violet, warm white. Pulses on `kick` (4-on-the-floor), `chase` on `beat`, relaxed sweeps. Strobes on drops only, short.
- **Techno**: cold, hypnotic, 125-140 BPM. Palette: blue, white, red or UV; very limited. Repetitive mechanical effects (`chase` `left_right`, `flash` on `kick`), long builds, minimal colour changes, heavy strobe on peaks.
- **Drum & bass**: fast (170+ BPM, feels half-time at 85). Use `bar`/`beat` sync (not `half_beat`), raw contrast, blackouts on the break, `flash` on `bar`/`downbeat` (never on every kick or snare at 170 BPM), neon accents. Strobes on drops.
- **Trance**: emotional, uplifting, long builds. Palette: blue, violet, cyan, white, pink. Long `color_cycle`s, big sweeps and fans on the lift, blackout + silence before the drop, strobes on peak.

### Classical / orchestral
Feel: refined, narrative. Palette: warm whites, soft amber, slight blue, deep red for drama; very restrained. Face: soft, even, warm (musicians must read their scores). Backlights: slow washes, `fade` over 16+ beats; light changes follow the music's movements, not the beat. Heads: soft spots on soloist/conductor; no sweeps. Strobes: none. Use `restrained`; ranges in seconds for big movements. Ideas: slowly shifting colour temperature; dark before a quiet entrance. Avoid: any beat-synced effect, sudden hits, saturated colour.

### World music
Feel: depends on the tradition: ask the user or infer from instruments and tempo. Palette: take cues from the culture and mood the user describes (warm earth tones for acoustic traditions, jewel colours for festive dance); avoid stereotyped or inappropriate cultural symbolism (do not default to national flag colours unless asked). Face: warm. Rhythm-driven styles (Afrobeat, salsa, cumbia, Balkan brass): pulses and chases locked to `beat`/`half_beat`, brisk sweeps on stage, flashes on stabs. Meditative or vocal traditions (fado, flamenco ballad, kora, Gnawa): restrained, warm, spot-based. Strobes: only in club/dance contexts.

### Gospel
Feel: uplifting, communal, emotional crescendos. Palette: warm gold, white, amber, rich blue/violet; white and gold at peaks. Face: bright and warm (the choir and soloist must be seen). Backlights: swelling washes, `fade` in on crescendos, `pulse` on `beat` on joyful numbers. Heads: wide, gentle fans and sweeps over the choir and (when uplifting) the audience. Strobes: none. Ideas: build gradually to a full white-gold finale; blackout rarely. Avoid: aggressive colours and hard effects.

### Unknown genre
Do not guess a genre from the file name. Use the generic method on the analysis (tempo, density, energy spread), ask the user for the mood in three words, pick a palette from that, start from `follow`, keep strobes off, and say you are doing so. After the first play, ask what felt wrong (too busy? too dark? too sweet?) and adjust the palette, speed and density.
