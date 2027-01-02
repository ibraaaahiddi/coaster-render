"""Materials for the coaster film (Principled BSDF + procedural micro-bump)."""
import bpy

import c_common as C

S = C.S


def _make(name, color, rough=0.4, metal=0.0, coat=0.0, coat_rough=0.03,
          emission=None, emission_strength=0.0, bump_scale=0.0, bump_strength=0.0,
          sheen=0.0, ior=1.45, spec=0.5, bump_detail=3.0, bump_dist=0.002):
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    out = nt.nodes.get("Material Output")
    col = C.srgb(color) if isinstance(color, str) else color
    bsdf.inputs["Base Color"].default_value = (col[0], col[1], col[2], 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["IOR"].default_value = ior
    try:
        bsdf.inputs["Specular IOR Level"].default_value = spec
    except Exception:  # noqa: BLE001
        pass
    if coat > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = coat_rough
    if sheen > 0.0:
        bsdf.inputs["Sheen Weight"].default_value = sheen
        bsdf.inputs["Sheen Roughness"].default_value = 0.4
    if emission is not None:
        ec = C.srgb(emission) if isinstance(emission, str) else emission
        bsdf.inputs["Emission Color"].default_value = (ec[0], ec[1], ec[2], 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    if bump_strength > 0.0:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = bump_scale
        nz.inputs["Detail"].default_value = bump_detail
        nz.inputs["Roughness"].default_value = 0.55
        bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump_strength
        bp.inputs["Distance"].default_value = bump_dist
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        nt.links.new(nz.outputs[0], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    S["mats"][name] = m
    return m


def build_materials():
    M = S["mats"]
    # --- track ---
    M["rail"] = _make("rail_vermilion", "#e63312", rough=0.15, coat=1.0, coat_rough=0.025,
                      bump_scale=16.0, bump_strength=0.025)
    M["spine"] = _make("track_cream", "#f2e6d0", rough=0.40, coat=0.35, coat_rough=0.12,
                       bump_scale=22.0, bump_strength=0.04)
    M["teal"] = _make("support_teal", "#0f5e6b", rough=0.32, metal=0.30, coat=0.35, coat_rough=0.1)
    # --- car ---
    M["cobalt"] = _make("car_cobalt", "#0f3fd8", rough=0.12, coat=1.0, coat_rough=0.02,
                        bump_scale=30.0, bump_strength=0.015)
    M["cream"] = _make("car_cream", "#f4e8d2", rough=0.16, coat=0.85, coat_rough=0.04)
    M["graphite"] = _make("graphite", "#353b46", rough=0.38, metal=0.45, coat=0.2, coat_rough=0.12)
    M["gunmetal"] = _make("gunmetal", "#6b7484", rough=0.36, metal=0.38, coat=0.2, coat_rough=0.10,
                          bump_scale=40.0, bump_strength=0.012)
    M["alloy"] = _make("alloy", "#b3bbc7", rough=0.30, metal=0.85, coat=0.2, coat_rough=0.08)
    M["leather"] = _make("seat_leather", "#2c323d", rough=0.46, coat=0.18, coat_rough=0.28,
                         bump_scale=85.0, bump_strength=0.14, bump_detail=2.0)
    M["seat_cream"] = _make("seat_cream", "#e8dcc4", rough=0.52, sheen=0.2,
                            bump_scale=85.0, bump_strength=0.10, bump_detail=2.0)
    M["steel"] = _make("steel", "#c9cdd3", rough=0.20, metal=1.0)
    M["hub_steel"] = _make("hub_steel", "#e2e6ea", rough=0.15, metal=1.0)
    M["rubber"] = _make("rubber", "#101114", rough=0.72)
    # --- wheels (polyurethane) ---
    M["wheel_road"] = _make("wheel_road_cream", "#f1dfbe", rough=0.24, coat=0.45, coat_rough=0.06,
                            bump_scale=40.0, bump_strength=0.02)
    M["wheel_guide"] = _make("wheel_guide_cobalt", "#1246d8", rough=0.22, coat=0.5, coat_rough=0.05)
    M["wheel_upstop"] = _make("wheel_upstop_yellow", "#ffd21a", rough=0.22, coat=0.5, coat_rough=0.05,
                              emission="#ffc81a", emission_strength=0.10)
    # --- environment ---
    M["water"] = _make_water("water_lagoon")
    M["island"] = _make("island", "#215c56", rough=0.92,
                        bump_scale=0.04, bump_strength=0.6, bump_dist=4.0)
    M["sun"] = _make("sun_disc", "#000000", emission=(1.0, 0.72, 0.42), emission_strength=140.0)
    return M


def _make_water(name):
    """Glossy lagoon: deep teal base, fine ripples + broad swell chained bump, crisp sky reflection."""
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    col = C.srgb("#08566f")
    bsdf.inputs["Base Color"].default_value = (col[0], col[1], col[2], 1.0)
    bsdf.inputs["Roughness"].default_value = 0.035
    bsdf.inputs["IOR"].default_value = 1.333
    bsdf.inputs["Metallic"].default_value = 0.0
    try:
        bsdf.inputs["Specular IOR Level"].default_value = 0.62
        bsdf.inputs["Coat Weight"].default_value = 0.0
    except Exception:  # noqa: BLE001
        pass
    tc = nt.nodes.new("ShaderNodeTexCoord")
    # broad swell
    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 0.030
    n2.inputs["Detail"].default_value = 2.0
    n2.inputs["Roughness"].default_value = 0.5
    b2 = nt.nodes.new("ShaderNodeBump")
    b2.inputs["Strength"].default_value = 0.30
    b2.inputs["Distance"].default_value = 1.8
    # fine ripples
    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 0.55
    n1.inputs["Detail"].default_value = 4.0
    n1.inputs["Roughness"].default_value = 0.55
    b1 = nt.nodes.new("ShaderNodeBump")
    b1.inputs["Strength"].default_value = 0.34
    b1.inputs["Distance"].default_value = 0.32
    nt.links.new(tc.outputs["Object"], n2.inputs["Vector"])
    nt.links.new(tc.outputs["Object"], n1.inputs["Vector"])
    nt.links.new(n2.outputs[0], b2.inputs["Height"])
    nt.links.new(n1.outputs[0], b1.inputs["Height"])
    nt.links.new(b2.outputs["Normal"], b1.inputs["Normal"])
    nt.links.new(b1.outputs["Normal"], bsdf.inputs["Normal"])
    S["mats"][name] = m
    return m
