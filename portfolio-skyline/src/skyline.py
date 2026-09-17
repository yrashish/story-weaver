#!/usr/bin/env python
"""Render a portfolio as a 3D city.

    python src/skyline.py --portfolio data/sample_portfolio.json --out renders

Runs against Blender as a Python module (``pip install bpy``), so no Blender
GUI or ``blender`` binary is required.
"""

import argparse
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy   # noqa: E402

import city as city_builder   # noqa: E402
import portfolio as portfolio_module   # noqa: E402
import scene as scene_module   # noqa: E402


def parse_args(argv):
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--portfolio",
                        default=os.path.join(here, "data", "sample_portfolio.json"),
                        help="portfolio JSON to render")
    parser.add_argument("--out", default=os.path.join(here, "renders"),
                        help="output directory")
    parser.add_argument("--name", default="skyline", help="output file stem")
    parser.add_argument("--resolution", default="1920x1080", help="WxH pixels")
    parser.add_argument("--samples", type=int, default=192,
                        help="Cycles samples per pixel")
    parser.add_argument("--azimuth", type=float, default=-118.0,
                        help="camera compass angle in degrees")
    parser.add_argument("--elevation", type=float, default=21.0,
                        help="camera height angle in degrees")
    parser.add_argument("--turntable", type=int, default=0, metavar="FRAMES",
                        help="also render an N-frame orbit")
    parser.add_argument("--fps", type=int, default=24, help="orbit frame rate")
    parser.add_argument("--no-video", action="store_true",
                        help="keep orbit frames as PNGs, skip encoding")
    parser.add_argument("--fog", action="store_true",
                        help="add volumetric haze (slower, prettier)")
    parser.add_argument("--no-labels", action="store_true",
                        help="hide the per-holding plaza labels")
    parser.add_argument("--no-hud", action="store_true",
                        help="hide the title and legend block")
    parser.add_argument("--orbit-no-hud", action="store_true",
                        help="keep the caption block in the still but drop it "
                             "from the orbit frames")
    parser.add_argument("--transparent", action="store_true",
                        help="render with a transparent background")
    parser.add_argument("--save-blend", action="store_true",
                        help="also write a .blend you can open in Blender")
    parser.add_argument("--preview", action="store_true",
                        help="fast, small, noisy render for iterating")
    return parser.parse_args(argv)


def build_scene(args, data):
    scene = scene_module.reset()

    built = city_builder.build(data, show_labels=not args.no_labels)
    scene_module.add_ground(built.radius)
    scene_module.add_lights(built.radius, built.top_height)

    camera, _ = scene_module.add_camera(
        scene, built.radius, built.top_height,
        azimuth=args.azimuth, elevation=args.elevation)

    city_builder.add_district_signs(built, camera, data)
    # Fit before the HUD is attached: the HUD rides the camera, so it is always
    # in frame and must not influence how far back the camera sits.
    # With the caption block on, the city is parked in the right of the frame
    # so the two never fight for the same pixels.
    box = (0.33, 0.985, 0.08, 0.97) if not args.no_hud else (0.06, 0.94, 0.07, 0.93)
    scene_module.fit_camera(scene, camera, built.frame_points, box=box)
    if not args.no_hud:
        city_builder.add_hud(built, camera, data)

    if args.fog:
        scene_module.add_fog(built.radius, built.top_height)

    width, height = (int(v) for v in args.resolution.lower().split("x"))
    if args.preview:
        width, height = width // 2, height // 2
        args.samples = min(args.samples, 32)

    scene_module.configure_render(scene, (width, height), args.samples,
                                  transparent=args.transparent)
    scene_module.configure_compositor(scene)
    return scene, built, camera


def render_still(scene, path):
    scene.render.filepath = path
    started = time.time()
    bpy.ops.render.render(write_still=True)
    return time.time() - started


def render_turntable(scene, camera, args, directory):
    """Orbit the camera by repositioning it per frame — no animation data needed."""
    os.makedirs(directory, exist_ok=True)
    distance = math.hypot(camera.location.x, camera.location.y)
    z = camera.location.z
    frames = []
    for index in range(args.turntable):
        angle = math.radians(args.azimuth) + 2 * math.pi * index / args.turntable
        camera.location = (distance * math.cos(angle), distance * math.sin(angle), z)
        path = os.path.join(directory, f"frame_{index + 1:04d}.png")
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        frames.append(path)
        print(f"  frame {index + 1}/{args.turntable}", flush=True)
    return frames


def encode_video(frames, out_path, fps):
    """Stitch the orbit PNGs into an MP4 using Blender's own sequencer."""
    if not frames:
        return None
    video = bpy.data.scenes.new("Encode")
    video.frame_start = 1
    video.frame_end = len(frames)
    video.render.fps = fps
    video.render.resolution_x = bpy.context.scene.render.resolution_x
    video.render.resolution_y = bpy.context.scene.render.resolution_y
    video.render.image_settings.file_format = 'FFMPEG'
    video.render.ffmpeg.format = 'MPEG4'
    video.render.ffmpeg.codec = 'H264'
    video.render.ffmpeg.constant_rate_factor = 'HIGH'
    video.render.ffmpeg.ffmpeg_preset = 'GOOD'
    video.render.filepath = out_path
    video.sequence_editor_create()

    editor = video.sequence_editor
    # Blender 4.4 renamed sequences -> strips; support both spellings.
    strips = getattr(editor, "strips", None) or editor.sequences
    strip = strips.new_image(name="orbit", filepath=frames[0],
                             channel=1, frame_start=1)
    for frame in frames[1:]:
        strip.elements.append(os.path.basename(frame))

    # There is no window when Blender runs as a module, so the scene to render
    # has to come from a context override rather than window.scene.
    with bpy.context.temp_override(scene=video):
        bpy.ops.render.render(animation=True)
    return out_path


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    data = portfolio_module.load(args.portfolio)
    os.makedirs(args.out, exist_ok=True)

    print(f"{data.name}: {portfolio_module.format_money(data.value, data.currency)} "
          f"across {len(data.holdings)} holdings in {len(data.districts)} classes")

    scene, built, camera = build_scene(args, data)
    print(f"city radius {built.radius:.1f}, top {built.top_height:.1f}, "
          f"{len(bpy.data.objects)} objects")

    still_path = os.path.join(args.out, f"{args.name}.png")
    elapsed = render_still(scene, still_path)
    print(f"wrote {still_path} in {elapsed:.1f}s")

    if args.save_blend:
        blend_path = os.path.join(args.out, f"{args.name}.blend")
        bpy.ops.wm.save_as_mainfile(filepath=blend_path)
        print(f"wrote {blend_path}")

    if args.turntable:
        if args.orbit_no_hud:
            city_builder.set_hud_visible(built, False)
        directory = os.path.join(args.out, f"{args.name}_orbit")
        print(f"rendering {args.turntable} orbit frames")
        frames = render_turntable(scene, camera, args, directory)
        if not args.no_video:
            try:
                video = encode_video(frames, os.path.join(args.out,
                                                          f"{args.name}_orbit.mp4"),
                                     args.fps)
                print(f"wrote {video}")
            except Exception as exc:                      # noqa: BLE001
                print(f"video encoding failed ({exc}); frames kept in {directory}")


if __name__ == "__main__":
    main()
