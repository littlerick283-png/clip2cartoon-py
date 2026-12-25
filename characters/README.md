# Character spec reference

A character is a small JSON file. Any key you leave out uses the default.
Build one with `python tools/build_character.py --spec my_guy.json`, or just pass it to
`main.py -c my_guy.json` (it builds itself on first use and rebuilds when you edit it).

Start from a preset and change a few things:
```json
{"preset": "alien_cowboy", "hat": "tophat", "outfit_color": "#5a1a2a"}
```

## Presets
| Name | Look |
|---|---|
| `alien_cowboy` | Gray alien, cowboy hat, navy suit, red striped tie, flag pin, ranch porch |
| `hero` | Human, short brown hair, blue t-shirt, studio spotlight |
| `robot` | Metal head, glowing cyan eyes, orange hoodie, outer space |
| `fox_wizard` | Orange fox, pointy ears, white snout, purple wizard hat and hoodie |
| `alien_rally` | Alien in a red cap and navy suit at a podium, flag-backdrop rally with a crowd |
| `field_alien` | Bald gray alien, white tee with flag patch, gold dog-tag chain, hemp field |
| `press_alien` | Light gray alien, white tee, gold "E" chain, PRESS badge on a lanyard, desert checkpoint |
| `staffer_a` / `staffer_b` | Plain background officials in dark suits and red ties (no background, for scenes) |
| `detective` | Stocky detective, short dark hair, white dress shirt with a loosened tie (no background, for scenes) |
| `tank_alien` | Gray alien in a white tank top with a gold "E" chain (no background, for scenes) |
| `interrogation_set` | Just the set: cinder-block interview room plus a long metal table, for a scene's `background` and `foreground` |
| `briefing_alien` | Gray alien in a khaki polo with a STAFF lanyard badge, briefing room |

## Keys
| Key | Values | Default |
|---|---|---|
| `snout` / `snout_color` | `true` adds a lighter muzzle patch (animals) | `false` |
| `cheeks` / `cheek_color` | blush circles | `true` |
| `hat_text` / `hat_text_color` | text printed on the hat front; `\n` for two lines | none |
| `hat_color` / `hat_accent` | colors (accent = band, bill, pompom, stars, jewels) | tan / brown |
| `glasses` / `glasses_color` | `none`, `round`, `shades` | `none` |
| `mask` / `mask_color` / `mask_accent` | `luchador`: full head mask, face panel in the accent color, open mouth (round heads) | `none` |
| `chain` / `chain_color` / `pendant` | gold neck chain, with letters on the pendant (e.g. `"E"`) | off |
| `badge` / `badge_color` | ID card on a lanyard with this header text (e.g. `"PRESS"`, `"STAFF"`) | none |
| `outfit_color` / `shirt_color` | colors | blue / off-white |
| `tie` / `tie_color` | `true` adds a striped tie (suit only) | `false` |
| `prop` / `prop_color` | `mic`, `cup`, `bag`, `phone` held in the right hand, or `belt` over the shoulder | `none` |
| `podium` / `podium_color` | podium in front of the character | off |
| `bg_color` / `bg_color2` | colors for `plain`, `gradient` and `studio` | dark / slate |

## What gets built
```
body.png  eyes_open.png  eyes_blink.png  brows.png  background.png  [foreground.png]  character.json
mouths/A..H,X.png
expressions/happy|angry|surprised|sad/brows.png   (+ surprised/eyes_open.png)
```
Expressions are made of eyebrows plus eyelid shapes over the eyes: happy = smiling
eyes, angry = lids slanting in, sad = lids drooping out, surprised = raised brows and
bigger eyes.

## Using your own art instead
Make the same files at one shared canvas size with transparent backgrounds. Only
`body.png`, `eyes_open.png`, `eyes_blink.png` and `mouths/A-F.png` are required. Add
`expressions/<mood>/` folders with any of `body.png`, `eyes_open.png`,
`eyes_blink.png` and `brows.png` to give that mood its own look.

Mouth shapes: A = closed (M B P), B = clenched teeth (K S T), C = open (EH),
D = wide open (AA), E = rounded (AO ER), F = puckered (OO W), G = teeth on lip (F V),
H = tongue up (L), X = resting.

## Add-ons (extras): any look without new code
List shapes in `"extras"` and pin each to a landmark. Head landmarks move with the head.
```json
"extras": [
  {"shape": "polygon", "anchor": "cheek_right", "points": [[0,-14],[9,6],[0,14],[-9,6]], "color": "#1c2a44", "outline": false},
  {"shape": "line", "anchor": "forehead", "offset": [-60, 10], "points": [[0,0],[40,-12]], "color": "#a05a48", "width": 5},
  {"shape": "box", "anchor": "chest_left", "size": [120, 70], "color": "#c8a040", "radius": 10},
  {"shape": "text", "anchor": "chest_left", "size": [0, 40], "text": "BOSS", "color": "#2a1e14", "outline": false},
  {"shape": "circle", "anchor": "ear_left", "offset": [-6, 40], "size": [22, 22], "color": "gold"}
]
```
Shapes: `circle`, `ellipse`, `box` (+`radius`), `line`, `polygon` (`points` relative to the anchor),
`star`, `text`. Options: `offset`, `size`, `color`, `outline` (true / false / a colour), `width`,
`layer: "top"` (head only: drawn over hair and hats).
Landmarks: head = eye_left, eye_right, forehead, head_top, nose, mouth, chin, cheek_left,
cheek_right, ear_left, ear_right; body = neck, chest, belly, chest_left, chest_right,
shoulder_left, shoulder_right, arm_left, arm_right.

## Faces (eyes, brows, teeth, mouth)
`"eye_shape"`: round | narrow | wide | sleepy (heavy upper lids) · `"eye_size"`: 1.0 (0.85 small, 1.2 big)
`"brow_shape"`: straight | arched | unibrow (thickness: `"brow_size"`)
`"teeth"`: normal | gap | gold | missing | braces | buck (buck teeth show even with the mouth closed)
`"rest_mouth"`: smile | smirk | flat | frown (the closed-mouth line)
`"lips"`: thin | full, `"lip_color"` · `"mouth_size"`: 1.0 (1.2 wide)
`"pattern_colors"`: colours for tiedye / rainbow outfits, e.g. ["#9cc4e4", "#eef5fb", "#7aaed8"]

## Face shape and studio finish
`"face"`: round (default) | oval | square | long | wide | heart | jowly. The jaw, chin, ears
and beard all follow it. Pick the closest to the real person: it does more for "that's him"
than any other single option.
Every shaded character also gets: a neck that follows `build`, a soft shadow under the chin,
gloss on hair and hats (not on locs/braids/afro/curls), glints on glasses, heavier outlines
along bottom edges, and a coloured **rim light** picked from the backdrop (blue/purple on the
stage, warm in the store). `"rim_light": "none"` turns it off, `"rim_light": "#ff6a3a"` forces
a colour, `"rim_strength": 0.6` sets how strong.

## Laugh mood
`laugh` squeezes the eyes shut with happy tears and blush, swaps lip sync for a big open
laughing mouth on loud bursts and a toothy grin between them, and tips the head back with
quick chuckle bobs. Use it like any mood: `[laugh]` in a script, `--base-mood laugh`, or
`"moods_at": [[9, "laugh"]]` in a scene.

## Facial hair
`"facial_hair"`: none | mustache | thin_mustache | stubble | goatee | van_dyke (goatee + thin
mustache) | chinstrap | boxed (short trimmed beard + mustache) | beard | full (beard + mustache).
Beards follow the actual face shape (round faces too), so they never stick out like a block.
`"beard_size"` > 1 lets beard/full/goatee hang below the chin. Colour: `"hair_color"`, or
`"beard_color"` for a beard that differs from the hair (grey beard, dark hair).

## Suits, ears, ski masks
`"vest"`: a waistcoat colour for a three-piece suit · `"tie_stripes": false`: a plain solid tie.
`"ears": "small"`: small ears tucked close to the head.
`"mask_holes": "skin"`: balaclava eye and mouth holes show the face instead of dark holes.

## Hair, patterns, jackets
Hair: none, short, spiky, long, bun, curly, afro, swept, balding, powdered, **locs**,
**braids** (cornrows + two hanging braids), **buzz**, **mohawk**, **ponytail**.
Outfit patterns: tiedye, plaid, rainbow, **argyle**, **stripes**, **pinstripe**, **polka**.
`"pattern_colors"` sets the accent colours (argyle: [diamonds, lines]; stripes/polka: [stripe/dot]).
`"jacket": "open"` + `"jacket_color"` puts an open jacket over any outfit (sleeves follow it).

## Backdrops
Built in: ranch, studio, city, office, space, jungle, rally, field, rooftop, checkpoint, ring,
curtain, briefing, interrogation, classroom, hotel_room, riverbank, trading, promo, elevator,
suburb, suburb_night, coin_store, desert_base, war_room, backstage, dawn_field,
**corner_store**, **kitchen**, **gym**, **bar**, **car_interior**, **bedroom**, **stage**,
**night_street**, **park**, **night_office**, plain, gradient. All work for vertical (1080x1920) too.
Custom pictures go in `characters/backgrounds/` and are referenced as
`"background": "characters/backgrounds/name.png"` so they travel with the project.

## Resting arms (automatic)
Arms hang at the sides whenever no gesture is playing, and every gesture lifts from that rest
pose and drops back to it, so hands never pop in from off-screen. In one-handed gestures the
other arm stays at the side. Arm thickness and position follow `build`.

## Living motion (automatic)
Eyes glance left/right every few seconds when idle; hair that hangs behind the head (long,
locs, ponytail) swings a beat behind head turns; blinks follow the mood (slow and heavy when
sad or sleepy, a double blink on a surprise, a blink on each mood change); the closed mouth
between words matches the mood (frown when sad, tight line when angry or scared, smirk when
smug). Breathing is the slow rise and fall that was already there.

## Body language in scenes
Listeners now look at whoever is talking (eyes and a slight head turn), glance back at the
camera now and then and give small nods; speakers glance at the others. Per character:
`"idle": "cross"` holds a resting pose between gestures (cross, hips, steeple, chin...),
`"react": false` turns the listening behaviour off. Solo videos: `--idle-pose cross`.

## Look rules
Every build is checked: unknown options and typos get a "did you mean" hint, invalid colours
are flagged, and colours that blend into the background, awkward hat/hair combos and props
hidden by podiums get a warning. The option lists come straight from the drawing code.

## Poses, moods, actions
Poses (21): point, point_l, fist, open, shrug, wave, punch, cross, thumbs_up, finger_wag,
facepalm, phone_ear, steeple, hips, salute, clap, count, head_scratch, celebrate, chin, hands_up.
Moods (11): neutral, happy, angry, surprised, sad, smug, scared, confused, disgusted, sleepy, laugh.
Scene actions: lunge, knockback, hop, shake, step_in, step_back, fall, jump_in, dodge, shove,
bounce, sink, rise, enter/exit_left/right (walk), slide_in/out_left/right.
