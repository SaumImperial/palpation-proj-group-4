# Module C: search patterns and machine learning

How the app describes an examination as a search strategy, and how it compares examinations with
each other. Ported from Carla's prototype (`carla/prototype`, 26 November 2026) onto our data
model. Every threshold below is in `api/config.py`; the guessed ones are in the **Estimated values**
panel. The references are in [references.md](references.md).

| File | What it does | Served by | Shown in |
|---|---|---|---|
| `api/analysis/patterns.py` | search pattern of one examination: regions, sequence by area, direction of travel, strip / circular / radial label, episodes and thirds, trajectory images | `GET /exams/{id}/patterns`, `GET /exams/{id}/path-images` | Paths tab |
| `api/analysis/under.py` | moments examining under the lifted breast (estimate, needs the 3D model) | measures `under_<breast>_s`, the *under* area in the patterns, `u` in the exam samples | Paths tab, 3D view, measures |
| `api/ml/similarity.py` | motion motifs over every examination, and four similarities between examinations | `GET /analysis/similarity` | Paths tab, Compare → Similarity |

Like the rest of module C, these use module B's output only (`processing.Processed`: cleaned
samples, contact, presses) plus the geometry and the 3D model. They never read the raw files.
The measures, checklist and technique styles (`metrics.py`, `technique.py`, `styles.py`) are
described in [MODULES.md](MODULES.md) and [FEATURES.md](FEATURES.md).

## Search pattern of one examination (`analysis/patterns.py`)

We did not invent methods here: each step applies a published technique, and the response
carries the references.

**Moments used.** Every row where a finger touches (above the contact force, 0.25 N), taking the
finger that presses harder when both do, merged into one path in time. When a recording has fewer
than `PATTERN_MIN_CONTACT_ROWS` touching rows (60, about 5 s: the force sensor failed) the analysis
uses movement over the breasts instead, and says so (`source: "motion"`, a note, and a badge in the
Paths tab).

**Areas and the sequence by area.** Each moment is put in an area of the nearer breast: the centre
(within `PATTERN_CENTRE_MM`, 20 mm, of the breast circle's middle), one of the four quadrants
(upper = towards the head, outer = away from the midline: the app's own quadrants, as in the
coverage measures), *under* the breast (see below), or the periphery (outside the breast circle
× `BREAST_MARGIN`). Quadrants are the areas CBE teaching uses (Saslow et al. 2004). Consecutive
moments in one area form a *visit*; flickers shorter than 0.25 s and under 3 rows are dropped.
The visit sequence is treated like an eye-tracking scanpath: a first-order Markov transition table
with Krejtz et al.'s (2015) transition and stationary entropies (normalised by log2 of the number
of areas, so 0 = always the same next area and 1 = any area equally likely), the order of first
visits, revisits, time per area, and a region string for string-edit comparison (Cristino et al.
2010; Anderson et al. 2015).

Carla used the centroid of each breast mound of the 3D model as the middle and 95 mm as the edge;
we use the geometry's breast circles so the areas match every other measure in the app.

**Direction of travel.** Headings are measured on the path after a `PATTERN_SMOOTH_S` (2 s) moving
average, which removes the small circles made at each spot, and resampling every `PATTERN_STEP_MM`
(4 mm), so staying in one place does not count as a direction. Convention: 0° = towards +z (right
of the top view), 90° = towards the feet, −90° = towards the head; the Paths tab draws the rose in
the same orientation as the top view. Reported: the 16-direction rose, the circular mean and
resultant length, the axial resultant length and main axis (angles doubled, for the orientation of
a line), the share of path along the head–feet axis and across it, reversals along the main axis,
and, relative to the breast's middle, the shares of motion going round it (tangential) and towards
or away from it (radial), with the sense of rotation (Fisher 1993, chapter 2; Berens 2009).
Tortuosity, raw over smoothed path length, measures the small circling CBE technique asks for at
each spot.

**Pattern label (provisional).** The three patterns taught for CBE (Saslow et al. 2004; Laufer et
al. 2017 classify technique into the same families):

| score | definition | label when |
|---|---|---|
| strip | axial resultant length × min(1, 0.5 + reversals per 100 mm) | ≥ 0.30 and the largest |
| circular | (tangential − radial share) × rotation consistency | ≥ 0.20 and the largest |
| radial | radial − tangential share | ≥ 0.20 and the largest |

Otherwise the part is *mixed*; parts with fewer than 6 resampled steps are *too short*. The
thresholds (`PATTERN_MIN_SCORE`) were set by Carla on synthetic strips, circles and spokes
(`tests/test_patterns.py` checks the first two) and are not clinically validated. Most real
examinations come out *mixed* or *strip*; that is a finding, not a failure of the method.

**Parts.** The same statistics are given for the whole examination, each breast, each *episode*
(split where the hand lifts for more than `PATTERN_PAUSE_S`, 3 s, or moves to the other breast for
at least 2 s; parts shorter than `PATTERN_MIN_EPISODE_S`, 2 s, join their neighbour) and three
*thirds* with equal amounts of contact (early / middle / late), so the pattern can be followed
through the examination. "Each breast" means the nearer breast, periphery included, so a hand that
crosses the gap between the breasts without lifting changes breast when it passes the midline, and
the moments just outside a breast circle belong to that breast's part while staying *periphery* in
the sequence by area. In the Paths tab, click an episode or a third on the timeline.

**Trajectory images.** The contact path drawn in three views (from above, from the feet, from the
side) at one fixed scale, brightness = time spent (log-compressed). This is the representation the
previous analysis of this data set used for its autoencoder (Ding 2023), and the input of the
*shape* similarity below.

## Under the breast (`analysis/under.py`)

The 3D model is rigid, but in the lab the examiner lifts the breast to feel the fold underneath it
(the inframammary fold); the tracked fingertip then sits where the model's mound would be. The
videos show this in most examinations, but eight clips cannot train a classifier, so the estimate
is geometric. A touching moment is marked *under* when, with the model moved to this recording's
fitted position (`model_fit.py`), the fingertip is

- within `UNDER_FOOTPRINT_MM` (20 mm) of the mound, seen from above,
- no more than `UNDER_RIM_MARGIN_MM` (5 mm) above the chest wall just outside the mound, and
- at least `UNDER_INFERIOR_MM` (25 mm) towards the feet from that mound's middle.

Height alone is not enough, because pressing on top flattens the silicone by several centimetres;
the "towards the feet" test keeps deep presses on the upper slope out. On the recordings we checked,
from none up to about a tenth of the contact time qualifies. The estimate gives the measures *time
under the right / left breast*, the *under* area of the search pattern, and magenta dots in the 3D
view ("Under the breast (estimate)"); in the 3D view the fingertip turns magenta while it is there, with
an "Under the breast" badge and the time spent there so far among the live metrics, and the 2D view's
"Right now" says so beside the finger. Magenta is used for nothing else in the app, so it is not taken
for the greens of palpated tissue, light pressure or a group. Without the 3D model
(`scripts/make_mesh.py`) it is left out.
Check it against the aligned videos; the thresholds are provisional. Carla also tried the finger's
orientation as a palm-up cue and dropped it: the sensor sits differently on the nail in each session.

## Motion motifs and similarity (`ml/similarity.py`)

Worked out over every examination the first time it is asked for (about a second for all the study's
recordings) and kept in memory until another folder or version is opened.

**Motion motifs (Ding 2023, reproduced).** Each examination's contact path is cut into
`ML_WINDOW_S` (5 s) windows that start every three quarters of a window (the sliding window of Lu
2022 and Ding 2023, who used 4.2–5.4 s at 10 Hz). Each window is drawn as three 32 × 32 stroke
images centred on itself (± 60 mm), embedded with PCA of the images (eigen-images, Turk & Pentland
1991; 16 components) and grouped by k-means with k from 3 to 8 chosen by the mean silhouette
(Rousseeuw 1987; Ding used the elbow method and k = 6). Each examination gets a motif timeline and
a motif mix (share of its windows in each motif); the window nearest each motif's middle is shown
as its typical picture. With 14 or 15 examinations the motifs describe local motion shapes (as Ding
found), not whole-examination strategies; the search pattern above covers those.

Carla's version can also embed the windows with a convolutional autoencoder (PyTorch; Masci et al.
2011). We left that out: PyTorch is far too large for the deployed backend, and PCA was already her
fallback. It uses a few lines of numpy (PCA, silhouette), our own seeded k-means (`styles._kmeans`) and scipy's
hierarchical clustering. (Saad's route model and classifier in `api/ml/` do use scikit-learn.)

**Four ways to say how alike two examinations are.** Each is a standard method; all four are shown
so you can see where they agree:

| measure | distance | reference |
|---|---|---|
| motion motifs | Hellinger distance between the motif mixes | Ding 2023 pipeline |
| overall shape | distance between PCA embeddings of the whole path in three views | Turk & Pentland 1991; Liang et al. 2021; Li et al. 2019 |
| path | dynamic time warping between the smoothed top-view paths resampled to 100 points (mm per step) | Sakoe & Chiba 1978; Berndt & Clifford 1994 |
| region sequence | edit (Levenshtein) distance between region strings, divided by the longer one | Cristino et al. 2010; Anderson et al. 2015 |

Each distance table is summarised by average-linkage clustering with k from 2 to 5 by silhouette
(Sokal & Michener 1958), a 2-D map by classical multidimensional scaling (Torgerson 1952), and the
three nearest examinations.

## What the previous students did, and what this adds

Lu (2022) and Ding (2023) used only the left-hand positions, cut them into short windows, drew
images (time plots at 28 × 28, then three orthographic views at 64 × 64), trained convolutional
autoencoders / a multi-view VAE and ran k-means (k = 6 by elbow); the clusters were interpreted by
watching video clips, and neither computed coverage, pressure, dwell, area or search-pattern
measures, nor compared junior with senior examiners. We keep their window → image → embedding →
k-means pipeline as the motion motifs (both fingers, contact only, k by silhouette) and add the
area, direction and part measures above so an examination can be read as a search strategy.

## Still missing from the lab

Nipple positions (the areas use the breast circle's middle), lump positions, the confirmed
model-to-tracker transform, confirmation of which breast is the patient's left (the app assumes +z
is the left breast, see `config.BREAST_LABELS`), experience levels (for junior vs senior
comparisons) and calibrated pressure bands.
