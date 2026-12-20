"""Deterministic anime production helpers (Blender 4.x / 5.x, with fallbacks).

Every helper returns a JSON-serialisable dict. Run on the main thread only.
"""
import math

import bpy
from mathutils import Vector

COL_CAMERAS, COL_LIGHTS, COL_VFX = "Sakuga_Cameras", "Sakuga_Lights", "Sakuga_VFX"

PUBLIC_HELPERS = {
    "setup_anime_scene", "apply_cel_shader", "add_line_art", "set_stepped_on_twos",
    "setup_anime_camera", "add_dramatic_lighting",
}


# ------------------------------------------------------------------ utils
def _obj(name):
    o = bpy.data.objects.get(name)
    if o is None:
        names = ", ".join(sorted(bpy.data.objects.keys())[:30]) or "(none)"
        raise ValueError(f"Object '{name}' not found. Existing objects: {names}")
    return o


def ensure_collection(name):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    elif name not in bpy.context.scene.collection.children and col.name not in [
            c.name for c in bpy.context.scene.collection.children_recursive]:
        bpy.context.scene.collection.children.link(col)
    return col


def _link_only(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def _set_engine(scene):
    for eng in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "BLENDER_WORKBENCH"):
        try:
            scene.render.engine = eng
            return eng
        except TypeError:
            continue
    return scene.render.engine


def _enable_nodes(mat):
    # Deprecated in 5.x (always on); harmless to attempt.
    try:
        mat.use_nodes = True
    except Exception:
        pass


# ------------------------------------------------------------------ scene
def setup_anime_scene(fps=24, resolution=(1280, 720)):
    scene = bpy.context.scene
    scene.render.fps = int(fps)
    scene.render.fps_base = 1.0
    scene.render.resolution_x, scene.render.resolution_y = int(resolution[0]), int(resolution[1])
    scene.render.resolution_percentage = 100
    engine = _set_engine(scene)
    for n in (COL_CAMERAS, COL_LIGHTS, COL_VFX):
        ensure_collection(n)
    # Flat, punchy anime look: Standard view transform, no filmic desaturation.
    for name in ("Standard",):
        try:
            scene.view_settings.view_transform = name
        except TypeError:
            pass
    try:
        scene.view_settings.look = "None"
    except TypeError:
        pass
    return {"fps": scene.render.fps, "resolution": [scene.render.resolution_x, scene.render.resolution_y],
            "engine": engine, "collections": [COL_CAMERAS, COL_LIGHTS, COL_VFX]}


# ------------------------------------------------------------------ shader
def apply_cel_shader(obj_name, base_color=(0.8, 0.85, 0.9, 1.0),
                     shadow_color=(0.15, 0.18, 0.28, 1.0), rim_strength=0.4):
    obj = _obj(obj_name)
    if not hasattr(obj.data, "materials"):
        raise ValueError(f"'{obj_name}' ({obj.type}) cannot hold materials.")
    mat = bpy.data.materials.new(f"Sakuga_Cel_{obj_name}")
    _enable_nodes(mat)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    diffuse = nt.nodes.new("ShaderNodeBsdfDiffuse")
    s2rgb = nt.nodes.new("ShaderNodeShaderToRGB")  # EEVEE only
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    mix = nt.nodes.new("ShaderNodeMixRGB")
    emission = nt.nodes.new("ShaderNodeEmission")
    lw = nt.nodes.new("ShaderNodeLayerWeight")
    rim = nt.nodes.new("ShaderNodeMixRGB")
    bw = nt.nodes.new("ShaderNodeRGBToBW")

    diffuse.inputs["Color"].default_value = (1, 1, 1, 1)
    nt.links.new(diffuse.outputs["BSDF"], s2rgb.inputs["Shader"])
    nt.links.new(s2rgb.outputs["Color"], bw.inputs["Color"])
    nt.links.new(bw.outputs["Val"], ramp.inputs["Fac"])
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp.color_ramp.elements[1].position = 0.35
    ramp.color_ramp.elements[1].color = (1, 1, 1, 1)
    # Lerp shadow->base by ramp
    mix.blend_type = "MIX"
    mix.inputs["Color1"].default_value = tuple(shadow_color)
    mix.inputs["Color2"].default_value = tuple(base_color)
    nt.links.new(ramp.outputs["Color"], mix.inputs["Fac"])
    # Rim light
    lw.inputs["Blend"].default_value = 0.35
    rim.blend_type = "ADD"
    rim.inputs["Fac"].default_value = float(rim_strength)
    rim.inputs["Color2"].default_value = (1, 1, 1, 1)
    # Constant-step the facing term to keep a hard rim edge.
    rimramp = nt.nodes.new("ShaderNodeValToRGB")
    rimramp.color_ramp.interpolation = "CONSTANT"
    rimramp.color_ramp.elements[0].position = 0.0
    rimramp.color_ramp.elements[1].position = 0.6
    nt.links.new(lw.outputs["Facing"], rimramp.inputs["Fac"])
    nt.links.new(mix.outputs["Color"], rim.inputs["Color1"])
    nt.links.new(rimramp.outputs["Color"], rim.inputs["Color2"])
    nt.links.new(rim.outputs["Color"], emission.inputs["Color"])
    nt.links.new(emission.outputs["Emission"], out.inputs["Surface"])

    obj.data.materials.clear()
    obj.data.materials.append(mat)
    return {"object": obj_name, "material": mat.name, "engine": bpy.context.scene.render.engine,
            "note": "Shader to RGB requires EEVEE; Cycles/Workbench show it black."}


# ------------------------------------------------------------------ line art
def add_line_art(target_obj_name, thickness=0.015, color=(0.02, 0.02, 0.03, 1.0)):
    target = _obj(target_obj_name)
    col = ensure_collection(COL_VFX)
    name = f"Sakuga_LineArt_{target_obj_name}"
    mat = bpy.data.materials.get("Sakuga_LineMat") or bpy.data.materials.new("Sakuga_LineMat")
    if not mat.is_grease_pencil:
        bpy.data.materials.create_gpencil_data(mat)
    mat.grease_pencil.color = tuple(color)

    # Blender 4.3+/5.x: GreasePencil v3 type 'GREASEPENCIL'; older: 'GPENCIL'.
    gp_data = None
    if hasattr(bpy.data, "grease_pencils_v3"):
        gp_data = bpy.data.grease_pencils_v3.new(name)
        mod_type = "LINEART"
    else:
        gp_data = bpy.data.grease_pencils.new(name)
        mod_type = "GP_LINEART"
    gp_obj = bpy.data.objects.new(name, gp_data)
    col.objects.link(gp_obj)
    gp_data.materials.append(mat)
    try:
        if hasattr(gp_data, "layers") and len(gp_data.layers) == 0:
            gp_data.layers.new("Lines")
    except Exception:
        pass
    mod = gp_obj.grease_pencil_modifiers.new("LineArt", mod_type) if hasattr(
        gp_obj, "grease_pencil_modifiers") else gp_obj.modifiers.new("LineArt", mod_type)
    mod.source_type = "OBJECT"
    mod.source_object = target
    for attr, val in (("target_layer", gp_data.layers[0].name if len(gp_data.layers) else ""),
                      ("target_material", mat)):
        try:
            setattr(mod, attr, val)
        except Exception:
            pass
    try:
        mod.thickness = max(1, int(round(thickness * 1000)))  # GP thickness is in px-ish units
    except Exception:
        pass
    for attr, val in (("use_contour", True), ("use_crease", True), ("use_material", True)):
        if hasattr(mod, attr):
            setattr(mod, attr, val)
    return {"line_art_object": gp_obj.name, "target": target_obj_name, "collection": col.name}


# ------------------------------------------------------------------ motion
def _fcurves(action):
    """Blender 5.x layered actions or legacy actions."""
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    curves = []
    for layer in getattr(action, "layers", []):
        for strip in layer.strips:
            for bag in strip.channelbags:
                curves.extend(bag.fcurves)
    return curves


def set_stepped_on_twos(obj_name, step=2):
    obj = _obj(obj_name)
    ad = obj.animation_data
    if not ad or not ad.action:
        raise ValueError(f"'{obj_name}' has no animation. Insert keyframes first (obj.keyframe_insert).")
    step = max(1, int(step))
    n = 0
    for fc in _fcurves(ad.action):
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"
            n += 1
        if step > 1:
            # Quantize key times to multiples of `step` so poses hold for `step` frames.
            for kp in fc.keyframe_points:
                f = round((kp.co.x - 1) / step) * step + 1
                dx = f - kp.co.x
                kp.co.x = f
                kp.handle_left.x += dx
                kp.handle_right.x += dx
        fc.update()
    return {"object": obj_name, "step": step, "keyframes_set": n}


# ------------------------------------------------------------------ camera
def _key(obj, path, frame, value):
    setattr(obj, path, value)
    obj.keyframe_insert(data_path=path, frame=frame)


def setup_anime_camera(style="push_in", start_frame=1, end_frame=24, target_obj_name=None):
    valid = ("dutch_angle", "dolly_zoom", "whip_pan", "push_in")
    if style not in valid:
        raise ValueError(f"Unknown style '{style}'. Use one of {valid}.")
    scene = bpy.context.scene
    col = ensure_collection(COL_CAMERAS)
    cam_data = bpy.data.cameras.new(f"Sakuga_Cam_{style}")
    cam = bpy.data.objects.new(f"Sakuga_Cam_{style}", cam_data)
    col.objects.link(cam)
    target = _obj(target_obj_name) if target_obj_name else None
    center = Vector(target.matrix_world.translation) if target else Vector((0, 0, 1))
    s, e = int(start_frame), int(end_frame)

    cam.location = center + Vector((0, -7, 0.5))
    cam.rotation_euler = (math.radians(90), 0, 0)
    if target:
        tc = cam.constraints.new("TRACK_TO")
        tc.target = target
        tc.track_axis, tc.up_axis = "TRACK_NEGATIVE_Z", "UP_Y"

    if style == "push_in":
        _key(cam, "location", s, center + Vector((0, -8, 0.5)))
        _key(cam, "location", e, center + Vector((0, -3.5, 0.3)))
    elif style == "dutch_angle":
        cam.rotation_euler = (math.radians(90), math.radians(-12), 0)
        _key(cam, "location", s, center + Vector((-1.0, -6, 0.4)))
        _key(cam, "location", e, center + Vector((1.0, -5.5, 0.4)))
        if not target:
            _key(cam, "rotation_euler", s, (math.radians(90), math.radians(-12), 0))
            _key(cam, "rotation_euler", e, (math.radians(90), math.radians(-18), 0))
    elif style == "dolly_zoom":
        d0, d1 = 9.0, 3.5
        _key(cam, "location", s, center + Vector((0, -d0, 0.5)))
        _key(cam, "location", e, center + Vector((0, -d1, 0.5)))
        # Keep subject size constant: focal length proportional to distance.
        cam_data.lens = 35.0
        cam_data.keyframe_insert("lens", frame=s)
        cam_data.lens = 35.0 * d1 / d0
        cam_data.keyframe_insert("lens", frame=e)
    elif style == "whip_pan":
        mid = (s + e) // 2
        _key(cam, "rotation_euler", s, (math.radians(90), 0, math.radians(-25)))
        _key(cam, "rotation_euler", max(s + 1, mid - 2), (math.radians(90), 0, math.radians(-25)))
        _key(cam, "rotation_euler", min(e - 1, mid + 1), (math.radians(90), 0, math.radians(25)))
        _key(cam, "rotation_euler", e, (math.radians(90), 0, math.radians(25)))
        ad = cam.animation_data
        for fc in _fcurves(ad.action):
            if fc.data_path == "rotation_euler" and len(fc.keyframe_points) >= 3:
                for kp in fc.keyframe_points:
                    kp.interpolation = "EXPO"
    scene.camera = cam
    scene.frame_start, scene.frame_end = s, max(e, scene.frame_end)
    return {"camera": cam.name, "style": style, "frames": [s, e],
            "target": target_obj_name, "collection": col.name}


# ------------------------------------------------------------------ lighting
_PRESETS = {
    "shonen_rim": [("SUN", "key", (3, -4, 6), (1.0, 0.95, 0.9), 3.0),
                   ("SUN", "rim", (-4, 5, 3), (0.5, 0.75, 1.0), 6.0)],
    "sunset_golden": [("SUN", "sun", (6, -3, 2), (1.0, 0.62, 0.3), 4.5),
                      ("AREA", "fill", (-4, -3, 3), (0.5, 0.45, 0.8), 150.0)],
    "cyber_night": [("AREA", "magenta", (-4, -3, 3), (1.0, 0.1, 0.7), 400.0),
                    ("AREA", "cyan", (4, 3, 3), (0.1, 0.9, 1.0), 400.0)],
    "ghibli_day": [("SUN", "sun", (4, -2, 8), (1.0, 0.98, 0.88), 3.5),
                   ("AREA", "sky", (0, 0, 7), (0.7, 0.85, 1.0), 200.0)],
}


def add_dramatic_lighting(preset="shonen_rim"):
    if preset not in _PRESETS:
        raise ValueError(f"Unknown preset '{preset}'. Use one of {sorted(_PRESETS)}.")
    col = ensure_collection(COL_LIGHTS)
    made = []
    for ltype, tag, loc, rgb, energy in _PRESETS[preset]:
        data = bpy.data.lights.new(f"Sakuga_{preset}_{tag}", ltype)
        data.color, data.energy = rgb, energy
        obj = bpy.data.objects.new(data.name, data)
        obj.location = loc
        direction = Vector((0, 0, 1)) - Vector(loc)
        obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        col.objects.link(obj)
        made.append(obj.name)
    world = bpy.context.scene.world
    if world is not None:
        bg = {"cyber_night": (0.01, 0.01, 0.04), "sunset_golden": (0.25, 0.12, 0.1),
              "ghibli_day": (0.45, 0.65, 0.95), "shonen_rim": (0.03, 0.03, 0.05)}[preset]
        try:
            _enable_nodes(world)
            node = world.node_tree.nodes.get("Background")
            if node:
                node.inputs["Color"].default_value = (*bg, 1)
        except Exception:
            pass
    return {"preset": preset, "lights": made, "collection": col.name}
