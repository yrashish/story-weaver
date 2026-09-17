# Portfolio Skyline

A portfolio rendered as a city at dusk, in Blender.

Every holding is a tower. How tall it is, what colour its windows glow, whether
it has a warning beacon on the roof and what it is wired to across the skyline
all come straight out of the portfolio data — so a Portfolio Health Check turns
into something you can actually look at.

![Portfolio Skyline](renders/skyline.png)

Rendered headless with Cycles via `bpy`, Blender-as-a-Python-module. There is
no Blender install, no `.blend` to open and no manual modelling step: the scene
is built from JSON every time you run it.

## What the picture means

| You see | It means |
| --- | --- |
| Tower height | Share of total portfolio value |
| Window colour | Return vs. that holding's benchmark — coral lags, slate matches, mint beats |
| Roof beacon | A health-check flag; amber / orange / red for low / medium / high severity |
| Halo on the plaza | Concentration flag on that holding |
| Violet arc between roofs | Shared underlying holdings — thicker arc, more overlap |
| District | Asset class, with its share of the portfolio on the floating sign |
| Central spire | Total portfolio value |
| Gold band on the spire | The invested cost line — everything glowing green above it is unrealised gain |

The sample portfolio is built to show all of it at once: an overweight flexi-cap
fund wearing a concentration halo, a midcap fund flagged red for a 1.72% expense
ratio, and a fat arc between two large-cap funds that hold much the same stocks —
including one running to a directly-held stock the fund also owns.

## Run it

```bash
./run.sh                      # hero still -> renders/skyline.png  (~7 min, 4 cores)
./run.sh --preview            # half size, 32 samples             (~20 s)
./run.sh --turntable 120      # 360 orbit -> frames + an mp4
./run.sh --portfolio data/my_portfolio.json --name mine
```

`run.sh` builds `.venv` on first use. `bpy` 4.5 ships its own Python 3.11 ABI,
so **CPython 3.11 specifically** has to be on PATH; the script says so rather
than failing obscurely. Everything after `run.sh` is passed to the renderer:

| Flag | Default | Does |
| --- | --- | --- |
| `--portfolio PATH` | `data/sample_portfolio.json` | Input data |
| `--out DIR` / `--name STEM` | `renders` / `skyline` | Where output lands |
| `--resolution WxH` | `1920x1080` | Render size |
| `--samples N` | `192` | Cycles samples; noise falls off past ~256 |
| `--azimuth` / `--elevation` | `-118` / `19` | Camera angles in degrees |
| `--turntable N` | off | Render an N-frame orbit |
| `--fps N` / `--no-video` | `24` / off | Orbit frame rate; keep PNGs only |
| `--fog` | off | Volumetric haze — prettier, ~70% slower |
| `--no-labels` / `--no-hud` | off | Drop plaza labels / the caption block |
| `--orbit-no-hud` | off | Caption block in the still, but not in the orbit |
| `--transparent` | off | Alpha background, for compositing |
| `--save-blend` | off | Also write a `.blend` to open in Blender |
| `--preview` | off | Half resolution, ≤32 samples |

Rendering is CPU-only Cycles, so it scales with cores; the timings above are
from 4 of them.

## Your own data

```json
{
  "portfolio_name": "Sample Investor",
  "as_of": "2026-09-17",
  "currency": "INR",
  "districts": [{ "id": "equity_mf", "label": "EQUITY MF" }],
  "holdings": [{
    "id": "parag_parikh_flexi",
    "label": "PPFCF",
    "name": "Parag Parikh Flexi Cap",
    "district": "equity_mf",
    "value": 2350000,
    "invested": 1320000,
    "return_pct": 18.4,
    "benchmark_return_pct": 14.1,
    "expense_ratio": 0.63,
    "flags": [{ "type": "concentration", "severity": "medium" }]
  }],
  "overlaps": [{ "a": "sbi_bluechip", "b": "mirae_large_cap", "score": 0.61 }]
}
```

Only `id`, `district` and `value` are required per holding; everything else
falls back to something sensible. `severity` is `low` / `medium` / `high`, and
`flags[].type` is free text except for `concentration`, which also draws the
halo. `overlaps[].score` runs 0–1 and sets arc thickness. Districts named by a
holding but missing from `districts` get created automatically, and a portfolio
of any size re-frames itself — the camera fits the city by measuring it, not by
a hard-coded distance.

To drive it from a real account, write a loader that returns the same
`Portfolio` object `src/portfolio.py` builds — a Portfolio Health Check maps
onto `flags` almost one-for-one, and fund-overlap output onto `overlaps`.
That module is the only place that knows the input schema.

**Keep real holdings out of the repo.** `data/sample_portfolio.json` is
invented. Point `--portfolio` at a file outside the working tree, or add it to
`.gitignore`, before you render anything with real numbers in it.

## Layout of the code

| File | Role |
| --- | --- |
| `src/skyline.py` | CLI, render loop, orbit, video encode |
| `src/portfolio.py` | The only module that knows the JSON schema |
| `src/city.py` | Data → geometry: districts, towers, beacons, arcs, spire, signage |
| `src/scene.py` | World, ground, camera framing, lights, fog, compositor |
| `src/materials.py` | Procedural shaders — no image textures anywhere |
| `src/buildlib.py` | Mesh/curve/text primitives built from vertex lists |
| `src/palette.py` | Every colour in the render, as sRGB hex |

Two things worth knowing if you extend it:

- **No `bpy.ops` for modelling.** Operators need a window context that does not
  exist when Blender runs as a module, so geometry is built from explicit
  vertex and face lists. Tower walls carry hand-authored UVs in world units,
  which is what keeps windows the same physical size on a 2-metre tower and a
  12-metre one.
- **The camera measures the city.** `scene.fit_camera` projects the scene's
  extreme points, dollies to fit them into a target rectangle, then uses lens
  shift to recentre — which is how the city parks itself on the right of the
  frame and leaves the left for the caption block, at any portfolio size.
