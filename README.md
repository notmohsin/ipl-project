# IPL Project

A data-driven narrative of the Indian Premier League, built from ball-by-ball records of every match played to date. Analysis is done in Python; the key findings are rendered as animated scenes in Manim and delivered as a presentation.

> **Course:** BUAN 301, Statistical Data Analysis and Visualizations
> **Author:** Sheikh Mohsin
> **Status:** In progress (see [Progress](#progress))

---

## Thesis

> *One sentence, filled in at the end of Phase 3 (story selection).*

The full chain of claims, each with its evidence, visual, and caveat, lives in [`docs/claims.md`](docs/claims.md).

---

## Approach

The project follows seven gated phases. No phase begins until the previous gate is met.

| Phase | Name | Gate |
|---|---|---|
| 0 | Constraints and setup | Instructor sign-off; test Manim scene renders |
| 1 | Data foundation | Clean parquet tables pass all validation checks |
| 2 | Exploration | Shortlist of 8 to 10 candidate findings |
| 3 | Story selection | Thesis and claim list written |
| 4 | Analytical hardening | Every claim has n, baseline, uncertainty, caveat |
| 5 | Production | All scenes and static figures final |
| 6 | Assembly and rehearsal | Full dry run within time, on the real machine |

Manim is reserved for roughly three hero visuals where change over time or sequence is the story. Everything else is a static chart in the same palette.

---

## Data

**Source:** [Cricsheet](https://cricsheet.org/downloads/) IPL ball-by-ball JSON, one file per match. Cricsheet data is released under the Open Data Commons Attribution License; credit Cricsheet when presenting results.

```bash
cd data/raw
curl -LO https://cricsheet.org/downloads/ipl_json.zip
unzip ipl_json.zip && rm ipl_json.zip
cd ../..
```

Raw files are never modified and are excluded from version control.

### Processed tables

| Table | Grain | Purpose |
|---|---|---|
| `matches.parquet` | One row per match | Toss, result, venue, season, exclusion flags |
| `balls.parquet` | One row per delivery | Runs, wickets, phase, cumulative state, legality |
| `teams_map` | One row per raw team name | Canonical franchise identity |

### Data decisions

Every normalization and exclusion rule is logged, one line each, in [`docs/decisions.md`](docs/decisions.md). Headline conventions:

- **Over numbers are zero-indexed** in Cricsheet. Powerplay is overs 0 to 5, middle 6 to 14, death 15 to 19.
- **Run rate uses legal balls only** (wides and no-balls excluded from the ball count).
- **Franchise renames are merged** (Delhi, Punjab, Bengaluru); genuinely distinct franchises (Deccan Chargers, Sunrisers Hyderabad, Rising Pune Supergiant) are kept separate.
- **Excluded from relevant analyses:** super overs, no-results, DLS-affected and reduced-overs matches.

---

## Setup

Developed on Omarchy (Arch Linux).

```bash
# System libraries for Manim
sudo pacman -S --needed cairo pango ffmpeg

# Optional: LaTeX rendering inside scenes
sudo pacman -S --needed texlive-basic texlive-latexextra texlive-fontsextra

# Python environment
uv venv && source .venv/bin/activate
uv pip install pandas pyarrow numpy scipy statsmodels plotly matplotlib jupyterlab manim pytest
```

The shared typeface is EB Garamond. Confirm it is installed:

```bash
fc-list | grep -i garamond
```

---

## Usage

```bash
make data           # JSON -> parquet tables
make test           # validation assertions on the processed data
make figures        # static charts into figures/
make scenes-draft   # fast, low-quality Manim renders for iteration
make scenes-final   # 1080p Manim renders (run once, at the end)
make all            # the full pipeline
```

Draft a single scene by hand:

```bash
manim -pql scenes/scene_chase.py ChaseWorm
```

Rendered video lands in `media/`.

---

## Repository layout

```
ipl-project/
├── data/
│   ├── raw/            # Cricsheet JSON, untouched
│   └── processed/      # parquet outputs
├── notebooks/
│   ├── 01_flatten.ipynb
│   ├── 02_explore.ipynb
│   └── 03_analysis.ipynb
├── src/
│   ├── ingest.py       # JSON -> parquet
│   ├── clean.py        # normalization functions
│   ├── metrics.py      # run rate, phase splits, intervals
│   └── style.py        # shared palette and fonts
├── scenes/
│   ├── style_mixin.py  # Manim base scene
│   ├── scene_chase.py
│   ├── scene_phases.py
│   └── scene_impact.py
├── tests/              # data validation assertions
├── figures/            # static exports
├── media/              # Manim output
├── slides/
├── docs/
│   ├── decisions.md    # every data decision, one line each
│   └── claims.md       # the story as claims
├── Makefile
└── README.md
```

---

## Visual identity

One palette and typeface across Manim scenes, static charts, and slides, defined in `src/style.py`.

| Role | Hex |
|---|---|
| Background (carbon) | `#14130F` |
| Text (cream) | `#EDE6D3` |
| Accent (muted gold) | `#C9A24A` |
| Secondary text | `#8F8A7A` |
| Positive | `#7FA37A` |
| Negative | `#B5654F` |

Font: EB Garamond.

---

## Hero scenes

| Scene | File | Idea |
|---|---|---|
| Chase worm | `scenes/scene_chase.py` | Ball-by-ball chase of a single famous match, wickets as drops |
| Phase evolution | `scenes/scene_phases.py` | Powerplay, middle, and death run rates drifting upward by season |
| Impact Player shift | `scenes/scene_impact.py` | Distribution of innings totals before and after the 2023 rule |

Scenes read pre-computed arrays, not pandas, so renders stay fast and deterministic.

---

## Progress

- [ ] Phase 0: Instructor confirmation, environment verified
- [ ] Phase 1: Data foundation
- [ ] Phase 2: Exploration
- [ ] Phase 3: Story selection (thesis and claims)
- [ ] Phase 4: Analytical hardening
- [ ] Phase 5: Production
- [ ] Phase 6: Assembly and rehearsal

---

## Limitations

Filled in during Phase 4. Expect to cover: small per-season sample sizes, the confounding of the Impact Player effect with the pre-existing scoring trend, the neutral-venue 2020 season, and the exclusion rules above.

---

## Acknowledgements

Ball-by-ball data courtesy of [Cricsheet](https://cricsheet.org). Animations built with [Manim Community](https://www.manim.community/).
