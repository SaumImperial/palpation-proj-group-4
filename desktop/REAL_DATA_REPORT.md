# Real study data: what is actually in the files

Stage 1 only. Nothing in the app was changed. Subject IDs only; no names or personal details appear here.

- **Source:** `~/Downloads/General/Project Documents/Data/Sensors/Backup` (untouched).
- **Local copy:** `data/real/Backup/` (2.4 GB), listed in `.gitignore`. Videos were not opened or copied.
- **How to re-run the checks:** the four scripts in `data/real/_checks/` only read files. Run them from this folder, for example `.venv/bin/python data/real/_checks/inspect_real.py`.

## The short version

1. **The files have no header row.** Columns are known by position only: time, then 8 for the left finger, then 8 for the right.
2. **The pressure pad is inside the same CSV**, as 2,288 extra columns per row (44 x 52 sensors). It is not in separate files.
3. **There is one file per subject**, not two. Nothing in the files says patient mode or teaching mode, or who is experienced.
4. **Force is in newtons and much larger than our settings assume.** A typical press is 0.4 to 1.4 N and the hardest kept presses reach about 4 N. Our "deep" threshold is 0.65.
5. **Raw force is not ready to use.** Each raw file has its own resting offset (from -3.4 N to +0.1 N) and about 5% of rows hold spikes of 100 N or more.
6. **The three versions are not equally good.** For subjects ID002 to ID011 the "high force filtered" files were saved with only 3 significant figures, which wrecks the time column. The "Moving average filter" files are full precision and are the only place those subjects' pad data exists.
7. **Recordings are 1.5 to 5.2 minutes long** at about 12 rows per second, not 10.

## 1. Folder tree of Sensors/

```
Sensors/                                   2.4 GB
├── Backup/                                2.4 GB
│   ├── readme.txt                         0.6 KB
│   ├── Coordinate.PNG                     402 KB
│   ├── Magnetic position sensor spec.png  191 KB
│   ├── raw data/                          381 MB   14 CSV files
│   ├── high force filtered/               658 MB   15 CSV files + test10.csv + filename.txt
│   └── Moving average filter/             1.3 GB   14 CSV files + Read me.txt
├── FingerTPS/                             1.8 MB   2 PDFs (finger force sensor guide and spec sheet)
├── PressurePad/                           2.7 MB   2 PNGs, IniRes.pptx, a quotation PDF
└── trakSTAR/                              0.9 MB   1 PDF (position tracker user guide)
```

Only `Backup/` was copied. The other three folders hold manuals, not measurements.

## 2. readme.txt and Coordinate.PNG

`readme.txt` in full:

```
The data format is csv and the data is composed of like this
time[0], left index pos(3)[1~3], left index ori(4)[4~7], left index force[8],
right index pos(3)[9-11], right index ori(4)[12-15], right index force[16]

The coordinate is shown in the attached figure, the up direction is y-direction
and the navel position in this coordinate is (174.5, 56.4, -16.4) mm

The unit of each data are as follows:
time: second
pos: mm
ori: quaternion
force: N

the raw folder contains raw data
and the high force filtered folder contains filtered data which removed impulsive force responses (5N>)
```

`Moving average filter/Read me.txt` in full: `the size of window for moving average filter is 3`

`Coordinate.PNG` shows the model from above with the head at the top. X points down the body (towards the feet), Z points to the right of the picture, and Y is up. Because the picture looks at the front of the torso, the right of the picture is the model's own left side. So **positive Z is the model's left breast**. The navel is marked at (174.5, 56.4, -16.4).

`Magnetic position sensor spec.png` says the tracker is accurate to 1.4 mm and tracks out to 660 mm at most.

Neither readme mentions the pressure pad, the extra columns, the header, or the sample rate.

## 3. Every CSV, checked

All 44 CSV files share these properties:

- **No header row.** The first line is data.
- **Comma separated**, Windows line endings.
- **No non-numeric values and no empty cells** in the first 17 columns of any file.
- **No timestamps that go backwards** in any file.
- Orientation columns are unit quaternions (length 1.000) in every file.

Summary table, one row per file. "Fields" is the number of comma-separated fields per row. "Pad" says whether the 2,288 extra columns hold numbers. "Step" is the median time between rows and its spread. "Far rows" have a position beyond 300 mm. "Spike rows" have a force above 5 N.

| Version | Subject | Rows | Fields | Pad | Starts (s) | Duration (s) | Step (s), median ± spread | Longest gap (s) | Duplicate times | Far rows | Spike rows | Left force min / max (N) | Right force min / max (N) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| raw | ID002 | 2,463 | 2,305 | blank | 0.0 | 208 | 0.084 ± 0.002 | 0.11 | 0 | 17 | 110 L, 69 R | -0.79 / 116.21 | -0.51 / 151.96 |
| raw | ID003 | 1,730 | 17 | none | 0.0 | 147 | 0.084 ± 0.002 | 0.10 | 0 | 38 | 0 L, 8 R | -1.42 / 3.36 | -2.92 / 139.47 |
| raw | ID005 | 3,689 | 2,305 | blank | 0.0 | 313 | 0.084 ± 0.002 | 0.10 | 0 | 67 | 4 L, 113 R | -1.51 / 110.69 | -0.78 / 151.62 |
| raw | ID006 | 1,961 | 2,305 | blank | 0.0 | 167 | 0.084 ± 0.002 | 0.12 | 0 | 0 | 19 L, 167 R | -0.47 / 114.56 | -0.34 / 151.89 |
| raw | ID007 | 1,225 | 2,305 | blank | 0.0 | 104 | 0.084 ± 0.002 | 0.12 | 0 | 100 | 96 L, 129 R | -0.31 / 116.63 | -0.17 / 152.39 |
| raw | ID008 | 3,167 | 2,305 | blank | 0.0 | 269 | 0.084 ± 0.004 | 0.30 | 0 | 100 | 21 L, 135 R | -0.56 / 116.36 | -4.37 / 148.02 |
| raw | ID009 | 2,373 | 2,305 | blank | 0.0 | 201 | 0.084 ± 0.002 | 0.11 | 0 | 25 | 15 L, 24 R | -1.04 / 115.89 | -1.04 / 150.48 |
| raw | ID010 | 1,699 | 2,305 | blank | 0.0 | 144 | 0.084 ± 0.002 | 0.10 | 0 | 35 | 18 L, 33 R | -1.11 / 115.87 | -0.59 / 151.56 |
| raw | ID011 | 1,068 | 2,305 | blank | 0.0 | 90 | 0.084 ± 0.002 | 0.09 | 0 | 515 | 0 L, 15 R | -0.07 / 0.01 | -0.21 / 151.26 |
| raw | ID014 | 3,458 | 2,306 | numbers | 0.0 | 291 | 0.084 ± 0.002 | 0.14 | 0 | 0 | 253 L, 76 R | -0.18 / 157.90 | -0.17 / 133.93 |
| raw | ID015 | 2,987 | 2,306 | numbers | 0.0 | 253 | 0.084 ± 0.003 | 0.16 | 0 | 301 | 4 L, 46 R | -0.19 / 147.57 | -0.14 / 135.16 |
| raw | ID016 | 1,538 | 2,306 | numbers | 0.0 | 130 | 0.084 ± 0.002 | 0.10 | 0 | 6 | 65 L, 31 R | -0.01 / 9978.99 | -0.00 / 292.28 |
| raw | ID018 | 3,455 | 2,306 | numbers | 0.0 | 290 | 0.083 ± 0.002 | 0.13 | 0 | 3 | 115 L, 39 R | -0.23 / 107.90 | -0.24 / 103.91 |
| raw | ID019 | 1,305 | 2,306 | numbers | 0.0 | 111 | 0.084 ± 0.003 | 0.12 | 0 | 10 | 2 L, 0 R | -0.43 / 46.40 | -0.25 / 0.80 |
| high force filtered | ID002 | 2,121 | 2,305 | blank | 10.2 | 195 | 0.000 ± 0.215 | 1.10 | 1,138 | 4 | 0 L, 0 R | -0.27 / 2.14 | -0.20 / 2.18 |
| high force filtered | ID003 | 1,408 | 2,305 | blank | 10.3 | 133 | 0.100 ± 0.173 | 1.00 | 544 | 0 | 0 L, 0 R | -0.10 / 3.68 | -0.29 / 3.99 |
| high force filtered | ID005 | 3,403 | 17 | none | 10.2 | 300 | 0.000 ± 0.238 | 1.00 | 2,299 | 42 | 0 L, 0 R | -0.31 / 3.36 | -0.28 / 3.78 |
| high force filtered | ID006 | 1,406 | 2,305 | blank | 27.2 | 136 | 0.000 ± 0.210 | 1.00 | 716 | 0 | 0 L, 0 R | -0.23 / 3.74 | -0.23 / 3.60 |
| high force filtered | ID007 | 744 | 2,305 | blank | 18.6 | 81 | 0.100 ± 0.102 | 0.90 | 107 | 1 | 0 L, 0 R | -0.31 / 3.69 | -0.15 / 2.89 |
| high force filtered | ID008 | 2,111 | 2,305 | blank | 35.7 | 229 | 0.000 ± 0.270 | 1.70 | 1,438 | 57 | 0 L, 0 R | -0.36 / 3.07 | -0.47 / 3.99 |
| high force filtered | ID009 | 2,072 | 2,305 | blank | 18.7 | 178 | 0.000 ± 0.210 | 1.00 | 1,182 | 7 | 0 L, 0 R | -0.37 / 3.09 | -0.17 / 3.06 |
| high force filtered | ID010 | 1,385 | 2,305 | blank | 18.6 | 121 | 0.100 ± 0.167 | 1.00 | 561 | 19 | 0 L, 0 R | -0.40 / 1.37 | -0.11 / 3.65 |
| high force filtered | ID011 | 673 | 2,305 | blank | 18.6 | 68 | 0.100 ± 0.149 | 2.20 | 104 | 279 | 0 L, 0 R | -0.05 / 0.03 | -0.20 / 4.00 |
| high force filtered | ID013 | 1,785 | 2,305 | numbers | 52.6 | 169 | 0.084 ± 0.092 | 2.12 | 0 | 25 | 0 L, 0 R | -0.22 / 3.17 | -0.45 / 3.72 |
| high force filtered | ID014 | 2,947 | 2,305 | numbers | 10.1 | 278 | 0.084 ± 0.091 | 3.73 | 0 | 0 | 0 L, 0 R | -0.19 / 2.97 | -0.15 / 3.80 |
| high force filtered | ID015 | 2,767 | 2,305 | numbers | 10.2 | 240 | 0.084 ± 0.034 | 1.70 | 0 | 188 | 0 L, 0 R | -0.18 / 3.20 | -0.14 / 3.21 |
| high force filtered | ID016 | 1,280 | 2,305 | numbers | 10.2 | 116 | 0.084 ± 0.048 | 1.02 | 0 | 6 | 0 L, 0 R | -0.01 / 0.62 | -0.01 / 0.37 |
| high force filtered | ID018 | 1,727 | 2,305 | numbers | 27.1 | 160 | 0.084 ± 0.059 | 1.26 | 0 | 0 | 0 L, 0 R | -0.42 / 3.73 | -0.25 / 3.51 |
| high force filtered | ID019 | 942 | 2,305 | numbers | 18.7 | 80 | 0.084 ± 0.006 | 0.25 | 0 | 10 | 0 L, 0 R | -0.17 / 1.13 | -0.08 / 0.96 |
| high force filtered | test10 | 10 | 17 | none | 10.2 | 1 | 0.100 ± 0.042 | 0.10 | 2 | 0 | 0 L, 0 R | -0.02 / -0.02 | -0.00 / -0.00 |
| moving average | ID002 | 2,120 | 2,305 | numbers | 10.3 | 194 | 0.084 ± 0.066 | 1.52 | 0 | 4 | 0 L, 0 R | -0.27 / 2.03 | -0.20 / 1.60 |
| moving average | ID003 | 1,407 | 2,305 | numbers | 10.4 | 133 | 0.085 ± 0.047 | 0.60 | 0 | 0 | 0 L, 0 R | -0.10 / 3.62 | -0.29 / 3.90 |
| moving average | ID005 | 3,402 | 2,305 | numbers | 10.3 | 299 | 0.084 ± 0.028 | 0.76 | 0 | 42 | 0 L, 0 R | -0.31 / 3.28 | -0.23 / 2.87 |
| moving average | ID006 | 1,405 | 2,305 | numbers | 27.3 | 136 | 0.085 ± 0.062 | 0.93 | 0 | 0 | 0 L, 0 R | -0.19 / 3.24 | -0.22 / 2.52 |
| moving average | ID007 | 743 | 2,305 | numbers | 18.7 | 82 | 0.084 ± 0.095 | 0.84 | 0 | 0 | 0 L, 0 R | -0.31 / 2.76 | -0.13 / 1.65 |
| moving average | ID008 | 2,110 | 2,305 | numbers | 35.8 | 230 | 0.085 ± 0.092 | 1.61 | 0 | 55 | 0 L, 0 R | -0.36 / 2.57 | -0.44 / 3.88 |
| moving average | ID009 | 2,071 | 2,305 | numbers | 18.8 | 178 | 0.084 ± 0.029 | 0.93 | 0 | 7 | 0 L, 0 R | -0.31 / 2.59 | -0.16 / 2.68 |
| moving average | ID010 | 1,384 | 2,305 | numbers | 18.7 | 122 | 0.084 ± 0.032 | 0.76 | 0 | 18 | 0 L, 0 R | -0.40 / 1.25 | -0.11 / 3.00 |
| moving average | ID011 | 672 | 2,305 | numbers | 18.7 | 68 | 0.084 ± 0.143 | 2.21 | 0 | 284 | 0 L, 0 R | -0.05 / 0.02 | -0.19 / 3.99 |
| moving average | ID014 | 2,946 | 2,305 | numbers | 10.2 | 278 | 0.084 ± 0.091 | 3.73 | 0 | 0 | 0 L, 0 R | -0.19 / 2.54 | -0.13 / 3.60 |
| moving average | ID015 | 2,766 | 2,305 | numbers | 10.3 | 239 | 0.084 ± 0.034 | 1.70 | 0 | 185 | 0 L, 0 R | -0.17 / 2.47 | -0.14 / 2.06 |
| moving average | ID016 | 1,279 | 2,305 | numbers | 10.3 | 116 | 0.084 ± 0.048 | 1.02 | 0 | 6 | 0 L, 0 R | -0.01 / 0.51 | -0.00 / 0.15 |
| moving average | ID018 | 1,726 | 2,305 | numbers | 27.2 | 160 | 0.084 ± 0.059 | 1.26 | 0 | 0 | 0 L, 0 R | -0.40 / 3.63 | -0.25 / 2.79 |
| moving average | ID019 | 941 | 2,305 | numbers | 18.8 | 80 | 0.084 ± 0.006 | 0.25 | 0 | 8 | 0 L, 0 R | -0.17 / 1.13 | -0.06 / 0.90 |

The minimum, maximum and mean of all 17 columns for every file are in `data/real/_checks/summary.json` (too wide to print here). Across the raw files, positions range from -527 to 476 mm in X, -748 to 789 mm in Y and -668 to 268 mm in Z; the extremes come from ID008 and ID011.

Things the table shows:

- **Sample rate.** Raw files step 0.084 s on average (11.9 rows per second) with a spread of about 0.002 s. Steps range from 0.081 to about 0.12 s, so timing is slightly uneven but has no real gaps. One raw file (ID008) has a single 0.30 s gap.
- **Filtered files have gaps** of up to 3.7 s wherever spike rows were removed.
- **Duplicate times** appear only in the high-force-filtered files of ID002 to ID011. See section 4.6.

## 4. What I worked out

### 4.1 Column order, and which block is the left hand

| Column (0-based) | Meaning |
|---|---|
| 0 | time, seconds |
| 1, 2, 3 | left index finger X, Y, Z, mm |
| 4, 5, 6, 7 | left index finger orientation, quaternion |
| 8 | left index finger force, N |
| 9, 10, 11 | right index finger X, Y, Z, mm |
| 12, 13, 14, 15 | right index finger orientation, quaternion |
| 16 | right index finger force, N |
| 17 to 2304 | pressure pad, 2,288 values, when present |

- **How I know the block boundaries:** columns 4 to 7 and 12 to 15 have length exactly 1 in every row, which only quaternions do. That fixes positions at 1 to 3 and 9 to 11, and force at 8 and 16.
- **How I know which block is the left hand:** only from `readme.txt`. The data cannot confirm it. I checked whether one block stays on one side of the body, and it does not: across subjects the "left" block's median touching position is at Z = +43 mm and the "right" block's at +70 mm, and each subject uses either hand on either breast. The quaternion order (w first or last) is also not stated and cannot be told from the data.

### 4.2 One file per subject

There is **one file per subject** in each version. No file name carries `_1` or `_2`, and nothing marks patient mode, teaching mode, role or experience. Some raw file names carry a recording date and time (8 and 9 September 2021).

### 4.3 Subject IDs

| Version | Subjects present | Count |
|---|---|---|
| raw data | 002, 003, 005, 006, 007, 008, 009, 010, 011, 014, 015, 016, 018, 019 | 14 |
| high force filtered | the same 14 plus **013** | 15 |
| Moving average filter | the same 14 as raw | 14 |

- **Missing everywhere in the range 002 to 019:** 004, 012, 017.
- **ID013 exists only as a high-force-filtered file.** It has no raw file and no moving-average file.

### 4.4 Force

Measured on the filtered files, where the resting level has already been set to zero:

| | Value |
|---|---|
| Resting level | about 0 N. Per file it sits between -0.26 and +0.06 N |
| Resting noise | 0.02 to 0.15 N (standard deviation) |
| Typical press (median while above 0.3 N) | 0.4 to 1.4 N depending on subject; most are 0.6 to 1.0 N |
| Firm press (90th percentile while above 0.3 N) | 0.6 to 2.7 N |
| Hardest value kept in any filtered file | 4.00 N |

In the **raw** files:

- **Resting offset.** The force does not rest at zero. The offset differs per file and per finger, from about -3.4 N (ID008 right) to +0.13 N. ID003 rests at -1.2 N (left) and -2.6 N (right).
- **Spikes above 5 N.** 1,580 of 32,118 raw rows (4.9%) have a force above 5 N on at least one finger. They are not hard presses: half of them are above 106 N, and they cluster near 115 N and 150 N, which looks like the sensor's maximum output. One file (ID016) contains a value of 9,979 N. Per file the count runs from 2 rows (ID019) to 327 rows (ID014).

### 4.5 Where the hands are

Positions while a finger's force is above 0.3 N, all 15 subjects pooled (24,843 samples):

| Axis | 5th percentile | Median | 95th percentile |
|---|---|---|---|
| X (down the body) | -64 | 31 | 80 |
| Y (height) | 45 | 95 | 128 |
| Z (across) | -163 | 55 | 145 |

Touching falls into two clear groups either side of the midline, with almost nothing between Z = -40 and Z = +20:

| Side | Samples | X (5% / median / 95%) | Z (5% / median / 95%) | Y (5% / median / 95%) |
|---|---|---|---|---|
| Negative Z (model's right breast) | 10,905 | -51 / 29 / 84 | -173 / -114 / -51 | 43 / 100 / 129 |
| Positive Z (model's left breast) | 13,938 | -73 / 33 / 78 | 38 / 112 / 151 | 46 / 91 / 127 |

Relative to the navel at (174.5, 56.4, -16.4):

- **Both breasts are about 145 mm above the navel** along the body (X about 30 against 174.5).
- **Their centres of touching sit about 100 mm (right) and 130 mm (left) either side of the navel** in Z. The navel is not on the centre line of the touching: it is 16 mm towards the negative side.
- **The highest touches**, which should be near the nipples, are at about (18, -93) and (13, 60) at a height of about 128 mm, which is 72 mm above the navel.

These numbers describe where people pressed, not the edge of the breast. The 3D model file was not part of this stage.

Positions beyond 300 mm are **not** mostly isolated glitches. They come in runs of up to 166 rows and mostly sit at the very start and end of a recording, when the hands are away from the model. ID011 has 515 such rows because its left finger sensor stays far off to one side for the whole recording. Only ID008 and ID011 have values beyond the tracker's stated 660 mm range.

### 4.6 What differs between the three versions

Compared row by row for ID014, where all three files have full precision:

**Raw to high force filtered**

- **The start is cut.** Rows before about 10.1 s are removed (121 rows). In other subjects the cut is at about 18.6, 27.1, 35.7 or 52.6 s.
- **The end is cut.** The last 41 rows are removed.
- **Force is shifted by a constant** so it rests at zero. For ID014 the shift is -0.0093 N (left) and +0.0265 N (right), which equals minus the average force during the cut start.
- **Spike rows are deleted, not replaced.** All 327 rows with raw force above 5 N are gone, plus 22 neighbouring rows where the corrected force was between about 0.3 and 4.7 N. No value above 4.00 N survives in any filtered file, so the real cut-off looks closer to 4 N than the 5 N the readme states.
- **Positions, orientation and pad values are identical** to raw in the rows that are kept.
- **Time is not renumbered**, so the filtered file has gaps where rows were deleted.

**High force filtered to moving average**

- **Position and force are both averaged** over the current row and the two before it. The file name says "pos3", but force is averaged too.
- **Time, orientation and pad values are not averaged.** They are copied from the current row.
- **The first row is dropped**, so the file is one row shorter.
- **The average runs straight across the gaps** left by deleted spike rows, so it can blend positions that are seconds apart.

**The older subjects are different (ID002 to ID011)**

- Their high-force-filtered files were saved with **3 significant figures** (for example `1.02E+01`). Position is then only good to 1 mm above 100 mm, and time only to 0.1 s, or to a whole second after 100 s. ID002 has 983 distinct times in 2,121 rows.
- Their raw and high-force-filtered files have **the pad columns present but blank** (or missing altogether for raw ID003 and filtered ID005).
- Their moving-average files are **full precision and contain pad numbers**. I checked ID002, ID009 and ID011: the pad's pressure centre follows the finger's Z position (correlation 0.87 to 0.93), so the pad data is genuine and lined up in time.

### 4.7 Pressure-pad data

Yes. It is in the same CSV files, as columns 17 to 2304.

- **Size:** 2,288 values per row, which is 44 x 52.
- **Layout:** reshaping to 44 rows by 52 columns, filled row by row, gives a smooth picture with two breast shapes (see the pad plot below). Rows follow X and columns follow Z: for ID014 the pad's pressure centre column tracks finger Z with a correlation of 0.99.
- **Values:** small decimals from 0 to about 0.0069, not bytes. The unit is not stated anywhere. Resting values are around 0.001; a press raises the strongest cell by about 0.002 to 0.005; resting noise is about 0.00004.
- **Cell size and position:** fitting pad position against finger position for ID014 gives about 11 mm per cell, with column 0 near Z = -278 mm and row 0 near X = -219 mm. Treat this as rough: the same fit on other subjects gives 12 to 26 mm per cell, and the X direction fits poorly.
- **Where it exists:**

| Subjects | raw | high force filtered | moving average |
|---|---|---|---|
| ID002 to ID011 (9 subjects) | blank | blank | **numbers** |
| ID013 | no file | **numbers** | no file |
| ID014 to ID019 (5 subjects) | **numbers** | **numbers** | **numbers** |

So every subject has pad data in at least one version, but only 5 have it in the raw files.

### 4.8 Anything odd

- **`test10.csv`** in the high-force-filtered folder is not a subject. It is the first 10 rows of ID002's filtered file.
- **`filename.txt`** in the same folder holds ten three-digit numbers (111, 111, 112, 123 ...). I could not tell what they mean.
- **ID011:** the left finger's force never moves (maximum 0.03 N) and its position stays far to one side. Only the right hand has usable data.
- **ID016:** both finger force sensors read almost nothing (maximum 0.6 N), but the pad shows clear pressing. The finger force sensors probably failed for this subject.
- **ID010:** the left finger force stays negative and almost never registers a press.
- **ID019:** forces are low throughout (maximum about 1.1 N).
- **ID018:** the filtered files contain touching on the positive-Z breast only, and half of the raw rows were removed.
- **ID008:** some positions go beyond the tracker's 660 mm range (up to 789 mm).
- **Raw ID014 to ID019** have a trailing comma on every line, giving 2,306 fields with the last one empty.
- **Raw ID003** has only 17 fields per row; **filtered ID005** also has only 17.
- **Length.** Raw recordings run 90 to 313 seconds. You mentioned examinations of 2 to 14 minutes; none of the sensor files is longer than 5.2 minutes, so that range may describe the videos.

## 5. Plots

Three raw recordings: X, Y, Z against time for each finger, force against time (resting offset removed, clipped at 5 N), and a top-down view of where the left finger was while pressing.

- Short (104 s): [ID007_short.png](data/real/_checks/ID007_short.png)
- Typical (201 s): [ID009_typical.png](data/real/_checks/ID009_typical.png)
- Long (313 s): [ID005_long.png](data/real/_checks/ID005_long.png)
- Pad columns reshaped to 44 x 52: [ID014_pad_columns.png](data/real/_checks/ID014_pad_columns.png)

## 6. Differences from the synthetic data

### Loader (`palpation/io.py`)

| What we assumed | What is true |
|---|---|
| A header row with names `Time, X1, Y1, Z1, Ori11.., Force1, X2, ...` | No header. The loader would treat the first data row as names and report missing columns |
| Columns found by name | Columns must be found by position |
| Block 1 is the left hand, block 2 the right | Correct, according to the readme |
| File names like `SYN03_2.csv`, split into participant and exam number | Names like `ID002.csv`, `ID003_ 08-09-2021 13-55.csv`, `ID002_filtered.csv`, `ID002_filtered_MAF_pos3.csv`. The current name rule would not find the subject ID |
| Two examinations per participant: 1 = patient mode, 2 = teaching mode | One file per subject, mode unknown |
| `participants.csv` gives experience level | No such file. Every subject would load as "unknown", so the senior average and group comparisons have nothing to work with |
| `exams.csv`, `geometry.json` and `surface_heightmap.npz` sit in the data folder | None of them exist in the real data |
| Recordings in one `recordings/` subfolder | Three version folders, two with spaces in the name |
| Pad frames in separate `pressure_pad/<name>_pad.npz` files | Pad values are columns 17 to 2304 of the same CSV, and blank in some files |
| Pad values are whole numbers 0 to 255 | Decimals from 0 to about 0.007 |
| Rows with the same time are duplicates and can be dropped | In the older filtered files, hundreds of genuine rows share a rounded time and would be thrown away |
| Every CSV in the folder is a recording | `test10.csv` is not |

### Settings (`palpation/config.py`)

| Setting | Our value | What the data says |
|---|---|---|
| `SAMPLE_RATE_HZ` | 10 | about 11.9 |
| `FORCE_UNIT` | "sensor units" | newtons |
| `CONTACT_FORCE` | 0.08 | too low: resting noise alone reaches 0.02 to 0.15 N. Something near 0.2 to 0.3 N separates touching from noise |
| `LIGHT_MAX_FORCE` / `MEDIUM_MAX_FORCE` | 0.30 / 0.65 | typical presses are 0.4 to 1.4 N and firm ones 1 to 2.7 N, so nearly everything would be called "deep" |
| `FORCE_AXIS_MAX` | 1.2 | filtered force reaches 4 N |
| `POSITION_LIMIT_MM` | 300, treated as glitches | hands legitimately rest beyond 300 mm at the start and end, in long runs. The tracker's own limit is 660 mm |
| Breast centres | (10.5, -89.5) and (28.5, 80.5), radius 68 | touching is centred near (29, -114) and (33, 112) and spreads about 60 mm either side in Z |
| `BREAST_LABELS` | positive Z = left breast | correct, from `Coordinate.PNG` |
| Lump positions | three lumps in the positive-Z breast | nothing in these files says where the lumps are |
| Pad layout | 44 x 52, 10 mm cells, row 0 at X = -215, column 0 at Z = -276 | 44 x 52 is right, and the position is close: about 11 mm cells, row 0 near -219, column 0 near -278 |
| `PAD_NOISE_FLOOR`, `PAD_CONTACT_PEAK`, `PAD_DISPLAY_MAX` | 3, 10, 120 | wrong scale by a factor of about 30,000. Real rises are around 0.002 to 0.005 |
| `PAD_BASELINE_S` | first 5 s are untouched | true for raw files (first touch is at 11 s or later). Filtered files have had their quiet start cut, so less of it is left |
| `MODE_BY_EXAM_NUMBER` | 1 = patient, 2 = teaching | does not apply |

Not a setting, but assumed by the processing: **force rests at zero and has no spikes.** Neither is true for raw files.

### Synthetic generator (`synthetic-cbe-data/generate_synthetic_cbe.py`)

| What it produces | What is true |
|---|---|
| Exactly 10 rows per second | about 11.9, slightly uneven |
| Force resting at 0.02, peaks to about 1 | newtons; presses to 4 N; raw files carry offsets and 100 N spikes |
| Isolated single-row position glitches | mostly long runs while the hands are away from the model |
| Two recordings per participant, 14 participants | one per subject; 14 subjects raw, 15 including ID013 |
| Pad as separate byte files | pad inside the CSV as small decimals |
| A 10 to 25 s quiet start | first real touch is 11 to 48 s in |
| Recordings 79 to 289 s | 90 to 313 s, so this was close |
| Seniors systematic and juniors patchy | cannot be checked: no experience labels |
| One finger does most of the pressing | both hands press, often one hand per breast |
| Breasts at Z of about -90 and +80 | touching centred near -114 and +112 |

## 7. Open questions for the customer

1. Which subjects are experienced and which are not? Nothing in `Sensors/` says.
2. Where are the lumps, in this coordinate system?
3. What unit are the pad values in, and what are the pad's cell size and position?
4. Is the quaternion written w, x, y, z or x, y, z, w?
5. Why does ID013 have no raw file, and are ID004, ID012 and ID017 missing on purpose?
6. Was there one examination per subject, or were patient and teaching mode recorded in one file?
