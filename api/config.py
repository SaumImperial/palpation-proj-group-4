"""Backend settings. Thresholds, units and file names are set here and nowhere else."""

from pathlib import Path

SAMPLE_RATE_HZ = 10.0        # rows per second
POSITION_LIMIT_MM = 300.0    # positions beyond this are tracker glitches
MIN_ROWS = 5                 # shorter recordings are rejected

# Force thresholds are guesses until we see the real study files.
FORCE_UNIT = "sensor units"
CONTACT_FORCE = 0.08         # above this the finger is pressing
LIGHT_MAX_FORCE = 0.30       # contact below this is light
MEDIUM_MAX_FORCE = 0.65      # below this is medium, above is deep
LEVELS = ("light", "medium", "deep")

TRIM_MARGIN_S = 1.0          # time kept before the first and after the last contact
PRESS_MIN_S = 0.15           # shorter contact is treated as noise
PHASE_MIN_S = 3.0            # shorter visits to a breast are ignored
BREAST_MARGIN = 1.15         # contact within radius * this counts as on the breast

# Used when a data folder has no geometry.json. Values come from the synthetic data.
DEFAULT_GEOMETRY = {
    "breasts": {
        "negZ": {"centre_x": 10.5, "centre_z": -89.5, "radius": 68.0},
        "posZ": {"centre_x": 28.5, "centre_z": 80.5, "radius": 68.0},
    },
    "lumps": [
        {"lump_id": 1, "breast": "posZ", "x": 46.5, "z": 118.5, "diameter_mm": 20, "depth_mm": 25},
        {"lump_id": 2, "breast": "posZ", "x": 68.5, "z": 88.5, "diameter_mm": 15, "depth_mm": 18},
        {"lump_id": 3, "breast": "posZ", "x": 20.5, "z": 135.5, "diameter_mm": 10, "depth_mm": 12},
    ],
}

# Guess: we have not confirmed which side +Z points to.
BREAST_LABELS = {"negZ": "Right breast", "posZ": "Left breast"}
QUADRANTS = ("upper_outer", "upper_inner", "lower_outer", "lower_inner")

# Where the backend looks for data, and the expected layout of that folder.
DATA_DIR = Path(__file__).parent / "data"
RECORDINGS_DIR = "recordings"
EXAMS_FILE = "exams.csv"
PARTICIPANTS_FILE = "participants.csv"
GEOMETRY_FILE = "geometry.json"
SURFACE_FILE = "surface_heightmap.npz"
MODE_BY_EXAM_NUMBER = {1: "patient", 2: "teaching"}   # used if exams.csv is missing
