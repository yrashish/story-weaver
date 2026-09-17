"""Thin wrappers over Blender's data API for the primitives the city needs.

Everything here builds meshes from explicit vertex/face lists rather than
bpy.ops, because operators depend on a window context that does not exist when
Blender runs as a plain Python module.
"""

import math

import bpy

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
]

_font_cache = {}


def link(obj, collection=None):
    (collection or bpy.context.scene.collection).objects.link(obj)
    return obj


def mesh_object(name, verts, faces, uvs=None, mat_indices=None, materials=()):
    """Build a mesh object. ``uvs`` is one (u, v) per face corner, flattened."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()

    if uvs:
        layer = mesh.uv_layers.new(name="UVMap")
        for i, uv in enumerate(uvs):
            layer.data[i].uv = uv

    for mat in materials:
        mesh.materials.append(mat)
    if mat_indices:
        for poly, index in zip(mesh.polygons, mat_indices):
            poly.material_index = index

    mesh.shade_flat()
    return link(bpy.data.objects.new(name, mesh))


def box(name, width, depth, height, location=(0, 0, 0), materials=(), uv_scale=1.0):
    """An axis-aligned box with its origin at the centre of its base.

    Side faces are UV-mapped in world units (u along the face, v up the wall) so
    a window texture keeps the same physical size on every tower, and they use
    material slot 0 while the cap faces use slot 1.
    """
    hw, hd = width / 2.0, depth / 2.0
    verts = [
        (-hw, -hd, 0), (hw, -hd, 0), (hw, hd, 0), (-hw, hd, 0),
        (-hw, -hd, height), (hw, -hd, height), (hw, hd, height), (-hw, hd, height),
    ]
    faces = [
        (0, 3, 2, 1),            # bottom  (cap)
        (4, 5, 6, 7),            # top     (cap)
        (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),   # walls
    ]
    w, d, h = width * uv_scale, depth * uv_scale, height * uv_scale
    uvs = []
    uvs += [(0, 0), (w, 0), (w, d), (0, d)]      # bottom
    uvs += [(0, 0), (w, 0), (w, d), (0, d)]      # top
    for span in (w, d, w, d):                    # walls, in face order
        uvs += [(0, 0), (span, 0), (span, h), (0, h)]

    mat_indices = [1, 1, 0, 0, 0, 0] if len(materials) > 1 else None
    obj = mesh_object(name, verts, faces, uvs, mat_indices, materials)
    obj.location = location
    return obj


def frustum(name, base, top, height, location=(0, 0, 0), materials=(), uv_scale=1.0):
    """A tapered square column — the same topology as ``box`` with a smaller top."""
    hb, ht = base / 2.0, top / 2.0
    verts = [
        (-hb, -hb, 0), (hb, -hb, 0), (hb, hb, 0), (-hb, hb, 0),
        (-ht, -ht, height), (ht, -ht, height), (ht, ht, height), (-ht, ht, height),
    ]
    faces = [
        (0, 3, 2, 1), (4, 5, 6, 7),
        (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    b, h = base * uv_scale, height * uv_scale
    uvs = [(0, 0), (b, 0), (b, b), (0, b)] * 2
    for _ in range(4):
        uvs += [(0, 0), (b, 0), (b, h), (0, h)]

    mat_indices = [1, 1, 0, 0, 0, 0] if len(materials) > 1 else None
    obj = mesh_object(name, verts, faces, uvs, mat_indices, materials)
    obj.location = location
    return obj


def plane(name, width, depth, location=(0, 0, 0), material=None):
    hw, hd = width / 2.0, depth / 2.0
    verts = [(-hw, -hd, 0), (hw, -hd, 0), (hw, hd, 0), (-hw, hd, 0)]
    uvs = [(0, 0), (1, 0), (1, 1), (0, 1)]
    obj = mesh_object(name, verts, [(0, 1, 2, 3)], uvs,
                      materials=[material] if material else ())
    obj.location = location
    return obj


def ring(name, radius, width, location=(0, 0, 0), material=None, segments=96):
    """A flat annulus — used for beacon halos and the plaza trim."""
    inner, outer = radius - width / 2.0, radius + width / 2.0
    verts, faces, uvs = [], [], []
    for i in range(segments):
        a = 2 * math.pi * i / segments
        verts += [(inner * math.cos(a), inner * math.sin(a), 0),
                  (outer * math.cos(a), outer * math.sin(a), 0)]
    for i in range(segments):
        j = (i + 1) % segments
        faces.append((i * 2, i * 2 + 1, j * 2 + 1, j * 2))
        uvs += [(0, 0), (1, 0), (1, 1), (0, 1)]
    obj = mesh_object(name, verts, faces, uvs,
                      materials=[material] if material else ())
    obj.location = location
    return obj


def arc(name, start, end, lift, material=None, thickness=0.05, samples=28):
    """A quadratic-bezier tube from ``start`` to ``end``, bulging up by ``lift``."""
    mid = [(start[i] + end[i]) / 2.0 for i in range(3)]
    mid[2] = max(start[2], end[2]) + lift

    curve = bpy.data.curves.new(name, type='CURVE')
    curve.dimensions = '3D'
    curve.bevel_depth = thickness
    curve.bevel_resolution = 2
    curve.resolution_u = 4

    spline = curve.splines.new('POLY')
    spline.points.add(samples - 1)
    for i in range(samples):
        t = i / (samples - 1)
        point = [
            (1 - t) ** 2 * start[k] + 2 * (1 - t) * t * mid[k] + t ** 2 * end[k]
            for k in range(3)
        ]
        spline.points[i].co = (*point, 1.0)

    if material:
        curve.materials.append(material)
    return link(bpy.data.objects.new(name, curve))


def get_font():
    for path in FONT_CANDIDATES:
        if path in _font_cache:
            return _font_cache[path]
        try:
            font = bpy.data.fonts.load(path)
        except RuntimeError:
            continue
        _font_cache[path] = font
        return font
    return None   # Blender's built-in Bfont


def text(name, body, size=1.0, location=(0, 0, 0), rotation=(0, 0, 0),
         material=None, align='CENTER', extrude=0.0):
    curve = bpy.data.curves.new(name, type='FONT')
    curve.body = body
    curve.size = size
    curve.align_x = align
    curve.align_y = 'CENTER'
    curve.extrude = extrude
    font = get_font()
    if font:
        curve.font = font
    if material:
        curve.materials.append(material)
    obj = link(bpy.data.objects.new(name, curve))
    obj.location = location
    obj.rotation_euler = rotation
    return obj


def bevel(obj, width=0.02, segments=2):
    mod = obj.modifiers.new("Bevel", 'BEVEL')
    mod.width = width
    mod.segments = segments
    mod.limit_method = 'ANGLE'
    mod.angle_limit = math.radians(40)
    return mod


def rotate_xy(point, angle):
    x, y = point
    return (x * math.cos(angle) - y * math.sin(angle),
            x * math.sin(angle) + y * math.cos(angle))


def uv_sphere(name, radius, location=(0, 0, 0), material=None,
              segments=18, rings=10):
    verts = [(0, 0, radius)]
    for r in range(1, rings):
        phi = math.pi * r / rings
        z, ring_r = radius * math.cos(phi), radius * math.sin(phi)
        for s in range(segments):
            theta = 2 * math.pi * s / segments
            verts.append((ring_r * math.cos(theta), ring_r * math.sin(theta), z))
    verts.append((0, 0, -radius))

    faces = []
    for s in range(segments):
        faces.append((0, 1 + s, 1 + (s + 1) % segments))
    for r in range(rings - 2):
        base, nxt = 1 + r * segments, 1 + (r + 1) * segments
        for s in range(segments):
            s2 = (s + 1) % segments
            faces.append((base + s, nxt + s, nxt + s2, base + s2))
    last, bottom = 1 + (rings - 2) * segments, len(verts) - 1
    for s in range(segments):
        faces.append((bottom, last + (s + 1) % segments, last + s))

    obj = mesh_object(name, verts, faces,
                      materials=[material] if material else ())
    obj.data.shade_smooth()
    obj.location = location
    return obj


def billboard(obj, camera):
    """Make an object always face the camera, including through a turntable."""
    track = obj.constraints.new('TRACK_TO')
    track.target = camera
    track.track_axis = 'TRACK_Z'
    track.up_axis = 'UP_Y'
    return track
