# Module C: analysis and ML (`api/analysis.py`, `api/patterns.py`, `api/ml.py`)

**Inputs:** module B outputs (cleaned finger positions, glitch-clipped
forces, palpation sites, contact mask, pressure map) plus the scalar session
fields (`participant`, `sample_rate_hz`, `duration_s`), the breast model's
vertices and region flags, and the `Lump` list.

**Outputs:**
- per-session summary report and feature vector (`analysis.py`)
- group statistics across sessions (`analysis.py`)
- search-pattern analysis of one examination, part by part (`patterns.py`)
- motion motifs and session-to-session similarity (`ml.py`)

**Forward-only rule:** never touches raw sensor arrays (`Session.readings`)
and never reads files. Consumes B's outputs only.

## Summary report and features (`analysis.py`)

`session_report()` gives time per pressure band (stronger finger per frame),
mean/peak force over contact, % area palpated (breast-mound vertices of the
model within 12 mm of a press, or a disc-over-hull estimate without the
model), time per quadrant (split at each mound's centroid as a nipple proxy)
and lump contacts (empty until `data/lumps.csv` exists). Every estimate is
listed in the report's `notes`. `session_features()` flattens a report, the
sites summary and metadata into one row (`FEATURE_NAMES`); `group_stats()`
gives mean ± sd per group (`role`, `experience_level`, `has_pressure_pad`).
Served by `GET /sessions/{id}/report`, `GET /analysis/features` and
`GET /analysis/groups`.

## Search-pattern analysis (`patterns.py`)

Served by `GET /sessions/{id}/patterns` and shown in the session page's
**Paths** tab. We did not invent methods here: each step applies a published
technique and the response carries the references.

**Frames used.** Contact frames (force at or above the first band edge) of
whichever finger presses harder, merged into one track in time. When a
recording has fewer than 60 contact frames (the force channel failed, e.g.
ID016) the analysis falls back to *motion* frames over the breast mounds
and says so in `source` and `notes`.

**Regions and sequence by area.** Each frame is assigned to one of six
regions of the nearer breast (centre within 20 mm of the mound centroid,
the four quadrants: upper = towards the head, outer = away from the
midline, or *under* when the fingertip is estimated to be beneath the lifted
breast, see below) or to the periphery beyond 95 mm. Quadrants are the regions CBE
teaching uses (Saslow et al. 2004). Consecutive frames in one region form a
*visit*; flickers shorter than 0.25 s are dropped. The visit sequence is
treated like an eye-tracking scanpath: a first-order Markov transition
matrix with Krejtz et al.'s (2015) transition and stationary entropies
(normalised by log2 of the number of regions, so 0 = perfectly predictable
order and 1 = uniform), the order of first visits, the number of revisits,
dwell per region, and a region string for string-edit comparison
(Cristino et al. 2010; Anderson et al. 2015).

**Directions.** Headings are measured on the track after a 2 s moving
average (removing the small circles made at each site) and arc-length
resampling every 4 mm (so dwell does not count as direction). Convention:
0° = towards +z (right of the top view), 90° = towards the feet, −90° =
towards the head; the UI draws the rose with the same orientation as the
top view. We report the 16-bin rose, the circular mean and resultant length
R, the axial resultant length and mean axis (angles doubled, for line
orientation), the share of path along the head–feet and across axes,
reversals along the dominant axis, and, relative to the breast centre, the
tangential and radial shares of motion with the sense of rotation (Fisher
1993, chapter 2; Berens 2009). `tortuosity` = raw over smoothed path length
measures the local circling that CBE technique asks for at each site.

**Pattern label (provisional).** The three patterns taught for CBE (Saslow et
al. 2004; Laufer et al. 2017 classify technique in the same families):

| score | definition | label when |
|---|---|---|
| strip | axial resultant length × min(1, 0.5 + reversals per 100 mm) | ≥ 0.30 and largest |
| circular | (tangential − radial share) × rotation consistency | ≥ 0.20 and largest |
| radial | radial − tangential share | ≥ 0.20 and largest |

Otherwise the part is *mixed*; parts with fewer than 6 resampled steps are
*too short*. The thresholds were set on synthetic strips, circles and spokes
(`tests/test_patterns.py`) and are not clinically validated. Most real
sessions are *mixed* or *strip*; that is a finding, not a failure of the
method.

**Segments.** The same statistics are given for the whole exam, each breast,
*episodes* (split where both fingers leave the model for more than 3 s or
the examiner moves to the other breast; parts shorter than 2 s are merged)
and three *phases* with equal numbers of active frames (early / middle /
late), so the pattern can be followed through the examination.

**Trajectory images.** `GET /sessions/{id}/path_images` draws the active
track in three orthographic views (top, front, side) at a fixed scale with
dwell as brightness (log-compressed). This is the representation the
previous analysis of this data set used for its autoencoder (Ding 2023).

**Under the breast (`analysis.under_mound_mask`).** The model is a rigid,
undeformed surface; when the examiner lifts the breast and palpates the
inframammary fold, the tracked fingertip sits where the mound would be. The
videos show this happens in most exams, but eight handheld clips cannot
train a classifier, so the estimate is geometric. A contact frame is marked
*under* when the fingertip is within 20 mm of the mound's footprint in the
top view, no more than 5 mm above the surrounding chest-wall ring (nearest
top-surface vertex outside the mound), and at least 25 mm towards the feet
from the mound centroid. The height cue alone is not enough, because pressing
on top flattens the silicone by several centimetres (contacts reach 17 mm
below the ring in some sessions); the inferior cue keeps deep presses on the
upper slope out. On the 15 recordings 0 to 18 % of contact frames qualify.
The mask feeds `GET /sessions/{id}/path` (`under_mound`), the report
(`time_under_mound_s` per breast, feature `under_mound_s`), the *under*
region of the pattern analysis, and the viewer, which draws those contacts
in purple through the model. Check it against the aligned videos; the
thresholds are provisional. The finger orientation quaternion was tried as a
palm-up cue and discarded: the sensor's axis on the nail differs per session.

## Motion motifs and similarity (`ml.py`)

Served by `GET /analysis/similarity` (computed once per data state in a
background thread at start-up, cached in memory and in
`data/processed/derived_similarity.json`; shown in the Paths tabs of both
the session page and the Compare page).

**Motifs (Ding 2023 reproduced).** Each session's active track is cut into
5 s windows that advance by three quarters of their length (the sliding
window of Lu 2022 and Ding 2023, who used 4.2–5.4 s at 10 Hz). Every window
is drawn as three 32×32 binary views centred on its own centroid (±60 mm),
embedded by a convolutional autoencoder (three stride-2 convolutions to a
16-unit code, mirrored decoder, MSE, Adam, 80 epochs; Masci et al. 2011;
PyTorch from `requirements-ml.txt`) or, without PyTorch, by PCA of the
flattened images (eigen-images, Turk & Pentland 1991), and grouped by
k-means with k ∈ [3, 8] chosen by the mean silhouette (Rousseeuw 1987;
Ding used the elbow method and k = 6). Each session gets a motif timeline
and a histogram (share of its windows per motif); a representative window
per motif (nearest to the centroid) is shown as images. With 14 sessions the
clusters describe *local motion shapes* (as Ding found), not whole-exam
strategies; the pattern analysis above covers those.

**Four session distances.** Each is a standard method; all four are shown
so the reader can see where they agree:

| method | distance | reference |
|---|---|---|
| motif | Hellinger distance between motif histograms | Ding 2023 pipeline |
| shape | Euclidean distance between PCA embeddings of the whole-session three-view images | Turk & Pentland 1991; Liang et al. 2021; Li et al. 2019 |
| path | dynamic time warping between the smoothed top-view tracks resampled to 100 points (mm per step) | Sakoe & Chiba 1978; Berndt & Clifford 1994 |
| sequence | Levenshtein distance between region strings, normalised by the longer string | Cristino et al. 2010; Anderson et al. 2015 |

Each distance matrix is summarised by average-linkage agglomerative
clustering with k ∈ [2, 5] by silhouette (Sokal & Michener 1958) and placed
on a 2-D map by classical multidimensional scaling (Torgerson 1952).

## What the previous students did, and what we changed

Lu (2022) and Ding (2023) used only the left-hand XYZ, cut it into short
windows, rendered images (time plots at 28×28, then three orthographic
views at 64×64), trained convolutional autoencoders / a multi-view VAE and
ran k-means (k = 6 by elbow); the clusters were interpreted by watching
video clips and neither thesis computed coverage, pressure, dwell, region
or search-pattern metrics, nor compared junior with senior examiners. We
keep their window-image-autoencoder-k-means pipeline as the *motif*
analysis (both fingers, contact-aware, silhouette-chosen k) and add the
region, direction and segment measures above so the examination can be
read as a search strategy. See `docs/references.md` for the full list.

## Still missing from the lab

Nipple positions (regions use the mound centroid), lump positions, the
confirmed mesh-to-tracker transform, which breast is the patient's left,
experience levels (for junior vs senior statistics) and calibrated pressure
bands.
