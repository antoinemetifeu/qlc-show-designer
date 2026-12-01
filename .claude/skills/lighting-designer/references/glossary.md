# Glossary for non-specialists

Use these plain explanations with the user, in their language. Plan words (in code) stay in English.

| Term | Plain meaning | In the plan |
|---|---|---|
| Fixture | one lamp or device | one entry in `read_rig` |
| Group | several fixtures that act together (all the backlights) | the keys under `groups:`, same names as in QLC+ |
| DMX | the signal that controls lights; each fixture listens on an address | handled by QLC+ |
| Universe | one DMX line (512 channels) | handled by QLC+ |
| Front light / face light | light from the front that makes the artist visible | group usually named `Face`; `static` warm white |
| Backlight ("contre") | coloured light behind the performers, creates depth and silhouettes | colour group; `color`, `pulse`, `chase` |
| Wash | a broad even colour over an area | `static` or `fade` on a colour group |
| Uplight | a light on the floor aimed upward, colouring walls and backdrops | `static`, `color_cycle`, `pulse` |
| Moving head ("lyre") | a lamp that pans and tilts to aim its beam | group with `sweep` and `position` |
| Pan / tilt | horizontal / vertical rotation of the head | `position` values (degrees) |
| Beam / spot | a narrow beam or spotlight | moving head, `static` with a `position` |
| Blinder | a very bright white light that "dazzles" the audience for hits | `flash` on `downbeat`/`kick`, accents |
| Strobe | very fast flashing | `strobe` (capped at 4 Hz by default); `flash`, `pulse`, `chase` and `color_cycle` follow the music and are thinned by the tools to the same cap: plan them within it too |
| Pixel bar | a bar made of many small LEDs, can run patterns | `chase`, `color_cycle`, `flash` |
| Chase | lights going on one after another | `chase`, `order` and `background` |
| Pulse | a light that hits on the beat and fades away | `pulse` with `low`, `decay` |
| Flash | a short bright hit | `flash` effect or `flash` accent |
| Sweep | movement of the beams back and forth or in circles | `sweep`: `shape`, `amplitude`, `bars` |
| Position | a named place where the heads point (audience, singer, floor...) | `position` and `define_positions` |
| Colour cycle | stepping through several colours | `color_cycle` with `colors` |
| Fade | a smooth change in brightness | `fade` effect, or `transition: {type: fade}` |
| Cut | an instant change | `transition: {type: cut}` |
| Blackout | everything off for a moment | `blackout` accent or effect |
| Look | one fixed lighting state ("blue night look") | `look` of a part |
| Level | how bright a whole part is | `level` (0-100) |
| Intensity | brightness of a single layer/look (multiplies with level) | `intensity` |
| Part | a section of the song (verse, chorus...) | the keys under `parts:` |
| Beat / bar / downbeat | the pulse of the music / a group of four beats / the first beat of the bar | `sync` values |
| Kick | the bass drum | `sync: kick` |
| Onset | the start of a note or sound | `sync: onset` |
| Cue | a lighting change at a moment of the show | part, `accent` |
| Accent | a one-off hit: flash, blackout, colour hit | `accents:` |
| Palette | the colours chosen for a show | `palette:` |
| Busking | playing the lights live, by hand | QLC+ virtual console (later milestones) |
| Timeline / Show (QLC+) | the track of the song with the lights placed along it | what `build` creates, one per song |
| Detached | an element you edited by hand in QLC+; qlc-show-designer no longer overwrites it | `build` report, `reattach` |
| 3D view | QLC+'s visual simulation of the stage | where to check positions and rotations |
| Haze / fog | mist that makes beams visible | not controlled by the plan; recommend for beam looks |

Tip: when a user asks for something in everyday words ("make it more explosive", "softer", "more mysterious"), translate it into: level (louder/quieter), sync speed (`bar` calmer, `half_beat` busier), colour temperature (warmer/colder), number of moving groups, and strobes/blackouts. Say what you changed.
