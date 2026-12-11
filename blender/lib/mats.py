"""Physically based materials (Principled BSDF) for the motorcycle and circuit.

Node trees are deliberately kept to the patterns that Blender's glTF exporter
understands (image -> socket, Normal Map node, Mapping node for tiling,
Coat -> KHR_materials_clearcoat, Transmission -> KHR_materials_transmission,
Emission -> KHR_materials_emissive_strength), so the same materials drive
both the Cycles renders and the real-time web experience.
"""
import os

import bpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TEX = os.path.join(ROOT, "assets", "textures")

_cache = {}


def image(name, non_color=False):
    key = (name, non_color)
    if key in _cache and _cache[key].name in bpy.data.images:
        return _cache[key]
    img = bpy.data.images.load(os.path.join(TEX, name), check_existing=True)
    if non_color:
        img.colorspace_settings.name = "Non-Color"
    _cache[key] = img
    return img


def new(name, color=(0.8, 0.8, 0.8), metallic=0.0, rough=0.5, **kw):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Metallic"].default_value = metallic
    b.inputs["Roughness"].default_value = rough
    socket_map = {
        "coat": "Coat Weight", "coat_rough": "Coat Roughness", "ior": "IOR",
        "transmission": "Transmission Weight", "alpha": "Alpha",
        "spec": "Specular IOR Level", "sheen": "Sheen Weight", "sheen_rough": "Sheen Roughness",
        "aniso": "Anisotropic", "sss": "Subsurface Weight",
    }
    for k, v in kw.items():
        if k in socket_map:
            b.inputs[socket_map[k]].default_value = v
    if "emission" in kw:
        b.inputs["Emission Color"].default_value = (*kw["emission"], 1.0)
        b.inputs["Emission Strength"].default_value = kw.get("emission_strength", 5.0)
    if kw.get("transmission", 0) > 0 or kw.get("alpha", 1) < 1:
        m.surface_render_method = "BLENDED" if kw.get("alpha", 1) < 1 else "DITHERED"
    return m


def _bsdf(m):
    return m.node_tree.nodes.get("Principled BSDF")


def _mapping(m, scale):
    nt = m.node_tree
    key = "Mapping_%s_%s" % scale
    node = nt.nodes.get(key)
    if node:
        return node
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.name = key
    mp.inputs["Scale"].default_value = (scale[0], scale[1], 1)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
    return mp


def tex(m, img_name, socket, scale=(1, 1), non_color=False, alpha_socket=None, interp="Linear"):
    nt = m.node_tree
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = image(img_name, non_color)
    t.interpolation = interp
    if scale != (1, 1):
        nt.links.new(_mapping(m, scale).outputs["Vector"], t.inputs["Vector"])
    b = _bsdf(m)
    if socket == "Normal":
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 1.0
        nt.links.new(t.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
        return nm
    if socket == "Roughness":
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(t.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], b.inputs["Roughness"])
        return t
    nt.links.new(t.outputs["Color"], b.inputs[socket])
    if alpha_socket:
        nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
        m.surface_render_method = "DITHERED"
    return t


# --------------------------------------------------------------------------- library
def library():
    """Create (or fetch) every material used by the bike. Returns dict."""
    L = {}
    # Paint: BMW 'Light White' solid with M Motorsport livery; clearcoat on top.
    L["paint_white"] = new("Paint_LightWhite", (0.80, 0.81, 0.82), 0.0, 0.32, coat=1.0, coat_rough=0.025)
    tex(L["paint_white"], "grime.png", "Roughness", scale=(2, 2), non_color=True)
    L["paint_black"] = new("Paint_BlackStorm", (0.012, 0.013, 0.016), 0.35, 0.38, coat=1.0, coat_rough=0.03)
    L["paint_mblue"] = new("Paint_M_LightBlue", (0.0, 0.24, 0.62), 0.0, 0.3, coat=1.0, coat_rough=0.03)
    L["paint_mred"] = new("Paint_M_Red", (0.70, 0.02, 0.03), 0.0, 0.3, coat=1.0, coat_rough=0.03)

    carbon = new("Carbon_Gloss", (0.03, 0.03, 0.035), 0.0, 0.3, coat=1.0, coat_rough=0.02)
    tex(carbon, "carbon_albedo.png", "Base Color", scale=(18, 18))
    tex(carbon, "carbon_normal.png", "Normal", scale=(18, 18), non_color=True)
    L["carbon"] = carbon
    cm = new("Carbon_Matte", (0.03, 0.03, 0.035), 0.0, 0.5)
    tex(cm, "carbon_albedo.png", "Base Color", scale=(20, 20))
    tex(cm, "carbon_normal.png", "Normal", scale=(20, 20), non_color=True)
    tex(cm, "carbon_rough.png", "Roughness", scale=(20, 20), non_color=True)
    L["carbon_matte"] = cm

    alu = new("Aluminium_Frame", (0.34, 0.35, 0.37), 1.0, 0.46)
    tex(alu, "brushed_normal.png", "Normal", scale=(8, 8), non_color=True)
    L["alu"] = alu
    L["alu_polished"] = new("Aluminium_Polished", (0.86, 0.86, 0.87), 1.0, 0.12)
    L["alu_black"] = new("Anodised_Black", (0.03, 0.03, 0.035), 1.0, 0.32)
    L["alu_blue"] = new("Anodised_M_Blue", (0.02, 0.17, 0.55), 1.0, 0.28)
    L["alu_gold"] = new("Anodised_Gold", (0.70, 0.48, 0.16), 1.0, 0.25)
    L["alu_red"] = new("Anodised_Red", (0.55, 0.03, 0.03), 1.0, 0.3)
    L["titanium"] = new("Titanium", (0.55, 0.53, 0.50), 1.0, 0.28)
    tex(L["titanium"], "brushed_normal.png", "Normal", scale=(4, 12), non_color=True)
    L["titanium_heat"] = new("Titanium_HeatTint", (0.42, 0.33, 0.36), 1.0, 0.3)
    L["steel"] = new("Steel_Disc", (0.58, 0.58, 0.60), 1.0, 0.26)
    tex(L["steel"], "brushed_normal.png", "Normal", scale=(10, 10), non_color=True)
    L["chrome"] = new("Chrome", (0.9, 0.9, 0.92), 1.0, 0.05)
    L["steel_dark"] = new("Steel_Dark", (0.12, 0.12, 0.13), 1.0, 0.4)
    L["fork_dlc"] = new("Fork_DLC", (0.08, 0.08, 0.085), 1.0, 0.14)
    L["gold_chain"] = new("Chain_Gold", (0.66, 0.50, 0.22), 1.0, 0.32)

    tire = new("Rubber_Tyre", (0.022, 0.022, 0.024), 0.0, 0.86)
    tex(tire, "tire_normal.png", "Normal", non_color=True)
    tex(tire, "tire_rough.png", "Roughness", non_color=True)
    L["tire"] = tire
    sw = new("Rubber_Sidewall", (0.025, 0.025, 0.027), 0.0, 0.72)
    tex(sw, "tire_sidewall_albedo.png", "Base Color")
    tex(sw, "tire_sidewall_normal.png", "Normal", non_color=True)
    L["sidewall"] = sw
    L["rubber"] = new("Rubber_Hose", (0.018, 0.018, 0.02), 0.0, 0.62)
    L["plastic_black"] = new("Plastic_Black_Textured", (0.022, 0.022, 0.024), 0.0, 0.58)
    L["plastic_gloss"] = new("Plastic_Black_Gloss", (0.015, 0.015, 0.017), 0.0, 0.18)
    L["engine"] = new("Engine_Casting_Black", (0.035, 0.035, 0.038), 0.55, 0.48)
    tex(L["engine"], "grime.png", "Roughness", scale=(3, 3), non_color=True)
    L["engine_grey"] = new("Engine_Casting_Grey", (0.22, 0.22, 0.23), 0.8, 0.45)
    L["seat"] = new("Seat_Alcantara", (0.03, 0.03, 0.033), 0.0, 0.92, sheen=0.6, sheen_rough=0.4)
    L["glass"] = new("Lens_Glass", (1, 1, 1), 0.0, 0.02, transmission=1.0, ior=1.49)
    L["screen"] = new("Windscreen_Tinted", (0.55, 0.58, 0.62), 0.0, 0.03, transmission=1.0, ior=1.49)
    L["reflector"] = new("Headlight_Reflector", (0.9, 0.9, 0.92), 1.0, 0.08)
    L["led_white"] = new("LED_White", (1, 1, 1), 0.0, 0.3, emission=(0.92, 0.96, 1.0), emission_strength=25.0)
    L["led_drl"] = new("LED_DRL", (1, 1, 1), 0.0, 0.3, emission=(0.95, 0.97, 1.0), emission_strength=12.0)
    L["led_red"] = new("LED_Red", (0.6, 0.0, 0.0), 0.0, 0.3, emission=(1.0, 0.02, 0.02), emission_strength=6.0)
    L["led_amber"] = new("LED_Amber", (0.5, 0.25, 0.0), 0.0, 0.3, emission=(1.0, 0.45, 0.0), emission_strength=0.0)
    L["lens_red"] = new("Lens_Red", (0.6, 0.02, 0.02), 0.0, 0.05, transmission=0.9, ior=1.49)
    L["radiator"] = new("Radiator_Core", (0.03, 0.03, 0.03), 0.6, 0.55)
    L["mirror"] = new("Mirror_Glass", (0.95, 0.95, 0.95), 1.0, 0.01)
    dash = new("TFT_Screen", (0.01, 0.01, 0.01), 0.0, 0.15, emission=(1, 1, 1), emission_strength=1.6)
    t = tex(dash, "dash_screen.png", "Emission Color")
    dash.node_tree.links.new(t.outputs["Color"], _bsdf(dash).inputs["Base Color"])
    L["dash"] = dash
    L["brake_pad"] = new("Brake_Pad", (0.08, 0.07, 0.06), 0.2, 0.8)
    L["paint_red_spring"] = new("Spring_Red", (0.6, 0.03, 0.02), 0.3, 0.35, coat=0.6)

    # decals (alpha), conformed geometry floating 0.4 mm above the paint
    for key, img in (("decal_roundel", "decal_roundel.png"), ("decal_mstripes", "decal_mstripes.png"),
                     ("decal_mlogo", "decal_mlogo.png")):
        d = new("Decal_" + key, (1, 1, 1), 0.0, 0.3, coat=1.0, coat_rough=0.025)
        tex(d, img, "Base Color", alpha_socket=True)
        L[key] = d
    return L
