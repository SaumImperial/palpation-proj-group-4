# Module B: signal processing (`backend/app/processing`)

**Inputs:** one `Session` from module A (via its getters only:
`readings`, `timestamps`, `finger_positions`, `finger_forces`, `layout`).

**Outputs:**
- strokes: list of `(start_frame, end_frame)` segments of continuous contact,
  attached with `Session.set_strokes()`
- contact mask: `[n_frames, n_sensors]` bool, True where a sensor is pressed
- surface pressure map: `[n_sensors]` mean and peak pressure per sensor

**Forward-only rule:** never reads files or metadata, never imports `data.io`,
`analysis` or `api`. Takes a `Session`, returns arrays.

## Status

`baseline.py` holds a deliberately simple provisional implementation
(glitch-clipped finger force, pad total, mean/peak pressure map, contact mask
and coverage as a rise above each sensor's resting median) so the API can show real sessions. The
owner of `feature/processing` is expected to replace it; keep the function
names or update `app/api/routes.py` with them.
