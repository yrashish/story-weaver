"""Turns a Portfolio into geometry.

The mapping, in one place:

  tower height      share of portfolio value
  window colour     return vs. its benchmark (coral = lagging, mint = beating)
  roof beacon       a health-check flag, coloured by severity
  base halo         concentration flag
  arc between tops  shared underlying holdings (thicker = more overlap)
  central spire     total value; the gold band is the invested cost line, so
                    everything glowing above it is unrealised gain
  district          asset class
"""

import math
from dataclasses import dataclass, field

import bpy

import buildlib
import materials
from palette import (rgb, perf_color, SEVERITY, OVERLAP_ARC, SPIRE_GLASS,
                     COST_BAND, GAIN_GLOW, SPIRE_GAIN, GRID, TEXT, TEXT_DIM,
                     PERF_LOW, PERF_HIGH)
from portfolio import format_money

CELL = 2.75               # grid pitch inside a district
TOWER_MAX_HEIGHT = 11.0   # the largest holding stands this tall
TOWER_MIN_HEIGHT = 1.6
PLAZA_PAD = 1.2
PLAZA_THICKNESS = 0.22
SPIRE_HEIGHT = 13.5
SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}


@dataclass
class City:
    radius: float = 0.0
    top_height: float = 0.0
    tower_tops: dict = field(default_factory=dict)
    districts: list = field(default_factory=list)
    frame_points: list = field(default_factory=list)
    hud: list = field(default_factory=list)


def _grid_shape(count):
    """Slightly wider than deep, so districts read as blocks rather than rows."""
    cols = max(1, math.ceil(math.sqrt(count * 1.4)))
    rows = math.ceil(count / cols)
    return cols, rows


def _ring_radius(sizes, spire_clearance):
    """Smallest ring radius that keeps neighbouring plazas apart."""
    n = len(sizes)
    if n == 1:
        return sizes[0][1] / 2.0 + spire_clearance
    radius = 0.0
    chord = 2 * math.sin(math.pi / n)
    for i in range(n):
        j = (i + 1) % n
        needed = (sizes[i][0] + sizes[j][0]) / 2.0 + 2.2
        radius = max(radius, needed / chord)
    return max(radius, max(d for _, d in sizes) / 2.0 + spire_clearance)


def _tower_height(value, max_value):
    return max(TOWER_MIN_HEIGHT,
               TOWER_MAX_HEIGHT * (value / max_value) ** 0.75)


def _plaza_trim(width, depth, parent, material):
    """Four thin bars outlining a plaza — cheap, and it catches the eye."""
    bar = 0.1
    for name, (w, d, x, y) in {
        "N": (width, bar, 0, depth / 2),
        "S": (width, bar, 0, -depth / 2),
        "E": (bar, depth, width / 2, 0),
        "W": (bar, depth, -width / 2, 0),
    }.items():
        piece = buildlib.box(f"Trim_{name}", w, d, PLAZA_THICKNESS + 0.03,
                             location=(x, y, 0), materials=[material])
        piece.parent = parent


def _add_beacon(holding, top_world, tower_width, plaza_parent, local_xy):
    """Roof beacon (+ halo and a coloured practical light) for a flagged holding."""
    flag = holding.worst_flag
    if flag is None:
        return
    rank = SEVERITY_RANK.get(flag.severity, 0)
    colour = rgb(SEVERITY[flag.severity])
    strength = 9.0 + 7.0 * rank

    mat = materials.emission(f"Beacon_{holding.id}", colour, strength)
    radius = 0.15 + 0.05 * rank
    buildlib.uv_sphere(f"Beacon_{holding.id}", radius,
                       location=(top_world[0], top_world[1],
                                 top_world[2] + radius + 0.25),
                       material=mat)

    buildlib.box(f"Mast_{holding.id}", 0.06, 0.06, 0.28,
                 location=(top_world[0], top_world[1], top_world[2]),
                 materials=[materials.solid(
                     f"MastMat_{holding.id}", rgb("#1a2233"), 0.4, 0.8)] * 2)

    # A halo on the plaza floor marks concentration specifically.
    if any(f.type == "concentration" for f in holding.flags):
        halo = buildlib.ring(f"Halo_{holding.id}", tower_width * 0.92, 0.09,
                             location=(local_xy[0], local_xy[1],
                                       PLAZA_THICKNESS + 0.015),
                             material=materials.emission(
                                 f"HaloMat_{holding.id}", colour, 4.5))
        halo.parent = plaza_parent

    if rank >= 1:
        data = bpy.data.lights.new(f"BeaconLight_{holding.id}", 'POINT')
        data.energy = 140 + 160 * rank
        data.color = colour[:3]
        data.shadow_soft_size = 0.4
        light = buildlib.link(bpy.data.objects.new(f"BeaconLight_{holding.id}", data))
        light.location = (top_world[0], top_world[1], top_world[2] + 0.6)


def _add_district(district, max_value, angle, ring_radius, city, show_labels):
    cols, rows = _grid_shape(len(district.holdings))
    width = cols * CELL + PLAZA_PAD
    depth = rows * CELL + PLAZA_PAD

    centre = (ring_radius * math.cos(angle), ring_radius * math.sin(angle))
    spin = angle - math.pi / 2          # local +Y points away from the spire

    parent = buildlib.link(bpy.data.objects.new(f"District_{district.id}", None))
    parent.location = (centre[0], centre[1], 0)
    parent.rotation_euler = (0, 0, spin)
    parent.empty_display_size = 1.5

    slab = buildlib.box(f"Plaza_{district.id}", width, depth, PLAZA_THICKNESS,
                        materials=[materials.plaza(f"PlazaMat_{district.id}")] * 2)
    slab.parent = parent
    buildlib.bevel(slab, 0.05)
    _plaza_trim(width, depth, parent,
                materials.emission(f"TrimMat_{district.id}", rgb(GRID), 1.8))

    for cx in (-width / 2, width / 2):
        for cy in (-depth / 2, depth / 2):
            corner = buildlib.rotate_xy((cx, cy), spin)
            city.frame_points.append((corner[0] + centre[0],
                                      corner[1] + centre[1], 0.0))

    label_mat = materials.emission(f"LabelMat_{district.id}", rgb(TEXT_DIM), 3.2)
    tallest = 0.0

    for index, holding in enumerate(district.holdings):
        col, row = index % cols, index // cols
        lx = (col - (cols - 1) / 2.0) * CELL
        ly = ((rows - 1) / 2.0 - row) * CELL
        height = _tower_height(holding.value, max_value)
        tallest = max(tallest, height)
        tower_w = 1.5 + 0.4 * (holding.value / max_value) ** 0.5

        facade = materials.facade(
            f"Facade_{holding.id}",
            window_color=perf_color(holding.excess_return),
            strength=5.0 + 4.0 * max(0.0, min(1.0, holding.value / max_value)),
            lit_fraction=0.42 + 0.18 * (index % 3) / 2.0,
            seed=index * 1.7 + len(district.holdings),
        )
        cap = materials.solid(f"Cap_{holding.id}", rgb("#141b2b"), 0.35, 0.9)

        tower = buildlib.box(f"Tower_{holding.id}", tower_w, tower_w, height,
                             location=(lx, ly, PLAZA_THICKNESS),
                             materials=[facade, cap])
        tower.parent = parent
        buildlib.bevel(tower, 0.035)

        # A slim roof slab gives the silhouette a top edge to catch the light.
        roof = buildlib.box(f"Roof_{holding.id}", tower_w * 1.08, tower_w * 1.08,
                            0.12, location=(lx, ly, PLAZA_THICKNESS + height),
                            materials=[cap, cap])
        roof.parent = parent

        world_xy = buildlib.rotate_xy((lx, ly), spin)
        top_world = (world_xy[0] + centre[0], world_xy[1] + centre[1],
                     PLAZA_THICKNESS + height + 0.12)
        city.tower_tops[holding.id] = top_world
        city.frame_points.append(top_world)

        _add_beacon(holding, top_world, tower_w, parent, (lx, ly))

        if show_labels:
            text = buildlib.text(
                f"Label_{holding.id}", holding.label, size=0.48,
                location=(lx, ly - CELL * 0.40, PLAZA_THICKNESS + 0.012),
                material=label_mat)
            text.parent = parent

    return parent, width, depth, centre, tallest


def _add_spire(portfolio, city):
    """The centrepiece: total value, with the invested cost marked in gold."""
    invested_fraction = (portfolio.invested / portfolio.value) if portfolio.value else 0.0
    invested_fraction = max(0.04, min(0.96, invested_fraction))
    cost_height = SPIRE_HEIGHT * invested_fraction

    base_w, top_w = 2.4, 0.95
    def width_at(z):
        return base_w + (top_w - base_w) * (z / SPIRE_HEIGHT)

    plinth = buildlib.box("SpirePlinth", 4.1, 4.1, 0.3,
                          materials=[materials.plaza("SpirePlinthMat")] * 2)
    buildlib.bevel(plinth, 0.08)
    buildlib.ring("SpireRing", 3.2, 0.12, location=(0, 0, 0.315),
                  material=materials.emission("SpireRingMat", rgb(SPIRE_GLASS), 3.0))

    cost_w = width_at(cost_height)
    buildlib.frustum("SpireCost", base_w, cost_w, cost_height,
                     location=(0, 0, 0.3),
                     materials=[materials.spire_glass(
                         "SpireCostMat", rgb("#060d16"), rgb(SPIRE_GLASS), 0.55)] * 2)

    buildlib.box("SpireBand", cost_w * 1.14, cost_w * 1.14, 0.16,
                 location=(0, 0, 0.3 + cost_height - 0.08),
                 materials=[materials.emission("SpireBandMat", rgb(COST_BAND), 5.0)] * 2)

    buildlib.ring("SpireCostCollar", cost_w * 1.45, 0.07,
                  location=(0, 0, 0.3 + cost_height),
                  material=materials.emission("SpireCollarMat", rgb(COST_BAND), 4.0))

    buildlib.frustum("SpireGain", cost_w, top_w, SPIRE_HEIGHT - cost_height,
                     location=(0, 0, 0.3 + cost_height),
                     materials=[materials.spire_glass(
                         "SpireGainMat", rgb("#04140e"), rgb(SPIRE_GAIN), 0.85)] * 2)

    buildlib.box("SpireMast", 0.12, 0.12, 1.8,
                 location=(0, 0, 0.3 + SPIRE_HEIGHT),
                 materials=[materials.solid("SpireMastMat", rgb("#1a2233"), 0.4, 0.9)] * 2)
    buildlib.uv_sphere("SpireBeacon", 0.22, location=(0, 0, 0.3 + SPIRE_HEIGHT + 2.0),
                       material=materials.emission("SpireBeaconMat",
                                                   rgb(GAIN_GLOW), 12.0))

    data = bpy.data.lights.new("SpireLight", 'POINT')
    data.energy = 2200
    data.color = rgb(SPIRE_GLASS)[:3]
    data.shadow_soft_size = 1.2
    light = buildlib.link(bpy.data.objects.new("SpireLight", data))
    light.location = (0, 0, cost_height * 0.7)

    city.top_height = 0.3 + SPIRE_HEIGHT + 2.2
    city.frame_points.append((0.0, 0.0, city.top_height))


def _add_overlap_arcs(portfolio, city):
    for index, overlap in enumerate(portfolio.overlaps):
        start, end = city.tower_tops.get(overlap.a), city.tower_tops.get(overlap.b)
        if not start or not end:
            continue
        span = math.dist(start[:2], end[:2])
        mat = materials.emission(f"ArcMat_{index}", rgb(OVERLAP_ARC),
                                 1.8 + 5.5 * overlap.score)
        buildlib.arc(f"Overlap_{index}", start, end, lift=span * 0.22 + 1.5,
                     material=mat, thickness=0.025 + 0.085 * overlap.score)


def build(portfolio, show_labels=True):
    """Build the whole city and report its extents for camera framing."""
    city = City()
    max_value = max(h.value for h in portfolio.holdings)

    shapes = []
    for district in portfolio.districts:
        cols, rows = _grid_shape(len(district.holdings))
        shapes.append((cols * CELL + PLAZA_PAD, rows * CELL + PLAZA_PAD))
    ring_radius = _ring_radius(shapes, spire_clearance=4.2)

    outer = 0.0
    for index, district in enumerate(portfolio.districts):
        # Districts run clockwise from the near side by value, so the largest
        # sits front-right of the default camera and the spire stays clear.
        angle = -math.pi / 2 + 2 * math.pi * index / len(portfolio.districts)
        _, width, depth, centre, tallest = _add_district(
            district, max_value, angle, ring_radius, city, show_labels)
        city.districts.append((district, centre, tallest))
        outer = max(outer, math.hypot(*centre) + max(width, depth) / 2.0)

    _add_spire(portfolio, city)
    _add_overlap_arcs(portfolio, city)

    city.radius = outer
    return city


def _pretty_date(iso):
    from datetime import datetime
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d %b %Y").upper()
    except (ValueError, TypeError):
        return iso or ""


def add_district_signs(city, camera, portfolio):
    """Floating district names that turn to face the camera as it orbits."""
    name_mat = materials.emission("SignName", rgb(TEXT), 2.6)
    share_mat = materials.emission("SignShare", rgb(TEXT_DIM), 2.0)
    leader_mat = materials.emission("SignLeader", rgb(GRID), 1.1)

    for index, (district, centre, tallest) in enumerate(city.districts):
        anchor = buildlib.link(
            bpy.data.objects.new(f"Sign_{district.id}", None))
        lift = tallest + 2.6 + 2.6 * (index % 3)
        anchor.location = (centre[0], centre[1], lift)
        city.frame_points.append((centre[0], centre[1], lift + 0.8))
        anchor.empty_display_size = 0.8
        buildlib.billboard(anchor, camera)

        title = buildlib.text(f"SignText_{district.id}", district.label,
                              size=0.85, material=name_mat)
        title.parent = anchor

        share = district.value / portfolio.value * 100 if portfolio.value else 0
        detail = buildlib.text(
            f"SignShare_{district.id}",
            f"{share:.0f}%  {format_money(district.value, portfolio.currency)}",
            size=0.44, location=(0, -0.82, 0), material=share_mat)
        detail.parent = anchor

        # A leader line ties each floating sign back to its own plaza, so the
        # signs stay readable when two districts line up from the camera.
        buildlib.box(f"Leader_{district.id}", 0.035, 0.035,
                     lift - 1.0 - PLAZA_THICKNESS,
                     location=(centre[0], centre[1], PLAZA_THICKNESS),
                     materials=[leader_mat] * 2)


def add_hud(city, camera, portfolio, distance=14.0):
    """A caption block pinned to the camera, so it holds still during an orbit.

    Parenting to the camera (rather than placing it in the world) means the
    text keeps its screen position and scale no matter where the camera is,
    which is what makes the turntable readable.
    """
    anchor = buildlib.link(bpy.data.objects.new("HUD", None))
    anchor.parent = camera
    anchor.location = (0, 0, -distance)
    anchor.empty_display_size = 0.5

    half_w = distance * 0.3462
    half_h = half_w * 9.0 / 16.0
    left = -half_w + 0.42
    top = half_h - 0.34

    bright = materials.emission("HudBright", rgb(TEXT), 2.4)
    dim = materials.emission("HudDim", rgb(TEXT_DIM), 2.0)
    gain_mat = materials.emission("HudGain", rgb(PERF_HIGH), 2.6)
    loss_mat = materials.emission("HudLoss", rgb(PERF_LOW), 2.6)

    def line(name, body, size, x, y, material, align='LEFT'):
        obj = buildlib.text(f"HUD_{name}", body, size=size,
                            location=(x, y, 0), material=material, align=align)
        obj.parent = anchor
        city.hud.append(obj)
        return obj

    line("Title", "PORTFOLIO SKYLINE", 0.38, left, top, bright)
    line("Sub", f"{portfolio.name.upper()}   //   {_pretty_date(portfolio.as_of)}",
         0.155, left, top - 0.40, dim)

    line("Total", format_money(portfolio.value, portfolio.currency),
         0.30, left, top - 1.02, bright)
    gain = portfolio.gain_pct
    line("Gain", f"{gain:+.1f}% overall   //   {len(portfolio.holdings)} holdings"
                 f"   //   {len(portfolio.districts)} asset classes",
         0.155, left, top - 1.38, gain_mat if gain >= 0 else loss_mat)

    # Legend
    row = -half_h + 1.62
    step = 0.34
    swatch_x = left + 0.55
    text_x = left + 1.32

    bar = buildlib.plane("HUD_PerfBar", 1.05, 0.10,
                         location=(swatch_x, row, 0),
                         material=materials.perf_gradient("HudPerfBar"))
    bar.parent = anchor
    city.hud.append(bar)
    line("Legend1", "LIGHTS   return vs benchmark", 0.165,
         text_x, row, dim)

    row -= step
    for i, severity in enumerate(("low", "medium", "high")):
        dot = buildlib.plane(f"HUD_Sev{i}", 0.13, 0.13,
                             location=(swatch_x - 0.42 + i * 0.30, row, 0),
                             material=materials.emission(
                                 f"HudSev{i}", rgb(SEVERITY[severity]), 3.0))
        dot.parent = anchor
        city.hud.append(dot)
    line("Legend2", "BEACON   health-check flag", 0.165,
         text_x, row, dim)

    row -= step
    arc_bar = buildlib.plane("HUD_ArcBar", 1.05, 0.07,
                             location=(swatch_x, row, 0),
                             material=materials.emission(
                                 "HudArcBar", rgb(OVERLAP_ARC), 3.0))
    arc_bar.parent = anchor
    city.hud.append(arc_bar)
    line("Legend3", "ARC   shared holdings", 0.165,
         text_x, row, dim)

    row -= step
    band = buildlib.plane("HUD_BandBar", 1.05, 0.07,
                          location=(swatch_x, row, 0),
                          material=materials.emission(
                              "HudBandBar", rgb(COST_BAND), 3.0))
    band.parent = anchor
    city.hud.append(band)
    line("Legend4", "BAND   invested cost line", 0.165, text_x, row, dim)

    row -= step
    line("Legend5", "HEIGHT   share of value", 0.165,
         text_x, row, dim)

    return anchor


def set_hud_visible(city, visible):
    for obj in city.hud:
        obj.hide_render = not visible
