"""All settings in one place: folders, thresholds, units, geometry defaults, colours.

Thresholds come from the desktop prototype (fitted to the September 2021 study data).
Anything marked GUESS was estimated from that data, not given by the lab.
Change a value here and nowhere else; the browser gets the display settings from
GET /api/py/dataset, so nothing is typed twice.
"""

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

# where the data lives: data/ in the repo unless PALPATION_DATA_DIR is set.
# The lab's three version folders ("raw data", "high force filtered", "Moving average filter")
# go straight inside it. See data/README.md.
DATA_DIR = Path(os.environ.get("PALPATION_DATA_DIR", REPO_ROOT / "data"))
MODEL_DIR = DATA_DIR / "model"          # breast_mesh.json (scripts/make_mesh.py), surface_heightmap.npz
VIDEOS_DIR = Path(os.environ.get("PALPATION_VIDEOS_DIR", DATA_DIR / "videos"))
VIDEOS_FILE = "videos.csv"              # subject,video_file,video_offset_s (in the data folder)
VIDEO_TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm"}
MESH_FILE = "breast_mesh.json"
USERS_FILE = Path(os.environ.get("PALPATION_USERS_FILE", DATA_DIR / "users.json"))   # login accounts, see scripts/add_user.py
# the built front end (next build with PALPATION_DESKTOP=1 writes it to out/); the desktop app serves it from here
WEB_DIR = os.environ.get("PALPATION_WEB_DIR")

# the customer's three versions of the same recordings: key -> (folder name, label in the app)
VERSIONS = {
    "raw": ("raw data", "Raw data"),
    "hff": ("high force filtered", "High force filtered"),
    "maf": ("Moving average filter", "Moving average"),
}
DEFAULT_VERSION = "raw"
# raw files still carry each sensor's resting offset; the filtered ones were zeroed by the customer
FORCE_ZEROED = {"raw": False, "hff": True, "maf": True}
SUBJECT_PATTERN = r"ID\d+"          # a file is a recording only if its name starts with this

# recording
SAMPLE_RATE_HZ = 12.0            # rows per second (measured: about 11.9)
POSITION_LIMIT_MM = 660.0        # tracker's maximum range; anything beyond is a glitch
MIN_ROWS = 5                     # a recording shorter than this is rejected
MAX_DUPLICATE_TIMES = 0.05       # more repeated time stamps than this share means the file lost precision
ROUNDED_DIGITS = 3               # those copies kept 3 significant figures (e.g. 1.02E+01)
RESTORE_SEARCH_ROWS = 400        # how far ahead in the raw file to look for the next matching row

# force
FORCE_UNIT = "N"                 # newtons, from the customer's readme
CONTACT_FORCE = 0.25             # GUESS: resting noise reaches about 0.15 N, presses start above this
LIGHT_MAX_FORCE = 0.7            # GUESS: contact below this is "light" (typical press is 0.4-1.4 N)
MEDIUM_MAX_FORCE = 1.5           # GUESS: below this is "medium", above is "deep" (filtered peaks reach 4 N)
FORCE_AXIS_MAX = 4.2             # top of the pressure plot
FORCE_SPIKE_N = 5.0              # readings above this are sensor spikes, not presses (customer's readme)
FORCE_ZERO_S = 8.0               # raw files: resting force is the median of this many seconds at the start
FORCE_REZERO_JUMP_N = 0.4        # if the usual resting value later sits this far below the start, the sensor re-zeroed
FORCE_SPIKE_NEIGHBOURS = 1       # rows either side of a spike are dropped too (they catch its rise and fall)
LEVELS = ("light", "medium", "deep")

# processing
TRIM_MARGIN_S = 1.0              # time kept before first / after last contact
PRESS_MIN_S = 0.15               # shorter contact runs are ignored as noise
PHASE_MIN_S = 3.0                # shorter visits to a breast are merged away

# coverage
GRID_CELL_MM = 4.0               # size of one coverage cell
FINGER_RADIUS_MM = 6.0           # GUESS: area a fingertip press examines
LUMP_NEAR_MARGIN_MM = 8.0        # "near a lump" = within lump radius + this
BREAST_MARGIN = 1.15             # contact within radius*this belongs to a breast

# pressure pad under the model
# The pad is stored in the recording CSV itself: columns 17 onwards, one row of the
# grid after another. Some files leave those columns blank.
PAD_UNIT = "pad units"           # the customer has not said what the numbers mean
# GUESS: cell size and position fitted from the strongest pad cell under firm one-hand presses
# (12 subjects); good to about 30 mm, because the silicone spreads each press.
DEFAULT_PAD_LAYOUT = {"rows": 44, "cols": 52, "pitch_mm": 10.0, "x_of_row0": -186.0, "z_of_col0": -272.0}
PAD_BASELINE_PERCENTILE = 10     # resting level of a cell = this percentile over the recording
PAD_SMOOTH_FRAMES = 3            # frames averaged together to calm sensor noise
PAD_NOISE_FLOOR = 0.0008         # smaller rises are noise (99% of cells stay below about 0.001 with no press)
PAD_CONTACT_PEAK = 0.0015        # GUESS: a cell rising this much means someone is pressing
PAD_CACHE_SIZE = 2               # processed pad recordings kept in memory
PAD_DISPLAY_MAX = 0.004          # rise shown in the darkest colour

# geometry (used when the data folder has no geometry.json)
# GUESS: breast centres and size are the middle and spread of where the 15 subjects
# pressed. Lump positions are not in the data yet, so there are none.
DEFAULT_GEOMETRY = {
    "breasts": {
        "negZ": {"centre_x": 16.0, "centre_z": -112.0, "radius": 68.0},
        "posZ": {"centre_x": 3.0, "centre_z": 95.0, "radius": 68.0},
    },
    "lumps": [],
}
NAVEL = (174.5, 56.4, -16.4)     # from the customer's readme
# Coordinate.PNG looks at the front of the model, so +Z is the model's own left side.
BREAST_LABELS = {"negZ": "Right breast", "posZ": "Left breast"}
QUADRANTS = ("upper_outer", "upper_inner", "lower_outer", "lower_inner")
QUADRANT_LABELS = {
    "upper_outer": "Upper outer", "upper_inner": "Upper inner",
    "lower_outer": "Lower outer", "lower_inner": "Lower inner",
}

# file layout
# Optional files in the data folder (data/). None came with the study data;
# add them when the customer sends experience levels or lump positions.
VERSIONS_PARENT = "Backup"       # the version folders sit inside this, as on Teams
EXAMS_FILE = "exams.csv"
PARTICIPANTS_FILE = "participants.csv"
GEOMETRY_FILE = "geometry.json"
SURFACE_FILE = "surface_heightmap.npz"
NOTES_FILE = "trainer_notes.json"
EVENTS_FILE = "events.csv"      # what examiners said and when, from the video transcripts

# feedback tips
TIP_COVERAGE_GOOD_PCT = 85.0
TIP_QUADRANT_LOW_PCT = 50.0
TIP_DEEP_MIN_PCT = 5.0
TIP_LIGHT_MAX_PCT = 75.0
TIP_SHORT_EXAM_S = 90.0

# technique measures and the checklist (GUESSES until checked with the customer)
MAX_STEP_MM = 30.0               # a bigger move between two rows is a tracker jump, not travel
REVISIT_AFTER_S = 10.0           # touching a spot again after this long counts as going back over it
CHECK_SIDE_PCT = 50.0            # each breast needs at least this much coverage
CHECK_QUADRANT_DEPTH_PCT = 75.0  # share of quadrants that need a medium or deep press
CHECK_HOP_MM = 25.0              # median distance between presses for an ordered search
STYLE_GROUPS = 3                 # technique styles found by clustering
STEADY_MIN_ROWS = 30             # contact rows needed to judge steadiness
STEADY_WINDOW_ROWS = 12          # speed is averaged over about 1 second first

# search paths (GUESSES)
LANE_MM = 10.0                   # spacing of the ideal vertical strips (a fingertip covers about 12 mm)
COMPARE_POINTS = 80              # paths are resampled to this many points before Fréchet and DTW
HOP_MIN_MM = 2.0                 # press-to-press moves shorter than this have no clear direction
HOP_MAX_MM = 40.0                # longer moves are jumps to a new area, not part of the pattern
HOP_MIN_COUNT = 8                # fewer moves than this: too few to name a pattern
MIN_TRAVEL_MM = 300.0            # less finger travel than this: too little to judge efficiency
ROUTE_ZONES = 3                  # each breast is split into 3 x 3 zones for the learnt route
ZONE_MIN_S = 1.0                 # time in a zone before it counts as visited
ROUTE_TEACHERS = 3               # examiners the learnt route is taken from

# trained route model (api/ml/route_model.py); the model file is rebuilt from the data, never committed
ROUTE_MODEL_FILE = "route_model.pkl"
ROUTE_REPORT_FILE = "route_model_report.json"
ROUTE_STEP_MM = 10.0             # the finger's path is cut into moves of this length
ROUTE_LIFT_S = 1.0               # a lift longer than this starts a new run
ROUTE_TARGET_COVERAGE = 0.95     # planning stops once this share of the breast is pressed
ROUTE_MAX_STEPS = 1500           # safety limit per breast
ROUTE_MIN_GAIN = 0.15            # a move must reach at least this share of new tissue
ROUTE_GAIN_WEIGHT = 1.5          # how much reaching new tissue counts against copying the examiners

# expert vs novice classifier (api/ml/skill.py)
SKILL_C = 0.5                    # strength of the logistic regression (smaller = simpler)
SKILL_MIN_PER_GROUP = 3          # labelled examinations needed in each group before it runs
SKILL_SHUFFLES = 200             # permutation test repeats

# checks against the transcripts (api/ml/transcript_check.py)
CHECK_BEFORE_S = 12.0            # seconds before a lump report to look at
CHECK_AFTER_S = 2.0              # and seconds after (speech timing is approximate)

# search patterns (analysis/patterns.py, from Carla's prototype; GUESSES, see docs/analysis.md)
PATTERN_CENTRE_MM = 20.0         # within this of a breast's middle counts as its centre (nipple) region
PATTERN_PAUSE_S = 3.0            # a lift of the hand longer than this starts a new episode
PATTERN_MIN_EPISODE_S = 2.0      # shorter episodes join their neighbour
PATTERN_MIN_CONTACT_ROWS = 60    # fewer touching rows (5 s): the force sensor is not trusted, movement is used
PATTERN_STEP_MM = 4.0            # the path is resampled this often before the direction statistics
PATTERN_SMOOTH_S = 2.0           # smoothing that removes the small circles at each spot
PATTERN_MIN_SCORE = {"strip": 0.30, "circular": 0.20, "radial": 0.20}   # below these the label is "mixed"
# under the breast (analysis/under.py; GUESSES from Carla's prototype, to check against the videos)
UNDER_FOOTPRINT_MM = 20.0        # fingertip within this of the breast mound, seen from above
UNDER_RIM_MARGIN_MM = 5.0        # and no higher than the chest wall around the mound plus this
UNDER_INFERIOR_MM = 25.0         # and at least this far towards the feet from the mound's middle

# motion motifs and similarity between examinations (ml/similarity.py, from Carla's prototype)
ML_WINDOW_S = 5.0                # Ding (2023) used 4.2-5.4 s windows
ML_WINDOW_STRIDE = 0.75          # each window starts three quarters of a window after the last
ML_WINDOW_MIN_ACTIVE = 0.5       # a window needs this share of contact
ML_MOTIF_SIZE = 32               # window images are 32 x 32 pixels per view
ML_MOTIF_EXTENT_MM = 60.0        # half-width of the box a window is drawn in
ML_LATENT = 16                   # PCA components for the window images
ML_MOTIF_K_RANGE = (3, 8)        # number of motifs tried (the best silhouette wins)
ML_EXAM_K_RANGE = (2, 5)         # number of groups of examinations tried
ML_DTW_POINTS = 100              # each path is resampled to this many points before time warping
ML_SEED = 0                      # fixed, so the groups do not change between page loads

# playback and display
DEFAULT_TRAIL_S = 10.0
PLAYBACK_FPS = 30
SPEEDS = (0.5, 1.0, 2.0, 4.0, 8.0)
HAND_NAMES = {1: "Left index finger", 2: "Right index finger"}
HAND_COLOURS = {1: "#1f77b4", 2: "#d95f02"}
LEVEL_COLOURS = {"none": "#9e9e9e", "light": "#74c476", "medium": "#fd8d3c", "deep": "#de2d26"}
MISSED_COLOUR = "#3b4cc0"
LUMP_COLOUR = "#7b1fa2"
PAD_COLOURS = ("#dadaeb", "#54278f")     # small rise, large rise
GHOST_COLOUR = "#555555"

# 3D view (display only: none of these change a measure)
VIEWER_3D = {
    "palpatedRadius": 12.0,    # the model is tinted within this of a press (its vertices are ~6 mm apart)
    "dentRadius": 34.0,        # how far the dent under a pressing finger spreads
    "dentCore": 9.0,           # flat core of the dent under the fingertip
    "glowDepth": 25.0,         # dent depth shown in the full pressure colour
    "trailSeconds": 6.0,       # finger trail length
}
MODEL_FIT_CONTACT_N = 1.0        # presses at least this firm are used to fit the model's position per recording
MODEL_FIT_MIN_POINTS = 100       # fewer pressing samples than this: keep the shared alignment
APP_NAME = "Palpation Review"


# server
def users_json() -> Path:
    return USERS_FILE


def use_data_dir(folder: Path) -> None:
    """Make `folder` the data folder for everything: its model/ and videos/ are used from now on.
    The login file stays where it is."""
    global DATA_DIR, MODEL_DIR, VIDEOS_DIR
    DATA_DIR = Path(folder)
    MODEL_DIR = DATA_DIR / "model"
    if "PALPATION_VIDEOS_DIR" not in os.environ:
        VIDEOS_DIR = DATA_DIR / "videos"


def cors_origins() -> list[str]:
    """Origins allowed to call the API; the Next.js dev server by default (it proxies /api/py, so rarely needed)."""
    raw = os.environ.get("PALPATION_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    return [o.strip() for o in raw.split(",") if o.strip()]


# ---------------------------------------------------------------------------
# Estimated values: everything above marked GUESS, described for the "Estimated values" panel in the
# app. `affects` lists the measures (key prefixes) that depend on it, so the panel can say what each one changes.
# Remove an entry once the lab has confirmed the value.
ESTIMATES = [
    {"key": "contact_force", "label": "When a finger counts as touching", "value": f"above {CONTACT_FORCE} N",
     "basis": "Resting sensor noise reaches about 0.15 N, presses start above this.",
     "usedFor": "Contact time, presses, coverage, everything that needs 'touching'.",
     "affects": ["contact_time_s", "n_presses", "exam_time_s", "coverage_", "time_", "path_", "press_hop", "revisit"]},
    {"key": "pressure_bands", "label": "Light / medium / deep pressure",
     "value": f"light < {LIGHT_MAX_FORCE} N ≤ medium < {MEDIUM_MAX_FORCE} N ≤ deep",
     "basis": "Typical presses are 0.4-1.4 N and filtered peaks reach about 4 N; the lab has not given bands.",
     "usedFor": "Colours on the maps and plots, time at each pressure, two checklist points.",
     "affects": ["light_pct", "medium_pct", "deep_pct", "quadrant_depth_pct"]},
    {"key": "finger_radius", "label": "Area one fingertip examines", "value": f"{FINGER_RADIUS_MM:g} mm radius",
     "basis": "A typical index fingertip pad.",
     "usedFor": "Every coverage percentage and the coverage maps.",
     "affects": ["coverage_", "t50_s", "t90_s", "path_per_pct", "revisit"]},
    {"key": "breasts", "label": "Breast positions and size", "value": "two circles of 68 mm radius",
     "basis": "The middle and spread of where the 15 subjects pressed (no geometry.json yet).",
     "usedFor": "Breast outlines, which breast and quadrant a press is in, coverage per breast and quadrant.",
     "affects": ["coverage_", "time_", "side_", "quadrant_depth_pct"], "geometry": "breasts"},
    {"key": "lumps", "label": "Lump positions", "value": "none known",
     "basis": "The lump positions are not in the study data.",
     "usedFor": "'Show lumps', lump measures and lump feedback stay empty until they are added.",
     "affects": [], "geometry": "lumps"},
    {"key": "pad_layout", "label": "Pressure pad cell layout", "value": "44 × 52 cells, 10 mm apart",
     "basis": "Fitted from where the strongest pad cell lit up under firm presses; good to about 30 mm.",
     "usedFor": "Where the pressure-pad picture is drawn on the model.",
     "affects": [], "geometry": "pad"},
    {"key": "checklist", "label": "Checklist pass marks",
     "value": (f"each breast ≥ {CHECK_SIDE_PCT:g}% covered, every quadrant ≥ {TIP_QUADRANT_LOW_PCT:g}%, "
               f"deep pressure ≥ {TIP_DEEP_MIN_PCT:g}% of contact, firm press in ≥ {CHECK_QUADRANT_DEPTH_PCT:g}% "
               f"of quadrants, presses ≤ {CHECK_HOP_MM:g} mm apart, ≥ {TIP_SHORT_EXAM_S:g} s hands-on"),
     "basis": "Chosen to separate thorough and quick examinations in this study; not a clinical standard.",
     "usedFor": "The 6-point checklist and the feedback tips.", "affects": []},
    {"key": "technique", "label": "Technique measure settings",
     "value": f"going back over an area = after {REVISIT_AFTER_S:g} s; jumps over {MAX_STEP_MM:g} mm are tracker glitches",
     "basis": "Picked by looking at the recordings.",
     "usedFor": "Travel distance and time spent going back over areas.", "affects": ["path_", "revisit"]},
    {"key": "patterns", "label": "Search pattern labels",
     "value": (f"strip ≥ {PATTERN_MIN_SCORE['strip']:g}, circular ≥ {PATTERN_MIN_SCORE['circular']:g}, "
               f"radial ≥ {PATTERN_MIN_SCORE['radial']:g} (else mixed); centre region {PATTERN_CENTRE_MM:g} mm; "
               f"new episode after a {PATTERN_PAUSE_S:g} s lift"),
     "basis": "Carla's provisional thresholds, picked by looking at the recordings; not validated against expert labels.",
     "usedFor": "The strip / circular / radial label, the regions and the episodes in the Paths tab.", "affects": []},
    {"key": "under_breast", "label": "Examining under the breast",
     "value": (f"fingertip within {UNDER_FOOTPRINT_MM:g} mm of the mound, no higher than the chest wall + "
               f"{UNDER_RIM_MARGIN_MM:g} mm, ≥ {UNDER_INFERIOR_MM:g} mm towards the feet from its middle"),
     "basis": "The model does not bend, so a finger under the lifted breast sits inside the model; Carla's geometric test, not yet checked against the videos.",
     "usedFor": "Time under each breast, the 'under' area in the Paths tab and its dots in the 3D view.", "affects": ["under_"]},
    {"key": "search_path", "label": "Ideal route",
     "value": f"vertical strips {LANE_MM:g} mm apart",
     "basis": "Vertical strips are the taught pattern; the spacing comes from the fingertip size.",
     "usedFor": "The ideal path, path efficiency, lane order, Fréchet/DTW distance and the up-and-down / to-the-nipple shares.",
     "affects": ["path_efficiency", "strip_order", "frechet", "dtw", "vertical_share", "radial_share"]},
    {"key": "video_sync", "label": "Video timing", "value": "per video, in data/videos.csv",
     "basis": "Estimated by the lab by matching hand movement in the video with the sensor data (about ±1 s).",
     "usedFor": "Lining the video up with playback.", "affects": []},
]
