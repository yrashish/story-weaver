"""Colour palette for the skyline, defined once in sRGB hex.

Blender shader sockets want linear-light values, so everything is converted on
the way in. Keeping the hex codes here means the look can be retuned without
touching any shader code.
"""


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def rgb(hex_code, alpha=1.0):
    """'#35e39f' -> (r, g, b, a) in linear space."""
    h = hex_code.lstrip("#")
    channels = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(srgb_to_linear(c) for c in channels) + (alpha,)


# Environment
SKY_TOP = "#060913"
SKY_HORIZON = "#141d3a"
GROUND = "#070a12"
PLAZA = "#10172a"
GRID = "#1e4fa8"

# Performance ramp: underperforming the benchmark -> matching it -> beating it
PERF_LOW = "#ff5168"
PERF_MID = "#5f77bd"
PERF_HIGH = "#35e39f"

# Health-check beacons, by severity
SEVERITY = {
    "low": "#ffc94d",
    "medium": "#ff8a3d",
    "high": "#ff3b4e",
}

# Structural accents
OVERLAP_ARC = "#a56bff"
# Saturated on purpose: a pale emission colour clips to white once it is bright
# enough to glow, and the spire loses the cost/gain distinction entirely.
SPIRE_GLASS = "#2f9fe0"
SPIRE_GAIN = "#19d98c"
COST_BAND = "#ffd36e"
GAIN_GLOW = "#35e39f"
TEXT = "#c3d6ff"
TEXT_DIM = "#5f7096"

FACADE = "#080c16"


def perf_color(excess_return_pct, span=6.0):
    """Blend the performance ramp from excess return over the benchmark.

    ``span`` is the excess (in percentage points) that saturates the ramp, so
    +6pp reads fully mint and -6pp fully coral.
    """
    t = max(0.0, min(1.0, (excess_return_pct + span) / (2 * span)))
    if t < 0.5:
        a, b, local = rgb(PERF_LOW), rgb(PERF_MID), t * 2
    else:
        a, b, local = rgb(PERF_MID), rgb(PERF_HIGH), (t - 0.5) * 2
    return tuple(a[i] + (b[i] - a[i]) * local for i in range(3)) + (1.0,)
