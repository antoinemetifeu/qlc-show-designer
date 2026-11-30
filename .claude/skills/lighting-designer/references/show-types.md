# Show types

The show type changes who is lit, what the light is for, and how loud it may be. Record it in `show.type`. If the user does not say, ask once (SKILL.md, step 3) or state your assumption.

## Live band concert (including busking venues, bars, small clubs)

- Purpose: the band must be seen and the music enhanced. The face (front) light is always on, warm white; backlights carry colour; heads light the stage (singer, guitar, drummer), with audience sweeps as punctuation.
- The timeline show in QLC+ is a design and demo tool: a real band varies tempo and structure, so the user may want to busk (play the lights live from QLC+'s virtual console); the plan is a base for that.
- Use the full range for rock and pop; restrain for acoustic bands. Plan the set's arc (see `dynamics.md`); do not use the best effects in song 1.
- Strobes and blinders: according to style (`genres.md`), on hits and climaxes.
- Check the rig: face, backlights, blinders, two or more heads is a good concert rig. If face or backlights are missing, say how that limits the result and what to add.

## DJ set / club

- Purpose: atmosphere and energy for dancers; the DJ is not the focus, so **no face light** (leave `Face` out of the plan, or at most a very low wash on the DJ if the user wants it).
- Continuity: one long journey, not isolated songs. If tracks are built separately, make each begin and end in a compatible state (fade-ins, held colours) and keep a common palette family with a different dominant colour per track.
- Build and release is the core mechanism: breakdowns go dark/calm, builds raise sync speed, drops hit with blackout + `color_hit`/`flash` + strobes + heads at the audience. Use `build` or `contrast` dynamics by default.
- Heads over the audience are normal here (beams in the haze); pixel bars, uplights, blinders and strobes are first-class tools.
- Strobe cap discussion (`principles.md` section 7) happens before raising it; clubs often have their own rules.

## Theatre, dance, circus

- Purpose: serve the performance; light tells the scene (place, time of day, emotion). Performers must be visible, always: keep a clean front or side wash on them, even in "dark" scenes (at least 30-40 %).
- No beat sync unless the piece is rhythmic: use `free`, `onset` or `bar` and long `fade` transitions (8-32 beats, `transition: {type: fade, beats: N}`). Cues follow the story and the music's phrases, so use ranges and `correct_structure` splits freely.
- Colour carries meaning: warm = day/intimacy, cold = night/distance, saturated = emotion. Use a small palette per scene and change it only at scene changes.
- Dance: sculpt with side light and backlights; heads for pools of light on the dancers rather than sweeps. Circus: brighter, more dynamic, with a clear spot for the act.
- Strobes: only when the director wants them, with the audience informed. `restrained` is often the right mode.
- Ask for the cue list (scene, mood, time) when there is one; map each scene to a part.

## Conference, corporate, ceremony

- Purpose: sobriety and legibility. The speaker is lit evenly (warm/neutral white face, 70-90 %), the background supports the brand or atmosphere with static or very slow colour (a brand colour in the palette if the user gives one).
- No effects tied to speech; minimal movement; no strobes or flash. `restrained`, use `rules.avoid: [strobe, flash]`.
- Music moments (intro video, walk-on, award, closing) can get a short controlled build, then back to the base look.
- Keep audience safety and comfort in mind: no beams in people's eyes.

## Wedding, private party, birthday

- Purpose: a warm, festive atmosphere that photographs well. Arc: arrival and ceremony (soft warm, restrained), speeches and dinner (steady, flattering, face visible), first dance (a dedicated song with its own romantic identity: slow colour changes, a single heads spot on the couple), party (dance-floor energy, pop/dance sheets).
- Palette: ask for the couple's or hosts' colours; skin-flattering warm whites and pastels in the early evening, saturated colours for the dance floor.
- Strobes: ask, and announce them; many guests are older or very young. If they accept it, prefer `flash` on `bar`/`downbeat` (never faster than the strobe cap). Blackouts and heads sweeps are fun for the dance floor.
- The rig is often small (a few pars and a head): design for it honestly and suggest cheap improvements (uplights along the walls, a front light for photos).

## Festival (shared rig)

- Purpose: each act has a short slot, often with a shared rig and a lighting operator or a house plan. Shows are built around an arrival look and a handful of strong looks, rather than detailed per-song programming.
- Be conservative with what you assume about the rig: the user's QLC+ model may be only part of the real stage. Use the groups of the project, avoid depending on exotic fixtures.
- Time is short: make an impactful opener, a quiet-to-loud arc inside each set, and a big ending. Keep colours consistent with the act's identity.
- Respect the headliner's hierarchy: openers use less of the rig (lower ceilings, less strobe) than the headliner, as the user directs.
- Strobes follow the festival's rules; ask the user.

## Combining types

Real events mix: a wedding with a DJ set (use DJ sheet after dinner), a concert with a theatrical encore. Build each segment with its own type; say which rules you apply to which segment.
