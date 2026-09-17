"""Shader graphs for the skyline.

Everything is procedural — no image textures — so a render is reproducible from
the data file alone and the .blend stays self-contained.
"""

import bpy

from palette import rgb, FACADE, GROUND, PLAZA, GRID, SKY_TOP, SKY_HORIZON


def _empty_material(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    output = tree.nodes.new('ShaderNodeOutputMaterial')
    output.location = (600, 0)
    return mat, tree, output


def facade(name, window_color, strength=6.0, lit_fraction=0.55, seed=0.0,
           window_w=0.42, window_h=0.52):
    """Tower walls: dark glass with a grid of individually lit windows.

    The window grid comes from a Brick texture reading the UVs laid down in
    ``buildlib.box`` (1 UV unit == 1 Blender unit), so window size is physical
    and identical on every tower regardless of how tall it is. The Brick node's
    per-brick random pick between Color1 and Color2 is what decides which
    windows are lit; ``seed`` slides the pattern so no two towers match.
    """
    mat, tree, output = _empty_material(name)

    uv = tree.nodes.new('ShaderNodeUVMap')
    uv.uv_map = "UVMap"
    uv.location = (-1000, 0)

    mapping = tree.nodes.new('ShaderNodeMapping')
    mapping.location = (-820, 0)
    mapping.inputs['Location'].default_value = (seed * 3.7, seed * 1.9, 0.0)
    mapping.inputs['Scale'].default_value = (1.0 / window_w, 1.0 / window_h, 1.0)

    brick = tree.nodes.new('ShaderNodeTexBrick')
    brick.location = (-620, 0)
    brick.offset = 0.0              # aligned grid, not a running bond
    brick.squash = 1.0
    brick.inputs['Color1'].default_value = (1, 1, 1, 1)
    brick.inputs['Color2'].default_value = (0, 0, 0, 1)
    brick.inputs['Mortar'].default_value = (0, 0, 0, 1)
    brick.inputs['Scale'].default_value = 1.0
    brick.inputs['Mortar Size'].default_value = 0.16
    brick.inputs['Mortar Smooth'].default_value = 0.1
    brick.inputs['Bias'].default_value = lit_fraction * 2.0 - 1.0
    brick.inputs['Brick Width'].default_value = 1.0
    brick.inputs['Row Height'].default_value = 1.0

    # Which windows are lit (Color) masked by the window frames (Fac).
    lit = tree.nodes.new('ShaderNodeMath')
    lit.operation = 'MULTIPLY'
    lit.location = (-400, 100)

    # Per-window brightness variation, so the grid does not read as a stencil.
    noise = tree.nodes.new('ShaderNodeTexNoise')
    noise.location = (-620, -320)
    noise.inputs['Scale'].default_value = 14.0
    noise.inputs['Detail'].default_value = 1.0

    vary = tree.nodes.new('ShaderNodeMapRange')
    vary.location = (-400, -320)
    vary.inputs['From Min'].default_value = 0.2
    vary.inputs['From Max'].default_value = 0.8
    vary.inputs['To Min'].default_value = 0.35
    vary.inputs['To Max'].default_value = 1.35

    varied = tree.nodes.new('ShaderNodeMath')
    varied.operation = 'MULTIPLY'
    varied.location = (-220, 0)

    gain = tree.nodes.new('ShaderNodeMath')
    gain.operation = 'MULTIPLY'
    gain.inputs[1].default_value = strength
    gain.location = (-40, 0)

    bsdf = tree.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.location = (200, 0)
    bsdf.inputs['Base Color'].default_value = rgb(FACADE)
    bsdf.inputs['Metallic'].default_value = 0.65
    bsdf.inputs['Roughness'].default_value = 0.16
    bsdf.inputs['Emission Color'].default_value = window_color

    ln = tree.links.new
    ln(uv.outputs['UV'], mapping.inputs['Vector'])
    ln(mapping.outputs['Vector'], brick.inputs['Vector'])
    ln(mapping.outputs['Vector'], noise.inputs['Vector'])
    ln(brick.outputs['Color'], lit.inputs[0])
    ln(brick.outputs['Fac'], lit.inputs[1])
    ln(noise.outputs['Fac'], vary.inputs['Value'])
    ln(lit.outputs['Value'], varied.inputs[0])
    ln(vary.outputs['Result'], varied.inputs[1])
    ln(varied.outputs['Value'], gain.inputs[0])
    ln(gain.outputs['Value'], bsdf.inputs['Emission Strength'])
    ln(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat


def emission(name, color, strength=4.0):
    mat, tree, output = _empty_material(name)
    node = tree.nodes.new('ShaderNodeEmission')
    node.location = (300, 0)
    node.inputs['Color'].default_value = color
    node.inputs['Strength'].default_value = strength
    tree.links.new(node.outputs['Emission'], output.inputs['Surface'])
    return mat


def solid(name, color, roughness=0.4, metallic=0.0, emission_color=None,
          emission_strength=0.0):
    mat, tree, output = _empty_material(name)
    bsdf = tree.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.location = (300, 0)
    bsdf.inputs['Base Color'].default_value = color
    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Metallic'].default_value = metallic
    if emission_color:
        bsdf.inputs['Emission Color'].default_value = emission_color
        bsdf.inputs['Emission Strength'].default_value = emission_strength
    tree.links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat


def spire_glass(name, color, glow_color, glow_strength=7.0, band_scale=1.8):
    """Dark glass with glowing horizontal bands — used for the value spire.

    Emission comes from three stacked terms: a constant floor so the column
    never goes black, horizontal light bands read off the object Z coordinate,
    and a Fresnel term that lights the silhouette edges. Real transmission
    would be slower and noisier, and reads worse against a dark sky.
    """
    mat, tree, output = _empty_material(name)

    coords = tree.nodes.new('ShaderNodeTexCoord')
    coords.location = (-1000, 0)
    separate = tree.nodes.new('ShaderNodeSeparateXYZ')
    separate.location = (-820, 0)

    scale = tree.nodes.new('ShaderNodeMath')
    scale.operation = 'MULTIPLY'
    scale.inputs[1].default_value = band_scale
    scale.location = (-640, 100)

    frac = tree.nodes.new('ShaderNodeMath')
    frac.operation = 'FRACT'
    frac.location = (-460, 100)

    band = tree.nodes.new('ShaderNodeMapRange')
    band.location = (-280, 100)
    band.inputs['From Min'].default_value = 0.72
    band.inputs['From Max'].default_value = 0.95
    band.inputs['To Min'].default_value = 0.0
    band.inputs['To Max'].default_value = 1.2
    band.clamp = True

    weight = tree.nodes.new('ShaderNodeLayerWeight')
    weight.location = (-640, -260)
    weight.inputs['Blend'].default_value = 0.28

    rim = tree.nodes.new('ShaderNodeMath')
    rim.operation = 'MULTIPLY'
    rim.inputs[1].default_value = 1.8
    rim.location = (-280, -260)

    total = tree.nodes.new('ShaderNodeMath')
    total.operation = 'ADD'
    total.location = (-80, 0)

    floor_ = tree.nodes.new('ShaderNodeMath')
    floor_.operation = 'ADD'
    floor_.inputs[1].default_value = 0.30
    floor_.location = (80, 0)

    gain = tree.nodes.new('ShaderNodeMath')
    gain.operation = 'MULTIPLY'
    gain.inputs[1].default_value = glow_strength
    gain.location = (240, 0)

    bsdf = tree.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.location = (420, -200)
    bsdf.inputs['Base Color'].default_value = color
    bsdf.inputs['Metallic'].default_value = 0.5
    bsdf.inputs['Roughness'].default_value = 0.11
    bsdf.inputs['Emission Color'].default_value = glow_color

    ln = tree.links.new
    ln(coords.outputs['Object'], separate.inputs['Vector'])
    ln(separate.outputs['Z'], scale.inputs[0])
    ln(scale.outputs['Value'], frac.inputs[0])
    ln(frac.outputs['Value'], band.inputs['Value'])
    ln(weight.outputs['Fresnel'], rim.inputs[0])
    ln(band.outputs['Result'], total.inputs[0])
    ln(rim.outputs['Value'], total.inputs[1])
    ln(total.outputs['Value'], floor_.inputs[0])
    ln(floor_.outputs['Value'], gain.inputs[0])
    ln(gain.outputs['Value'], bsdf.inputs['Emission Strength'])
    ln(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat


def ground(name, ring_spacing=6.0, fade_radius=70.0, strength=1.6):
    """Wet-tarmac ground with concentric range rings fading out with distance."""
    mat, tree, output = _empty_material(name)

    coords = tree.nodes.new('ShaderNodeTexCoord')
    coords.location = (-1100, 0)

    length = tree.nodes.new('ShaderNodeVectorMath')
    length.operation = 'LENGTH'
    length.location = (-920, 0)

    scale = tree.nodes.new('ShaderNodeMath')
    scale.operation = 'DIVIDE'
    scale.inputs[1].default_value = ring_spacing
    scale.location = (-740, 100)

    frac = tree.nodes.new('ShaderNodeMath')
    frac.operation = 'FRACT'
    frac.location = (-560, 100)

    line = tree.nodes.new('ShaderNodeMath')
    line.operation = 'GREATER_THAN'
    line.inputs[1].default_value = 0.955
    line.location = (-380, 100)

    fade = tree.nodes.new('ShaderNodeMapRange')
    fade.location = (-560, -220)
    fade.inputs['From Min'].default_value = 8.0
    fade.inputs['From Max'].default_value = fade_radius
    fade.inputs['To Min'].default_value = 1.0
    fade.inputs['To Max'].default_value = 0.0

    masked = tree.nodes.new('ShaderNodeMath')
    masked.operation = 'MULTIPLY'
    masked.location = (-200, 0)

    gain = tree.nodes.new('ShaderNodeMath')
    gain.operation = 'MULTIPLY'
    gain.inputs[1].default_value = strength
    gain.location = (-20, 0)

    bsdf = tree.nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.location = (300, 0)
    bsdf.inputs['Base Color'].default_value = rgb(GROUND)
    bsdf.inputs['Metallic'].default_value = 0.7
    bsdf.inputs['Roughness'].default_value = 0.26
    bsdf.inputs['Emission Color'].default_value = rgb(GRID)

    ln = tree.links.new
    ln(coords.outputs['Object'], length.inputs[0])
    ln(length.outputs['Value'], scale.inputs[0])
    ln(length.outputs['Value'], fade.inputs['Value'])
    ln(scale.outputs['Value'], frac.inputs[0])
    ln(frac.outputs['Value'], line.inputs[0])
    ln(line.outputs['Value'], masked.inputs[0])
    ln(fade.outputs['Result'], masked.inputs[1])
    ln(masked.outputs['Value'], gain.inputs[0])
    ln(gain.outputs['Value'], bsdf.inputs['Emission Strength'])
    ln(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat


def plaza(name):
    return solid(name, rgb(PLAZA), roughness=0.34, metallic=0.35)


def dusk_world(strength=0.36):
    """A dark gradient sky so the towers keep a faint rim against the horizon."""
    world = bpy.data.worlds.new("DuskSky")
    world.use_nodes = True
    tree = world.node_tree
    tree.nodes.clear()
    output = tree.nodes.new('ShaderNodeOutputWorld')
    output.location = (600, 0)

    coords = tree.nodes.new('ShaderNodeTexCoord')
    coords.location = (-600, 0)
    separate = tree.nodes.new('ShaderNodeSeparateXYZ')
    separate.location = (-420, 0)

    height = tree.nodes.new('ShaderNodeMapRange')
    height.location = (-240, 0)
    height.inputs['From Min'].default_value = -0.25
    height.inputs['From Max'].default_value = 0.55

    gradient = tree.nodes.new('ShaderNodeMixRGB')
    gradient.location = (0, 0)
    gradient.inputs['Color1'].default_value = rgb(SKY_HORIZON)
    gradient.inputs['Color2'].default_value = rgb(SKY_TOP)

    background = tree.nodes.new('ShaderNodeBackground')
    background.location = (300, 0)
    background.inputs['Strength'].default_value = strength

    ln = tree.links.new
    ln(coords.outputs['Generated'], separate.inputs['Vector'])
    ln(separate.outputs['Z'], height.inputs['Value'])
    ln(height.outputs['Result'], gradient.inputs['Fac'])
    ln(gradient.outputs['Color'], background.inputs['Color'])
    ln(background.outputs['Background'], output.inputs['Surface'])
    return world


def perf_gradient(name, strength=2.2):
    """The legend swatch: the same coral -> slate -> mint ramp the towers use."""
    from palette import PERF_LOW, PERF_MID, PERF_HIGH

    mat, tree, output = _empty_material(name)
    uv = tree.nodes.new('ShaderNodeUVMap')
    uv.uv_map = "UVMap"
    uv.location = (-600, 0)
    separate = tree.nodes.new('ShaderNodeSeparateXYZ')
    separate.location = (-420, 0)

    ramp = tree.nodes.new('ShaderNodeValToRGB')
    ramp.location = (-240, 0)
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = rgb(PERF_LOW)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = rgb(PERF_HIGH)
    middle = ramp.color_ramp.elements.new(0.5)
    middle.color = rgb(PERF_MID)

    node = tree.nodes.new('ShaderNodeEmission')
    node.location = (100, 0)
    node.inputs['Strength'].default_value = strength

    ln = tree.links.new
    ln(uv.outputs['UV'], separate.inputs['Vector'])
    ln(separate.outputs['X'], ramp.inputs['Fac'])
    ln(ramp.outputs['Color'], node.inputs['Color'])
    ln(node.outputs['Emission'], output.inputs['Surface'])
    return mat
