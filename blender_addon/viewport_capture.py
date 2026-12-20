"""Fast multi-frame viewport capture -> base64 PNGs (no stray files)."""
import base64
import os
import shutil
import tempfile

import bpy


def _find_view3d_override():
    wm = bpy.context.window_manager
    for window in wm.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                region = next((r for r in area.regions if r.type == "WINDOW"), None)
                if region:
                    return window, area, region
    return None


def _engine_for_preview(scene):
    """Prefer Workbench (fast, always present)."""
    for eng in ("BLENDER_WORKBENCH", "BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            scene.render.engine = eng
            return eng
        except TypeError:
            continue
    return scene.render.engine


def capture_frames(frames, width=640, height=360):
    scene = bpy.context.scene
    r = scene.render
    saved = dict(frame=scene.frame_current, engine=r.engine, rx=r.resolution_x,
                 ry=r.resolution_y, pct=r.resolution_percentage, path=r.filepath,
                 fmt=r.image_settings.file_format)
    tmpdir = tempfile.mkdtemp(prefix="sakuga_")
    images = []
    try:
        _engine_for_preview(scene)
        r.resolution_x, r.resolution_y, r.resolution_percentage = width, height, 100
        r.image_settings.file_format = "PNG"
        ctx = _find_view3d_override()
        for f in frames:
            scene.frame_set(int(f))
            path = os.path.join(tmpdir, f"f{int(f):05d}.png")
            r.filepath = path
            use_view = ctx is not None and scene.camera is None
            if ctx is not None:
                window, area, region = ctx
                with bpy.context.temp_override(window=window, area=area, region=region):
                    bpy.ops.render.opengl(write_still=True, view_context=use_view)
            else:
                bpy.ops.render.opengl(write_still=True, view_context=False)
            if os.path.exists(path):
                with open(path, "rb") as fh:
                    images.append({"frame": int(f), "mime": "image/png",
                                   "data": base64.b64encode(fh.read()).decode("ascii")})
    finally:
        r.engine = saved["engine"]
        r.resolution_x, r.resolution_y = saved["rx"], saved["ry"]
        r.resolution_percentage, r.filepath = saved["pct"], saved["path"]
        r.image_settings.file_format = saved["fmt"]
        scene.frame_set(saved["frame"])
        shutil.rmtree(tmpdir, ignore_errors=True)
    return images
