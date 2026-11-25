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
MESH_FILE = "breast_mesh.json"
USERS_FILE = DATA_DIR / "users.json"    # login accounts, see scripts/add_user.py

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
APP_NAME = "Palpation Review"


# server
def users_json() -> Path:
    return USERS_FILE


def cors_origins() -> list[str]:
    """Origins allowed to call the API; the Next.js dev server by default (it proxies /api/py, so rarely needed)."""
    raw = os.environ.get("PALPATION_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
    return [o.strip() for o in raw.split(",") if o.strip()]
