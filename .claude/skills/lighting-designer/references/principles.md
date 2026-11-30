# Design principles

Short rules that make a show look designed rather than generated. Apply them in every genre and show type; `genres.md` and `show-types.md` say how loudly.

## 1. Contrast and restraint

- Lighting is perceived by difference. A chorus feels big only if the verse before it was smaller. Plan the dark moments first, then the bright ones.
- Not everything moves, not everything flashes. In any part, aim for one or two things that draw the eye (a chase, a sweep) over a calm base (a static colour wash). If every group runs a different effect at once, the eye sees noise.
- Fewer colours look better: 2-3 per song plus one accent. A single colour family with one contrasting hit beats a rainbow.
- Hold something back for the climax: a colour, the strobes, the audience sweep, 100 % level. When a part uses everything, the next part has nowhere to go.
- Silence and near-silence deserve almost no light movement. Let the light breathe (`fade`, slow `pulse` with a long `decay`) instead of following every note.

## 2. Colour

- Think in temperature. Warm (amber, orange, warm white, red) feels close, human, intimate, aggressive for saturated red. Cool (blue, cyan, ice white, violet) feels distant, night, tech, calm or melancholic.
- Complements make impact: blue against amber, magenta against green/lime, red against cyan. Use a complement as an accent, not as the base.
- Adjacent colours (blue, indigo, violet; amber, orange, red) feel harmonious: good for ballads, ambience, slow builds.
- Saturated red and deep blue look dim on camera and in the eye, white-ish tints look bright: finish a climax with white or a pale tint, not with the darkest colour.
- Warm white (`warm_white`) for faces and skin tones; `cool_white` makes people look sick. Do not colour the face light unless you mean a special effect.
- Pick the palette from the song (mood, lyrics, genre, key moments the user mentioned), then keep it recognisable for the whole song; vary by brightness and movement more than by hue.
- Name the palette in `palette:` and reuse the names: it keeps a song coherent and makes edits easy ("make the blue more purple").

## 3. Blackouts and dark moments

- A blackout (`accent` effect `blackout`, usually `at: end` of the part before a hit, or `at: start` of a dark entry) is the strongest tool in the vocabulary. One or two per song is plenty; use them before a big chorus, before a last chord, at a stop in the music.
- A near-dark part (level 15-30) before the climax multiplies the climax's impact.
- End songs deliberately: a long fade to dark, a final hit then blackout, or a held colour. The last part rarely stays at 100 until the audio stops.

## 4. Artist visibility

- In a concert the audience must see the artist: keep the face (front) light on, warm white, nearly always. Dim it for atmosphere (down to 40-60 % with `intensity`, or part `level`), but turn it off completely only for a deliberate silhouette moment, or in a DJ set.
- Backlights ("contres") carry colour and create depth. Strong backlight with no face makes silhouettes: beautiful for a few seconds, tiring over a whole song.
- Moving heads mostly light the stage: performers, drummer, floor. Hitting the audience's eyes with beams is punctuation for a big moment.
- Lead vocals, solos and speeches deserve a clean, calm light (static face, simple colour, quiet effects). Save the busy effects for instrumental passages and choruses.

## 5. Structure and dramaturgy

- Follow the song's structure: intro, verse, chorus, bridge, solo, outro each get a different state; repeated parts (chorus 1, chorus 2) get a small variation, usually growing.
- Do not peak on song one of a concert or in the first part of a song. Plan an arc: opening with presence, growth, a peak around two-thirds to three-quarters, a breath, a final high, a landing.
- Match the effect speed to the tempo and feel: half-time feel (slow groove) = `bar` or `beat` sync with slow cycles; double-time = `half_beat` or `kick`. A ballad at 70 BPM with `half_beat` chases looks frantic.
- Let transitions signal change: `cut` for hits and drops, `fade` over 2-8 beats for builds and releases.

## 6. Variety

- Every song has its own palette, signature effect, role for the moving heads and reserve for the climax (see SKILL.md, "Variety"). Choruses of the same song differ slightly (second chorus = bigger or different colour).
- Avoid the default recipe: "chase on the backlights + sweep on the sky position + flash on the downbeat on every chorus". Mix group roles and sync: a song might use `onset` pulses on the backlights and static heads; another a `color_cycle` on the uplights and `kick` flashes on the blinders.

## 7. Photosensitive safety

- Strobe frequency is capped at 4 Hz by default (`rules.strobe_max_hz`), in line with the common guidance of about 3-4 flashes per second at most. Flashes between roughly 3 and 20 Hz can trigger seizures in photosensitive people; the plan can never exceed 20 Hz.
- Raise the cap (up to 20) only if the user explicitly asks, and then warn them in their language: risk for photosensitive epilepsy, check venue and organiser rules, announce strobes to the audience (signs, announcement). Use the lowest rate that serves the effect. Anything above 3-4 Hz sits in the risky band: keep it short and occasional.
- Prefer short bursts (a few bars on a climax, a drum break) to long continuous strobing. Do not strobe an audience for a whole song.
- If the user says the audience or venue includes photosensitive people, children, or a venue that forbids strobes, set `rules.avoid: [strobe, flash]` and say so.
- The tools cap `strobe` and also thin `flash`, `pulse`, `chase` and `color_cycle` rates to `strobe_max_hz` (170 BPM on `half_beat` would be about 5.7 flashes per second; it is thinned and a build warning says so). Plan within the cap anyway, the thinning is a safety net, not a design tool: keep their rate (BPM/60 on `beat`, twice that on `half_beat`) at or below `strobe_max_hz`, and use `bar`/`downbeat` sync on fast songs.
- `rules.avoid: [strobe]` does not stop `flash`: for sensitive audiences use `[strobe, flash]`.

## 8. Be honest about limits

- You cannot hear or see the show: the choices come from the analysis (energy, attack density, tempo, structure) and the rig. Say so, and ask the user to judge by eye in QLC+.
- Recommend feedback from lighting professionals or experienced amateurs, especially for rig placement, haze/smoke needs and venue constraints.
