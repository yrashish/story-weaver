"""Scene-level setup: world, ground, camera, lighting, fog and compositing."""

import math

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

import buildlib
import materials
from palette import rgb, SKY_HORIZON


def reset():
    """Start from an empty file — the module keeps state between renders."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.world = materials.dusk_world()
    return scene


def add_ground(radius):
    mat = materials.ground("Ground", ring_spacing=radius / 3.5,
                           fade_radius=radius * 2.0, strength=0.32)
    return buildlib.plane("Ground", radius * 9, radius * 9, material=mat)


def fit_camera(scene, camera, points, box=(0.06, 0.94, 0.07, 0.93),
               iterations=10):
    """Dolly and shift the camera until every point lands inside ``box``.

    ``box`` is (x_min, x_max, y_min, y_max) in normalised frame coordinates, so
    the caller can deliberately park the city in one part of the frame and
    leave the rest for the caption block.

    The camera aims via a TRACK_TO constraint, so its orientation only exists
    after a depsgraph update — hence measuring rather than solving in closed
    form. Distance is corrected first (perspective scale goes as 1/distance),
    then lens shift recentres what is left; shift does not change scale, so the
    two corrections do not fight each other.
    """
    if not points:
        return camera

    x0, x1, y0, y1 = box
    aspect = scene.render.resolution_y / scene.render.resolution_x
    vectors = [Vector(p) for p in points]

    def extents():
        bpy.context.view_layer.update()
        projected = [world_to_camera_view(scene, camera, v) for v in vectors]
        xs = [p.x for p in projected]
        ys = [p.y for p in projected]
        return min(xs), max(xs), min(ys), max(ys)

    for _ in range(iterations):
        min_x, max_x, min_y, max_y = extents()
        scale = max((max_x - min_x) / (x1 - x0), (max_y - min_y) / (y1 - y0))
        if abs(scale - 1.0) > 0.002:
            camera.location = camera.location * scale
            min_x, max_x, min_y, max_y = extents()

        drift_x = (x0 + x1) / 2 - (min_x + max_x) / 2
        drift_y = (y0 + y1) / 2 - (min_y + max_y) / 2
        if abs(drift_x) < 0.002 and abs(drift_y) < 0.002 and abs(scale - 1.0) <= 0.002:
            break
        camera.data.shift_x -= drift_x
        camera.data.shift_y -= drift_y * aspect

    bpy.context.view_layer.update()
    return camera


def add_camera(scene, radius, top_height, azimuth=-118.0, elevation=19.0,
               focal=45.0):
    """Frame the city from a 3/4 hero angle, aimed at a target empty.

    The camera tracks — rather than points at — the target so the turntable can
    orbit by moving the camera alone.
    """
    target = bpy.data.objects.new("CameraTarget", None)
    target.location = (0, 0, top_height * 0.34)
    buildlib.link(target)

    data = bpy.data.cameras.new("Camera")
    data.lens = focal
    data.dof.use_dof = True
    data.dof.focus_object = target
    data.dof.aperture_fstop = 3.2
    data.dof.aperture_blades = 7

    camera = buildlib.link(bpy.data.objects.new("Camera", data))
    distance = radius * 2.55
    a, e = math.radians(azimuth), math.radians(elevation)
    camera.location = (distance * math.cos(a) * math.cos(e),
                       distance * math.sin(a) * math.cos(e),
                       distance * math.sin(e) + top_height * 0.16)

    track = camera.constraints.new('TRACK_TO')
    track.target = target
    track.track_axis = 'TRACK_NEGATIVE_Z'
    track.up_axis = 'UP_Y'

    scene.camera = camera
    return camera, target


def add_lights(radius, top_height):
    """A cold key and a warmer rim. Deliberately dim: the city lights itself."""
    key_data = bpy.data.lights.new("KeyLight", 'AREA')
    key_data.shape = 'SQUARE'
    key_data.size = radius * 1.6
    key_data.energy = radius ** 2 * 42
    key_data.color = (0.42, 0.55, 1.0)
    key = buildlib.link(bpy.data.objects.new("KeyLight", key_data))
    key.location = (-radius * 1.5, -radius * 1.7, top_height * 2.6)
    key.rotation_euler = (math.radians(38), 0, math.radians(-42))

    rim_data = bpy.data.lights.new("RimLight", 'AREA')
    rim_data.shape = 'SQUARE'
    rim_data.size = radius * 1.2
    rim_data.energy = radius ** 2 * 26
    rim_data.color = (1.0, 0.55, 0.72)
    rim = buildlib.link(bpy.data.objects.new("RimLight", rim_data))
    rim.location = (radius * 1.8, radius * 1.4, top_height * 1.8)
    rim.rotation_euler = (math.radians(-46), 0, math.radians(128))

    return key, rim


def add_fog(radius, height, density=0.006):
    """An optional haze box so distant towers sit back in the frame."""
    mat = bpy.data.materials.new("Haze")
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    output = tree.nodes.new('ShaderNodeOutputMaterial')
    volume = tree.nodes.new('ShaderNodeVolumePrincipled')
    volume.inputs['Color'].default_value = rgb(SKY_HORIZON)
    volume.inputs['Density'].default_value = density
    volume.inputs['Anisotropy'].default_value = 0.3
    tree.links.new(volume.outputs['Volume'], output.inputs['Volume'])

    box = buildlib.box("Haze", radius * 2.6, radius * 2.6, height * 2.2,
                       location=(0, 0, 0), materials=[mat])
    box.visible_shadow = False
    return box


def configure_render(scene, resolution=(1920, 1080), samples=192,
                     transparent=False):
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.adaptive_threshold = 0.012
    scene.cycles.max_bounces = 6
    scene.cycles.transmission_bounces = 4
    scene.cycles.volume_bounces = 1
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False

    scene.render.resolution_x, scene.render.resolution_y = resolution
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = transparent
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA' if transparent else 'RGB'
    scene.render.image_settings.compression = 20

    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.exposure = 0.35
    scene.view_settings.gamma = 1.0
    try:
        scene.view_settings.look = 'AgX - Medium High Contrast'
    except TypeError:
        pass   # look names vary between builds; the base transform is enough


def configure_compositor(scene, bloom=0.42, streaks=True):
    """Bloom and a light anamorphic streak — the glow that sells a night city."""
    scene.use_nodes = True
    tree = scene.node_tree
    tree.nodes.clear()

    render_layers = tree.nodes.new('CompositorNodeRLayers')
    render_layers.location = (-400, 0)

    glow = tree.nodes.new('CompositorNodeGlare')
    glow.glare_type = 'BLOOM'
    glow.quality = 'HIGH'
    glow.threshold = 0.85
    glow.size = 8
    glow.mix = bloom - 1.0
    glow.location = (-150, 0)

    composite = tree.nodes.new('CompositorNodeComposite')
    composite.location = (450, 0)

    ln = tree.links.new
    ln(render_layers.outputs['Image'], glow.inputs['Image'])
    tail = glow

    if streaks:
        star = tree.nodes.new('CompositorNodeGlare')
        star.glare_type = 'STREAKS'
        star.quality = 'HIGH'
        star.threshold = 1.1
        star.streaks = 4
        star.angle_offset = math.radians(12)
        star.fade = 0.88
        star.mix = -0.86
        star.location = (100, 0)
        ln(tail.outputs['Image'], star.inputs['Image'])
        tail = star

    ln(tail.outputs['Image'], composite.inputs['Image'])
    return tree
