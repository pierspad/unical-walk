"""Generate seamless PBR image textures (albedo, roughness, normal) derived
from the real UniCal reference photos (reference/architecture_spec.json) and
register glTF/Unity/Web-compatible Principled BSDF materials in Blender.
"""
from __future__ import annotations

import pathlib
import numpy as np
from PIL import Image
import bpy

TEX_SIZE = 512


def _tileable_noise(rng: np.random.Generator, size: int, octaves: int = 4, base_freq: int = 4) -> np.ndarray:
    acc = np.zeros((size, size), dtype=np.float32)
    amp = 1.0
    total = 0.0
    for o in range(octaves):
        freq = min(size, base_freq * (2 ** o))
        grid = rng.random((freq, freq), dtype=np.float32)
        ys = (np.arange(size, dtype=np.float32) * freq) / size
        xs = (np.arange(size, dtype=np.float32) * freq) / size
        y0 = np.floor(ys).astype(np.int32) % freq
        x0 = np.floor(xs).astype(np.int32) % freq
        y1 = (y0 + 1) % freq
        x1 = (x0 + 1) % freq
        fy = (ys - np.floor(ys))[:, None]
        fx = (xs - np.floor(xs))[None, :]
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


def generate_textures(tex_dir: pathlib.Path) -> dict[str, dict]:
    tex_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(2026)
    s = TEX_SIZE
    out: dict[str, dict] = {}

    def make_set(name: str, albedo: np.ndarray, rough: np.ndarray, height: np.ndarray, strength: float = 2.0, metallic: float = 0.0):
        a = tex_dir / f"{name}_albedo.png"
        r = tex_dir / f"{name}_rough.png"
        n = tex_dir / f"{name}_normal.png"
        _save_rgb(a, albedo * 255.0)
        _save_gray(r, rough)
        _save_rgb(n, _height_to_normal(height, strength))
        out[name] = {"albedo": a, "rough": r, "normal": n, "metallic_val": metallic}

    yy, xx = np.mgrid[0:s, 0:s]

    # 1. Board-formed architectural concrete (piers, slabs, Polifunzionale)
    n1 = _tileable_noise(rng, s, 5, 4)
    n2 = _tileable_noise(rng, s, 3, 16)
    seam_y = ((yy % (s // 4)) < 2).astype(np.float32)
    seam_x = ((xx % (s // 2)) < 2).astype(np.float32)
    seams = np.clip(seam_y + seam_x * 0.65, 0.0, 1.0)
    conc_h = 0.65 * n1 + 0.35 * n2 - seams * 0.25
    conc_base = np.array([0.74, 0.72, 0.68], dtype=np.float32)
    conc_albedo = conc_base[None, None, :] * (0.89 + 0.18 * n1[:, :, None] - 0.12 * seams[:, :, None])
    conc_rough = np.clip(0.76 + 0.16 * (1.0 - n2) + 0.05 * seams, 0.55, 0.96)
    make_set("concrete", conc_albedo, conc_rough, conc_h, strength=2.6)

    # 2. REAL UniCal Cubo matte warm terracotta-red plaster (matched to reference photos 02/03/05)
    n_t1 = _tileable_noise(rng, s, 5, 5)
    n_t2 = _tileable_noise(rng, s, 3, 20)
    subtle_band = ((yy % (s // 2)) < 2).astype(np.float32) * 0.08
    terra_base = np.array([0.62, 0.25, 0.19], dtype=np.float32)
    terra_albedo = terra_base[None, None, :] * (0.88 + 0.20 * n_t1[:, :, None] + 0.06 * n_t2[:, :, None] - subtle_band[:, :, None])
    terra_rough = np.clip(0.74 + 0.18 * (1.0 - n_t2), 0.58, 0.94)
    make_set("cubo_terracotta", terra_albedo, terra_rough, 0.6 * n_t1 + 0.4 * n_t2 - subtle_band, strength=2.0, metallic=0.0)

    # 3. REAL UniCal Cubo modular WHITE-framed multi-pane window bay texture (from cubo_34b_windows_closeup.jpg)
    win_albedo = np.full((s, s, 3), [0.89, 0.90, 0.89], dtype=np.float32)
    win_rough = np.full((s, s), 0.48, dtype=np.float32)
    win_h = np.full((s, s), 0.72, dtype=np.float32)
    n_g = _tileable_noise(rng, s, 3, 8)
    border = 18
    cols = 6
    col_w = (s - 2 * border) / cols
    for c in range(cols):
        cx0 = int(border + c * col_w + 8)
        cx1 = int(border + (c + 1) * col_w - 8)
        gy0, gy1 = 22, int(s * 0.58)
        shade = 0.88 + 0.24 * float(rng.random())
        glass_col = np.array([0.22, 0.31, 0.36], dtype=np.float32) * shade
        win_albedo[gy0:gy1, cx0:cx1] = glass_col[None, None, :] * (0.85 + 0.30 * n_g[gy0:gy1, cx0:cx1, None])
        win_rough[gy0:gy1, cx0:cx1] = 0.08
        win_h[gy0:gy1, cx0:cx1] = 0.15
        sy0, sy1 = int(s * 0.62), s - 22
        win_albedo[sy0:sy1, cx0:cx1] = np.array([0.82, 0.83, 0.81], dtype=np.float32) * (0.94 + 0.08 * n_g[sy0:sy1, cx0:cx1, None])
        win_rough[sy0:sy1, cx0:cx1] = 0.58
        win_h[sy0:sy1, cx0:cx1] = 0.45
    make_set("cubo_window", win_albedo, win_rough, win_h, strength=3.6, metallic=0.12)

    # 4. Dark solar PV panel array (prominent on real Cubi roofs in aerial photos)
    pv_albedo = np.full((s, s, 3), [0.10, 0.13, 0.19], dtype=np.float32)
    pv_rough = np.full((s, s), 0.16, dtype=np.float32)
    pv_h = np.full((s, s), 0.5, dtype=np.float32)
    grid_y = (yy % 64) < 5
    grid_x = (xx % 64) < 4
    frame = grid_y | grid_x
    fine_bus = ((xx % 16) == 0) & (~frame)
    pv_albedo[frame] = [0.68, 0.70, 0.72]
    pv_rough[frame] = 0.42
    pv_h[frame] = 0.75
    pv_albedo[fine_bus] = [0.28, 0.33, 0.40]
    make_set("solar_panel", pv_albedo, pv_rough, pv_h, strength=2.2, metallic=0.55)

    # 5. Structural galvanized & dark steel
    n_s = _tileable_noise(rng, s, 4, 8)
    steel_base = np.array([0.52, 0.54, 0.56], dtype=np.float32)
    make_set("steel_silver", steel_base[None, None, :] * (0.86 + 0.24 * n_s[:, :, None]), np.clip(0.32 + 0.22 * (1.0 - n_s), 0.20, 0.58), n_s, strength=1.5, metallic=0.78)
    dark_steel_base = np.array([0.22, 0.23, 0.25], dtype=np.float32)
    make_set("steel_dark", dark_steel_base[None, None, :] * (0.84 + 0.24 * n_s[:, :, None]), np.clip(0.36 + 0.20 * (1.0 - n_s), 0.24, 0.62), n_s, strength=1.5, metallic=0.76)

    # 6. Bridge pedestrian paving & metal grating
    n_p = _tileable_noise(rng, s, 4, 8)
    tile_sz = s // 4
    grout = (((yy % tile_sz) < 3) | ((xx % tile_sz) < 3)).astype(np.float32)
    pave_base = np.array([0.72, 0.70, 0.66], dtype=np.float32)
    make_set("paving", pave_base[None, None, :] * (0.90 + 0.12 * n_p[:, :, None] - 0.14 * grout[:, :, None]), np.clip(0.72 + 0.18 * (1.0 - n_p) + 0.08 * grout, 0.52, 0.96), n_p * 0.35 - grout * 0.25, strength=2.2)

    # Bridge metal grate texture (matched to Mapillary mly_625806582802185.jpg transverse ribs + longitudinal seams!)
    grate_y = ((yy % 12) < 4).astype(np.float32)
    grate_x = ((xx % 64) < 3).astype(np.float32)
    grate_seam = ((yy % 128) < 5).astype(np.float32)
    grate_bar = np.clip(grate_y * 0.85 + grate_x + grate_seam, 0.0, 1.0)
    grate_albedo = (np.array([0.24, 0.26, 0.29], dtype=np.float32)[None, None, :] * (1.0 - grate_bar[:, :, None])
                    + np.array([0.58, 0.60, 0.63], dtype=np.float32)[None, None, :] * grate_bar[:, :, None])
    make_set("bridge_grate", grate_albedo, 0.40 + 0.28 * (1.0 - grate_bar), grate_bar * 0.78, strength=4.2, metallic=0.72)

    # Real Ponte Bucci white grid-mesh parapet infill (mly_625806582802185.jpg)
    pm_grid = (((yy % 32) < 6) | ((xx % 32) < 6)).astype(np.float32)
    pm_albedo = (np.array([0.86, 0.87, 0.88], dtype=np.float32)[None, None, :] * pm_grid[:, :, None]
                 + np.array([0.58, 0.61, 0.63], dtype=np.float32)[None, None, :] * (1.0 - pm_grid[:, :, None]))
    make_set("parapet_mesh", pm_albedo, 0.50 + 0.25 * (1.0 - pm_grid), pm_grid * 0.65, strength=3.2, metallic=0.25)

    # Real glazed skybridge curtain wall (mly_625806582802185.jpg & mly_1314088775882531.jpg)
    sg_mullion = (((yy % 96) < 6) | ((xx % 64) < 5)).astype(np.float32)
    sg_glass = np.array([0.22, 0.30, 0.34], dtype=np.float32)[None, None, :] * (0.88 + 0.24 * _tileable_noise(rng, s, 3, 8)[:, :, None])
    sg_frame = np.array([0.11, 0.13, 0.16], dtype=np.float32)[None, None, :]
    sg_albedo = sg_glass * (1.0 - sg_mullion[:, :, None]) + sg_frame * sg_mullion[:, :, None]
    make_set("skybridge_glass", sg_albedo, 0.08 + 0.38 * sg_mullion, sg_mullion * 0.5, strength=2.4, metallic=0.68)

    # Pink/terracotta sidewalk paving beside asphalt (mly_1314088775882531.jpg)
    sw_tile = (((yy % 64) < 3) | ((xx % 64) < 3)).astype(np.float32)
    sw_n = _tileable_noise(rng, s, 4, 8)
    sw_base = np.array([0.74, 0.60, 0.58], dtype=np.float32)
    make_set("sidewalk_pink", sw_base[None, None, :] * (0.88 + 0.18 * sw_n[:, :, None] - 0.16 * sw_tile[:, :, None]), np.clip(0.74 + 0.16 * (1.0 - sw_n), 0.55, 0.94), sw_n * 0.4 - sw_tile * 0.3, strength=2.6)

    # 7. Asphalt
    n_a1 = _tileable_noise(rng, s, 4, 6)
    n_a2 = _tileable_noise(rng, s, 2, 32)
    asp_base = np.array([0.19, 0.19, 0.20], dtype=np.float32)
    make_set("asphalt", asp_base[None, None, :] * (0.82 + 0.28 * n_a1[:, :, None] + 0.12 * n_a2[:, :, None]), np.clip(0.76 + 0.18 * (1.0 - n_a2), 0.56, 0.96), 0.5 * n_a1 + 0.5 * n_a2, strength=2.6)

    # 8. Lush flourishing Calabrian Mediterranean grass (finer multi-scale blade/clover variation)
    n_g1 = _tileable_noise(rng, s, 5, 3)   # broad meadow patches
    n_g2 = _tileable_noise(rng, s, 4, 12)  # mid turf & clover variation
    n_g3 = _tileable_noise(rng, s, 3, 36)  # fine grass blades
    n_g4 = _tileable_noise(rng, s, 2, 64)  # crisp micro tuft contrast
    grass_deep = np.array([0.09, 0.24, 0.06], dtype=np.float32)
    grass_mid = np.array([0.18, 0.39, 0.11], dtype=np.float32)
    grass_bright = np.array([0.30, 0.51, 0.15], dtype=np.float32)
    m1 = np.clip((n_g1 - 0.18) * 1.45, 0.0, 1.0)[:, :, None]
    m2 = np.clip((n_g2 - 0.28) * 1.35, 0.0, 1.0)[:, :, None]
    grass_albedo = grass_deep[None, None, :] * (1.0 - m1) + grass_mid[None, None, :] * m1
    grass_albedo = grass_albedo * (1.0 - m2 * 0.50) + grass_bright[None, None, :] * (m2 * 0.50)
    grass_albedo *= (0.82 + 0.24 * n_g3[:, :, None] + 0.14 * n_g4[:, :, None])
    make_set("grass", grass_albedo, np.clip(0.82 + 0.14 * (1.0 - n_g3), 0.70, 0.98), 0.35 * n_g1 + 0.25 * n_g2 + 0.25 * n_g3 + 0.15 * n_g4, strength=3.2)

    # 8b. Vertically striated tree bark PBR texture
    n_b1 = _tileable_noise(rng, s, 4, 6)
    n_b2 = _tileable_noise(rng, s, 3, 24)
    # Stretch vertically by averaging/modulating along X with high frequency
    bark_xs = (xx / s) * 2.0 * np.pi
    bark_ridge = 0.5 + 0.5 * np.sin(bark_xs * 14.0 + n_b1 * 5.0)
    bark_h = 0.55 * bark_ridge + 0.30 * n_b2 + 0.15 * n_b1
    bark_dark = np.array([0.16, 0.11, 0.07], dtype=np.float32)
    bark_mid = np.array([0.31, 0.22, 0.15], dtype=np.float32)
    bark_albedo = bark_dark[None, None, :] * (1.0 - bark_h[:, :, None]) + bark_mid[None, None, :] * bark_h[:, :, None]
    make_set("bark", bark_albedo, np.clip(0.84 + 0.14 * (1.0 - bark_h), 0.72, 0.98), bark_h, strength=3.8)

    # 9. Polifunzionale red-framed horizontal ribbon windows (photos 14 & 15)
    pr_albedo = np.full((s, s, 3), [0.58, 0.17, 0.16], dtype=np.float32)
    pr_rough = np.full((s, s), 0.44, dtype=np.float32)
    pr_h = np.full((s, s), 0.7, dtype=np.float32)
    for c in range(4):
        x0 = int(12 + c * (s - 24) / 4 + 6)
        x1 = int(12 + (c + 1) * (s - 24) / 4 - 6)
        pr_albedo[26 : s - 26, x0:x1] = np.array([0.20, 0.27, 0.31], dtype=np.float32) * (0.88 + 0.20 * n_g[26 : s - 26, x0:x1, None])
        pr_rough[26 : s - 26, x0:x1] = 0.09
        pr_h[26 : s - 26, x0:x1] = 0.15
    make_set("poli_red_ribbon", pr_albedo, pr_rough, pr_h, strength=3.0, metallic=0.18)

    # 10. Warm stucco & terracotta roof tiles
    n_w = _tileable_noise(rng, s, 4, 6)
    stucco_base = np.array([0.84, 0.81, 0.75], dtype=np.float32)
    make_set("stucco_warm", stucco_base[None, None, :] * (0.90 + 0.14 * n_w[:, :, None]), np.clip(0.78 + 0.14 * (1.0 - n_w), 0.6, 0.95), n_w, strength=1.8)

    n_t = _tileable_noise(rng, s, 3, 8)
    wave = np.sin(xx * 2.0 * np.pi / 16.0) * 0.5 + 0.5
    row_step = (yy % 32) / 32.0
    terra_roof_base = np.array([0.58, 0.29, 0.19], dtype=np.float32)
    terra_roof = terra_roof_base[None, None, :] * (0.80 + 0.22 * n_t[:, :, None] + 0.12 * wave[:, :, None] - 0.14 * (row_step < 0.1)[:, :, None])
    make_set("terracotta", terra_roof, np.clip(0.68 + 0.20 * (1.0 - n_t), 0.48, 0.94), wave * 0.6 + row_step * 0.3 + n_t * 0.1, strength=3.8)

    # 11. Mediterranean foliage
    n_f = _tileable_noise(rng, s, 4, 10)
    foliage_base = np.array([0.19, 0.36, 0.14], dtype=np.float32)
    make_set("foliage", foliage_base[None, None, :] * (0.74 + 0.48 * n_f[:, :, None]), np.clip(0.72 + 0.20 * (1.0 - n_f), 0.52, 0.95), n_f, strength=2.8)

    return out


def _make_pbr_mat(name: str, tex_set: dict, uv_scale: float = 1.0, tint: tuple[float, float, float] | None = None):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (uv_scale, uv_scale, uv_scale)
    nt.links.new(tex_coord.outputs["UV"], mapping.inputs["Vector"])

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

    img_r = bpy.data.images.load(str(tex_set["rough"]), check_existing=True)
    img_r.colorspace_settings.name = "Non-Color"
    tex_r = nt.nodes.new("ShaderNodeTexImage")
    tex_r.image = img_r
    nt.links.new(mapping.outputs["Vector"], tex_r.inputs["Vector"])
    nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])

    img_n = bpy.data.images.load(str(tex_set["normal"]), check_existing=True)
    img_n.colorspace_settings.name = "Non-Color"
    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.image = img_n
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 0.75
    nt.links.new(mapping.outputs["Vector"], tex_n.inputs["Vector"])
    nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Metallic"].default_value = float(tex_set.get("metallic_val", 0.0))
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
    return mat


def build_material_library(tex_dir: pathlib.Path) -> dict[str, bpy.types.Material]:
    import json
    sets = generate_textures(tex_dir)
    # Overlay real CC0 1K scanned PBR maps from Poly Haven when downloaded (tools/fetch_cc0_assets.py)
    cc0_manifest = tex_dir.parent / "textures_cc0" / "manifest.json"
    if cc0_manifest.exists():
        root = tex_dir.parent.parent.parent
        cc0 = json.loads(cc0_manifest.read_text(encoding="utf-8"))
        for slot, info in cc0.items():
            # Keep our lush multi-scale green grass instead of Poly Haven's dry yellow rocky aerial_grass_rock
            if slot == "grass":
                continue
            a, r, n = root / info["albedo"], root / info["rough"], root / info["normal"]
            if slot in sets and a.exists() and r.exists() and n.exists():
                sets[slot] = {"albedo": a, "rough": r, "normal": n, "metallic_val": sets[slot].get("metallic_val", 0.0)}
                print(f"[materials] Using CC0 1K Poly Haven map for '{slot}' ({info['polyhaven_id']})")
    return {
        "concrete": _make_pbr_mat("Mat_Concrete", sets["concrete"]),
        "concrete_dark": _make_pbr_mat("Mat_ConcreteDark", sets["concrete"], tint=(0.66, 0.65, 0.63)),
        "cubo_terracotta": _make_pbr_mat("Mat_CuboTerracotta", sets["cubo_terracotta"]),
        "cubo_window": _make_pbr_mat("Mat_CuboWindow", sets["cubo_window"]),
        "solar_panel": _make_pbr_mat("Mat_SolarPanel", sets["solar_panel"]),
        "steel_silver": _make_pbr_mat("Mat_SteelSilver", sets["steel_silver"]),
        "steel_dark": _make_pbr_mat("Mat_SteelDark", sets["steel_dark"]),
        "paving": _make_pbr_mat("Mat_Paving", sets["paving"]),
        "bridge_grate": _make_pbr_mat("Mat_BridgeGrate", sets["bridge_grate"]),
        "parapet_mesh": _make_pbr_mat("Mat_ParapetMesh", sets["parapet_mesh"]),
        "skybridge_glass": _make_pbr_mat("Mat_SkybridgeGlass", sets["skybridge_glass"]),
        "sidewalk_pink": _make_pbr_mat("Mat_SidewalkPink", sets["sidewalk_pink"]),
        "asphalt": _make_pbr_mat("Mat_Asphalt", sets["asphalt"]),
        "grass": _make_pbr_mat("Mat_Grass", sets["grass"]),
        "grass_park": _make_pbr_mat("Mat_GrassPark", sets["grass"], tint=(0.82, 1.08, 0.78)),
        "poli_red_ribbon": _make_pbr_mat("Mat_PoliRedRibbon", sets["poli_red_ribbon"]),
        "stucco_warm": _make_pbr_mat("Mat_StuccoWarm", sets["stucco_warm"]),
        "stucco_ochre": _make_pbr_mat("Mat_StuccoOchre", sets["stucco_warm"], tint=(0.95, 0.83, 0.66)),
        "stucco_stone": _make_pbr_mat("Mat_StuccoStone", sets["stucco_warm"], tint=(0.86, 0.87, 0.88)),
        "stucco_sand": _make_pbr_mat("Mat_StuccoSand", sets["stucco_warm"], tint=(0.90, 0.82, 0.72)),
        "terracotta": _make_pbr_mat("Mat_Terracotta", sets["terracotta"]),
        "foliage_oak": _make_pbr_mat("Mat_FoliageOak", sets["foliage"], tint=(0.92, 1.0, 0.84)),
        "foliage_pine": _make_pbr_mat("Mat_FoliagePine", sets["foliage"], tint=(0.72, 0.92, 0.74)),
        "foliage_cypress": _make_pbr_mat("Mat_FoliageCypress", sets["foliage"], tint=(0.56, 0.78, 0.56)),
        "glass": _make_simple_mat("Mat_Glass", (0.18, 0.28, 0.36), roughness=0.08, metallic=0.80),
        "roof_membrane": _make_simple_mat("Mat_RoofMembrane", (0.46, 0.47, 0.48), roughness=0.84, metallic=0.0),
        "bark": _make_pbr_mat("Mat_Bark", sets["bark"]),
        "water": _make_simple_mat("Mat_Water", (0.11, 0.34, 0.46), roughness=0.08, metallic=0.1),
        "lamp_globe": _make_simple_mat("Mat_LampGlobe", (0.97, 0.96, 0.92), roughness=0.22, metallic=0.0),
        "wood_bench": _make_simple_mat("Mat_WoodBench", (0.20, 0.34, 0.22), roughness=0.68, metallic=0.0),
        "curb": _make_simple_mat("Mat_Curb", (0.76, 0.74, 0.70), roughness=0.82, metallic=0.0),
        "flag_red": _make_simple_mat("Mat_FlagRed", (0.78, 0.18, 0.16), roughness=0.72),
        "flag_blue": _make_simple_mat("Mat_FlagBlue", (0.14, 0.32, 0.72), roughness=0.72),
        "flag_green": _make_simple_mat("Mat_FlagGreen", (0.14, 0.54, 0.26), roughness=0.72),
        "flag_gold": _make_simple_mat("Mat_FlagGold", (0.90, 0.70, 0.16), roughness=0.72),
        "pensilina_blue": _make_simple_mat("Mat_PensilinaBlue", (0.08, 0.34, 0.68), roughness=0.36, metallic=0.25),
        "hedge_dark": _make_simple_mat("Mat_HedgeDark", (0.09, 0.25, 0.08), roughness=0.85, metallic=0.0),
        "glass_shelter": _make_simple_mat("Mat_GlassShelter", (0.55, 0.72, 0.78), roughness=0.10, metallic=0.15, alpha=0.65),
        "marking_white": _make_simple_mat("Mat_MarkingWhite", (0.92, 0.92, 0.90), roughness=0.78, metallic=0.0),
    }


def apply_box_uv(obj: bpy.types.Object, scale: float = 0.2) -> None:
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
