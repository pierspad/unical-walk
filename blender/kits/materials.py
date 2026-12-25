"""Generate seamless PBR image textures (albedo, roughness, normal) with numpy
and register glTF/Unity/Web-compatible Principled BSDF materials in Blender.

Real image textures ensure 100% fidelity across Blender, Three.js, Unity (glTFast),
Godot, and Unreal without losing procedural nodes during glTF export.
"""
from __future__ import annotations

import pathlib
import numpy as np
from PIL import Image
import bpy

TEX_SIZE = 512


def _tileable_noise(rng: np.random.Generator, size: int, octaves: int = 4, base_freq: int = 4) -> np.ndarray:
    """Fast seamless periodic value noise using FFT/bilinear upsampling."""
    acc = np.zeros((size, size), dtype=np.float32)
    amp = 1.0
    total = 0.0
    for o in range(octaves):
        freq = min(size, base_freq * (2 ** o))
        grid = rng.random((freq, freq), dtype=np.float32)
        # Tileable bilinear upscale via PIL? Wrap manually for exact seamless borders.
        ys = (np.arange(size, dtype=np.float32) * freq) / size
        xs = (np.arange(size, dtype=np.float32) * freq) / size
        y0 = np.floor(ys).astype(np.int32) % freq
        x0 = np.floor(xs).astype(np.int32) % freq
        y1 = (y0 + 1) % freq
        x1 = (x0 + 1) % freq
        fy = (ys - np.floor(ys))[:, None]
        fx = (xs - np.floor(xs))[None, :]
        # Smoothstep for softer organic patterns
        fy = fy * fy * (3.0 - 2.0 * fy)
        fx = fx * fx * (3.0 - 2.0 * fx)
        v00 = grid[np.ix_(y0, x0)]
        v10 = grid[np.ix_(y0, x1)]
        v01 = grid[np.ix_(y1, x0)]
        v11 = grid[np.ix_(y1, x1)]
        layer = (v00 * (1 - fx) + v10 * fx) * (1 - fy) + (v01 * (1 - fx) + v11 * fx) * fy
        acc += layer * amp
        total += amp
        amp *= 0.5
    return acc / total


def _height_to_normal(height: np.ndarray, strength: float = 2.0) -> np.ndarray:
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * strength
    dz = np.ones_like(height)
    length = np.sqrt(dx * dx + dy * dy + dz * dz) + 1e-8
    nx = (-dx / length) * 0.5 + 0.5
    ny = (dy / length) * 0.5 + 0.5
    nz = (dz / length) * 0.5 + 0.5
    return np.clip(np.stack([nx, ny, nz], axis=-1) * 255.0, 0, 255).astype(np.uint8)


def _save_rgb(path: pathlib.Path, arr: np.ndarray) -> None:
    Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB").save(path, optimize=True)


def _save_gray(path: pathlib.Path, arr01: np.ndarray) -> None:
    Image.fromarray(np.clip(arr01 * 255.0, 0, 255).astype(np.uint8), mode="L").save(path, optimize=True)


def generate_textures(tex_dir: pathlib.Path) -> dict[str, dict[str, pathlib.Path]]:
    tex_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(1337)
    s = TEX_SIZE
    out: dict[str, dict[str, pathlib.Path]] = {}

    def make_set(name: str, albedo: np.ndarray, rough: np.ndarray, height: np.ndarray, strength: float = 2.0, metallic: float | None = None):
        a = tex_dir / f"{name}_albedo.png"
        r = tex_dir / f"{name}_rough.png"
        n = tex_dir / f"{name}_normal.png"
        _save_rgb(a, albedo * 255.0)
        _save_gray(r, rough)
        _save_rgb(n, _height_to_normal(height, strength))
        d = {"albedo": a, "rough": r, "normal": n}
        if metallic is not None:
            d["metallic_val"] = metallic
        out[name] = d

    yy, xx = np.mgrid[0:s, 0:s]

    # 1. Architectural board-formed concrete (Ponte Bucci piers & Cubo slabs)
    n1 = _tileable_noise(rng, s, 5, 4)
    n2 = _tileable_noise(rng, s, 3, 16)
    seam_y = ((yy % (s // 4)) < 2).astype(np.float32)
    seam_x = ((xx % (s // 2)) < 2).astype(np.float32)
    seams = np.clip(seam_y + seam_x * 0.7, 0.0, 1.0)
    conc_h = 0.65 * n1 + 0.35 * n2 - seams * 0.25
    conc_base = np.array([0.69, 0.67, 0.63], dtype=np.float32)
    conc_albedo = conc_base[None, None, :] * (0.86 + 0.24 * n1[:, :, None] - 0.14 * seams[:, :, None])
    conc_rough = np.clip(0.76 + 0.18 * (1.0 - n2) + 0.06 * seams, 0.5, 0.96)
    make_set("concrete", conc_albedo, conc_rough, conc_h, strength=3.0)

    # 2. Dark red-brown anodized cladding / panels (signature UniCal Cubi identity)
    n_c = _tileable_noise(rng, s, 4, 6)
    rib = (np.sin(xx * 2.0 * np.pi / 16.0) * 0.5 + 0.5)
    panel_gap = ((yy % (s // 4)) < 3).astype(np.float32)
    cladding_h = 0.25 * n_c + 0.55 * rib - 0.4 * panel_gap
    cladding_base = np.array([0.36, 0.16, 0.12], dtype=np.float32)
    cladding_albedo = cladding_base[None, None, :] * (0.82 + 0.24 * n_c[:, :, None] + 0.08 * rib[:, :, None] - 0.35 * panel_gap[:, :, None])
    cladding_rough = np.clip(0.42 + 0.22 * (1.0 - n_c), 0.28, 0.72)
    make_set("cubo_cladding", cladding_albedo, cladding_rough, cladding_h, strength=3.2, metallic=0.35)

    # 3. Structural dark weathered steel (Ponte Bucci truss, arches, mullions)
    n_s = _tileable_noise(rng, s, 4, 8)
    steel_base = np.array([0.20, 0.21, 0.23], dtype=np.float32)
    steel_albedo = steel_base[None, None, :] * (0.80 + 0.30 * n_s[:, :, None])
    steel_rough = np.clip(0.36 + 0.24 * (1.0 - n_s), 0.22, 0.65)
    make_set("steel_dark", steel_albedo, steel_rough, n_s, strength=1.6, metallic=0.82)

    # 4. Upper bridge pedestrian stone/concrete paving tiles (subtle architectural joints)
    n_p = _tileable_noise(rng, s, 4, 8)
    tile_sz = s // 6
    grout = (((yy % tile_sz) < 2) | ((xx % tile_sz) < 2)).astype(np.float32)
    checker = (((yy // tile_sz) + (xx // tile_sz)) % 2).astype(np.float32)
    pave_base = np.array([0.70, 0.67, 0.62], dtype=np.float32)
    pave_albedo = pave_base[None, None, :] * (0.90 + 0.12 * n_p[:, :, None] + 0.03 * checker[:, :, None] - 0.11 * grout[:, :, None])
    pave_rough = np.clip(0.70 + 0.18 * (1.0 - n_p) + 0.10 * grout, 0.50, 0.96)
    make_set("paving", pave_albedo, pave_rough, n_p * 0.35 - grout * 0.28, strength=2.4)

    # 5. Asphalt road surface
    n_a1 = _tileable_noise(rng, s, 4, 6)
    n_a2 = _tileable_noise(rng, s, 2, 32)
    asp_base = np.array([0.16, 0.16, 0.17], dtype=np.float32)
    asp_albedo = asp_base[None, None, :] * (0.80 + 0.32 * n_a1[:, :, None] + 0.12 * n_a2[:, :, None])
    asp_rough = np.clip(0.74 + 0.20 * (1.0 - n_a2), 0.55, 0.96)
    make_set("asphalt", asp_albedo, asp_rough, 0.5 * n_a1 + 0.5 * n_a2, strength=2.8)

    # 6. Calabrian Mediterranean hillside grass / dry olive meadow
    n_g1 = _tileable_noise(rng, s, 5, 4)
    n_g2 = _tileable_noise(rng, s, 3, 24)
    grass_green = np.array([0.27, 0.36, 0.19], dtype=np.float32)
    grass_dry = np.array([0.44, 0.41, 0.24], dtype=np.float32)
    mix = np.clip(n_g1 * 1.2 - 0.15, 0.0, 1.0)[:, :, None]
    grass_albedo = grass_green[None, None, :] * (1.0 - mix * 0.45) + grass_dry[None, None, :] * (mix * 0.45)
    grass_albedo *= (0.86 + 0.26 * n_g2[:, :, None])
    grass_rough = np.clip(0.84 + 0.12 * (1.0 - n_g2), 0.72, 0.98)
    make_set("grass", grass_albedo, grass_rough, 0.6 * n_g1 + 0.4 * n_g2, strength=2.4)

    # 7. Warm stucco / travertine plaster for context & landmark facades
    n_w = _tileable_noise(rng, s, 4, 6)
    stucco_base = np.array([0.82, 0.78, 0.70], dtype=np.float32)
    stucco_albedo = stucco_base[None, None, :] * (0.90 + 0.14 * n_w[:, :, None])
    stucco_rough = np.clip(0.78 + 0.14 * (1.0 - n_w), 0.6, 0.95)
    make_set("stucco_warm", stucco_albedo, stucco_rough, n_w, strength=1.8)

    # 8. Terracotta roof tile pattern
    n_t = _tileable_noise(rng, s, 3, 8)
    wave = np.sin(xx * 2.0 * np.pi / 16.0) * 0.5 + 0.5
    row_step = ((yy % 32) / 32.0)
    terra_base = np.array([0.56, 0.28, 0.18], dtype=np.float32)
    terra_albedo = terra_base[None, None, :] * (0.78 + 0.24 * n_t[:, :, None] + 0.14 * wave[:, :, None] - 0.14 * (row_step < 0.1)[:, :, None])
    terra_rough = np.clip(0.68 + 0.22 * (1.0 - n_t), 0.48, 0.94)
    make_set("terracotta", terra_albedo, terra_rough, wave * 0.6 + row_step * 0.3 + n_t * 0.1, strength=4.0)

    # 9. Lush foliage texture
    n_f = _tileable_noise(rng, s, 4, 10)
    foliage_base = np.array([0.19, 0.33, 0.16], dtype=np.float32)
    foliage_albedo = foliage_base[None, None, :] * (0.72 + 0.50 * n_f[:, :, None])
    foliage_rough = np.clip(0.70 + 0.22 * (1.0 - n_f), 0.52, 0.95)
    make_set("foliage", foliage_albedo, foliage_rough, n_f, strength=3.0)

    return out


def _make_pbr_mat(name: str, tex_set: dict[str, pathlib.Path], uv_scale: float = 1.0, metallic: float = 0.0, tint: tuple[float, float, float] | None = None):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # UV mapping (scales well for glTF/Unity when baked on box/planar UVs)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (uv_scale, uv_scale, uv_scale)
    nt.links.new(tex_coord.outputs["UV"], mapping.inputs["Vector"])

    # Albedo
    img_a = bpy.data.images.load(str(tex_set["albedo"]), check_existing=True)
    img_a.colorspace_settings.name = "sRGB"
    tex_a = nt.nodes.new("ShaderNodeTexImage")
    tex_a.image = img_a
    nt.links.new(mapping.outputs["Vector"], tex_a.inputs["Vector"])

    if tint is not None:
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        mix.inputs["B"].default_value = (tint[0], tint[1], tint[2], 1.0)
        nt.links.new(tex_a.outputs["Color"], mix.inputs["A"])
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(tex_a.outputs["Color"], bsdf.inputs["Base Color"])

    # Roughness
    img_r = bpy.data.images.load(str(tex_set["rough"]), check_existing=True)
    img_r.colorspace_settings.name = "Non-Color"
    tex_r = nt.nodes.new("ShaderNodeTexImage")
    tex_r.image = img_r
    nt.links.new(mapping.outputs["Vector"], tex_r.inputs["Vector"])
    nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])

    # Normal
    img_n = bpy.data.images.load(str(tex_set["normal"]), check_existing=True)
    img_n.colorspace_settings.name = "Non-Color"
    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.image = img_n
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 0.75
    nt.links.new(mapping.outputs["Vector"], tex_n.inputs["Vector"])
    nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = float(tex_set.get("metallic_val", metallic))
    return mat


def _make_simple_mat(name: str, color: tuple[float, float, float], roughness: float = 0.4, metallic: float = 0.0, alpha: float = 1.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (color[0], color[1], color[2], 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if alpha < 1.0:
        bsdf.inputs["Alpha"].default_value = alpha
        mat.blend_method = "BLEND" if hasattr(mat, "blend_method") else "OPAQUE"
    return mat


def build_material_library(tex_dir: pathlib.Path) -> dict[str, bpy.types.Material]:
    sets = generate_textures(tex_dir)
    mats = {
        "concrete": _make_pbr_mat("Mat_Concrete", sets["concrete"]),
        "concrete_dark": _make_pbr_mat("Mat_ConcreteDark", sets["concrete"], tint=(0.68, 0.67, 0.65)),
        "cubo_cladding": _make_pbr_mat("Mat_CuboCladding", sets["cubo_cladding"]),
        "steel_dark": _make_pbr_mat("Mat_SteelDark", sets["steel_dark"]),
        "paving": _make_pbr_mat("Mat_Paving", sets["paving"]),
        "asphalt": _make_pbr_mat("Mat_Asphalt", sets["asphalt"]),
        "grass": _make_pbr_mat("Mat_Grass", sets["grass"]),
        "grass_park": _make_pbr_mat("Mat_GrassPark", sets["grass"], tint=(0.82, 0.98, 0.78)),
        "stucco_warm": _make_pbr_mat("Mat_StuccoWarm", sets["stucco_warm"]),
        "stucco_ochre": _make_pbr_mat("Mat_StuccoOchre", sets["stucco_warm"], tint=(0.95, 0.80, 0.62)),
        "stucco_stone": _make_pbr_mat("Mat_StuccoStone", sets["stucco_warm"], tint=(0.82, 0.83, 0.84)),
        "stucco_sand": _make_pbr_mat("Mat_StuccoSand", sets["stucco_warm"], tint=(0.88, 0.78, 0.68)),
        "terracotta": _make_pbr_mat("Mat_Terracotta", sets["terracotta"]),
        "foliage_oak": _make_pbr_mat("Mat_FoliageOak", sets["foliage"], tint=(0.92, 1.0, 0.85)),
        "foliage_pine": _make_pbr_mat("Mat_FoliagePine", sets["foliage"], tint=(0.72, 0.92, 0.74)),
        "foliage_cypress": _make_pbr_mat("Mat_FoliageCypress", sets["foliage"], tint=(0.56, 0.78, 0.56)),
        "glass": _make_simple_mat("Mat_Glass", (0.14, 0.24, 0.34), roughness=0.08, metallic=0.85),
        "glass_rail": _make_simple_mat("Mat_GlassRail", (0.58, 0.74, 0.84), roughness=0.12, metallic=0.2, alpha=0.38),
        "roof_membrane": _make_simple_mat("Mat_RoofMembrane", (0.30, 0.31, 0.32), roughness=0.86, metallic=0.0),
        "bark": _make_simple_mat("Mat_Bark", (0.24, 0.17, 0.12), roughness=0.92, metallic=0.0),
        "water": _make_simple_mat("Mat_Water", (0.11, 0.32, 0.42), roughness=0.08, metallic=0.1),
        "luminaire": _make_simple_mat("Mat_Luminaire", (0.98, 0.92, 0.78), roughness=0.2, metallic=0.0),
        "wood_bench": _make_simple_mat("Mat_WoodBench", (0.42, 0.27, 0.15), roughness=0.68, metallic=0.0),
        "curb": _make_simple_mat("Mat_Curb", (0.74, 0.72, 0.68), roughness=0.82, metallic=0.0),
    }
    return mats


def apply_box_uv(obj: bpy.types.Object, scale: float = 0.2) -> None:
    """Fast deterministic world-scale triplanar box UV projection for any mesh."""
    mesh = obj.data
    if not mesh.polygons:
        return
    uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
    verts = mesh.vertices
    for poly in mesh.polygons:
        n = poly.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for li in poly.loop_indices:
            v = verts[mesh.loops[li].vertex_index].co
            if az >= ax and az >= ay:
                uv_layer.data[li].uv = (v.x * scale, v.y * scale)
            elif ax >= ay:
                uv_layer.data[li].uv = (v.y * scale, v.z * scale)
            else:
                uv_layer.data[li].uv = (v.x * scale, v.z * scale)
