"""Exécute le script de reconstruction, puis exporte, rend et mesure son modèle.

blender -b --factory-startup --python check_rebuild.py -- <build.py> <raw.glb> <caméras.json> <hero.png> <dossier> <taille>
Écrit dans <dossier> : model.glb, render_<vue>.png, render_hero.png, raw_hero.png et measures.json.
"""

import json
import random
import runpy
import sys
from collections import Counter
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.append(str(Path(__file__).parent))
import scene as setup

SAMPLES = 20_000  # points tirés sur chaque surface pour les distances
SWATCH = 16  # côté d'un aplat dans la texture, en pixels

build, raw_glb, cameras_file, hero, folder, size = sys.argv[sys.argv.index("--") + 1:]
folder = Path(folder)


def frozen_parts() -> list[bpy.types.Object]:
    """Les maillages de la scène, modificateurs et transformations appliqués : ce qui est mesuré est ce qui est livré."""
    graph = bpy.context.evaluated_depsgraph_get()
    parts = []
    for obj in [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render]:
        mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
        mesh.transform(obj.matrix_world)
        if obj.matrix_world.is_negative:
            mesh.flip_normals()
        if not mesh.polygons or not all(mesh.materials) or not mesh.materials:
            raise SystemExit(f"Pièce « {obj.name} » : maillage vide ou sans matériau.")
        name, obj.name = obj.name, "source"  # libère le nom de la pièce
        parts.append(bpy.data.objects.new(name, mesh))
    if not parts:
        raise SystemExit("build.py n'a créé aucun maillage.")
    for obj in [o for o in bpy.context.scene.objects if o != bpy.context.scene.camera]:
        bpy.data.objects.remove(obj)
    for part in parts:
        bpy.context.scene.collection.objects.link(part)
    bpy.context.view_layer.update()
    return parts


def paint_flat(parts: list[bpy.types.Object]) -> None:
    """Une seule texture d'aplats pour tout le modèle : chaque face pointe sur la couleur de son matériau."""
    materials = list(dict.fromkeys(m for part in parts for m in part.data.materials))
    image = bpy.data.images.new("couleurs", SWATCH * len(materials), SWATCH)
    row = []
    for material in materials:
        shader = material.node_tree and material.node_tree.nodes.get("Principled BSDF")
        if not shader or shader.inputs["Base Color"].is_linked:
            raise SystemExit(f"Matériau « {material.name} » : une couleur unie dans « Base Color » du Principled BSDF est attendue.")
        color = shader.inputs["Base Color"].default_value
        srgb = [12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055 for c in color[:3]]
        row += [*srgb, 1.0] * SWATCH
        texture = material.node_tree.nodes.new("ShaderNodeTexImage")
        texture.image = image
        material.node_tree.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
        material.node_tree.nodes.active = texture  # celle que montre le rendu Workbench
    image.pixels = row * SWATCH
    image.pack()
    for part in parts:
        mesh = part.data
        while mesh.uv_layers:
            mesh.uv_layers.remove(mesh.uv_layers[0])
        uv = mesh.uv_layers.new(name="couleurs").data
        for face in mesh.polygons:
            swatch = materials.index(mesh.materials[face.material_index])
            for loop in face.loop_indices:
                uv[loop].uv = ((swatch + 0.5) / len(materials), 0.5)


def surface(objects: list[bpy.types.Object]) -> tuple[BVHTree, list[Vector]]:
    """L'arbre de recherche des triangles, et des points répartis au hasard selon l'aire."""
    points, triangles, areas = [], [], []
    for obj in objects:
        mesh, first = obj.data, len(points)
        mesh.calc_loop_triangles()
        points += [obj.matrix_world @ v.co for v in mesh.vertices]
        triangles += [[first + i for i in t.vertices] for t in mesh.loop_triangles]
        areas += [t.area for t in mesh.loop_triangles]
    rng = random.Random(0)  # mêmes tirages d'un contrôle à l'autre
    samples = []
    for a, b, c in rng.choices(triangles, areas, k=SAMPLES):
        u, v = rng.random(), rng.random()
        if u + v > 1:
            u, v = 1 - u, 1 - v
        samples.append(points[a] + (points[b] - points[a]) * u + (points[c] - points[a]) * v)
    return BVHTree.FromPolygons(points, triangles), samples


def distances(points: list[Vector], tree: BVHTree, unit: float) -> dict:
    """Distance des points à la surface, en % de la plus grande dimension du brut."""
    found = sorted(tree.find_nearest(p)[3] / unit * 100 for p in points)
    return {"moyenne": round(sum(found) / len(found), 3), "p95": round(found[int(len(found) * 0.95)], 3)}


def asymmetry(tree: BVHTree, points: list[Vector], unit: float) -> dict:
    middle = min(p.x for p in points) + max(p.x for p in points)
    return distances([Vector((middle - p.x, p.y, p.z)) for p in points], tree, unit)


def open_edges(mesh: bpy.types.Mesh) -> int:
    """Arêtes qui n'ont pas exactement deux faces : 0 pour un volume fermé."""
    faces = Counter(key for face in mesh.polygons for key in face.edge_keys)
    return sum(count != 2 for count in faces.values())


def render(name: str) -> None:
    scene.render.filepath = str(folder / f"{name}.png")
    bpy.ops.render.render(write_still=True)


bpy.ops.wm.read_factory_settings(use_empty=True)
runpy.run_path(build, run_name="__main__")
scene = bpy.context.scene
bpy.context.view_layer.update()
hero_camera = scene.camera
if not hero_camera:
    raise SystemExit("build.py doit définir scene.camera : la caméra placée comme celle du héros.")
hero_camera.matrix_world, hero_camera.parent = hero_camera.matrix_world.copy(), None
hero_camera.constraints.clear()
parts = frozen_parts()
paint_flat(parts)

for part in parts:
    part.select_set(True)
bpy.ops.export_scene.gltf(filepath=str(folder / "model.glb"), export_format="GLB", use_selection=True)

cameras = json.loads(Path(cameras_file).read_text())
raw = setup.load_raw(raw_glb, cameras["turn"])
raw_tree, raw_points = surface(raw)
tree, points = surface(parts)
low, high = ([limit(p[i] for p in raw_points) for i in range(3)] for limit in (min, max))
unit = max(b - a for a, b in zip(low, high))
corners = [v.co for part in parts for v in part.data.vertices]
measures = {
    "triangles": sum(len(part.data.loop_triangles) for part in parts),
    "dimensions": {
        "modele": [round(max(p[i] for p in corners) - min(p[i] for p in corners), 4) for i in range(3)],
        "brut": [round(b - a, 4) for a, b in zip(low, high)],
    },
    "pieces_non_etanches": {part.name: count for part in parts if (count := open_edges(part.data))},
    "distance_modele_vers_brut": distances(points, raw_tree, unit),
    "distance_brut_vers_modele": distances(raw_points, tree, unit),
    "asymetrie_modele": asymmetry(tree, points, unit),
    "asymetrie_brut": asymmetry(raw_tree, raw_points, unit),
}
(folder / "measures.json").write_text(json.dumps(measures, indent=1, ensure_ascii=False))

setup.flat_light().color_type = "TEXTURE"
scene.render.film_transparent = True  # la silhouette se lit dans la transparence
scene.render.image_settings.color_mode = "RGBA"
scene.render.resolution_percentage = 100
scene.render.resolution_x, scene.render.resolution_y = bpy.data.images.load(hero).size
for obj in raw:
    obj.hide_render = True
render("render_hero")
scene.camera = setup.ortho_camera(unit * 20)
scene.render.resolution_x = scene.render.resolution_y = int(size)
for view, camera in cameras["views"].items():
    setup.aim(scene.camera, *(Vector(camera[k]) for k in ("center", "right", "up")), camera["scale"], unit * 5)
    render(f"render_{view}")
for obj in [*raw, *parts]:
    obj.hide_render = obj in parts
scene.camera = hero_camera
scene.render.resolution_x, scene.render.resolution_y = bpy.data.images.load(hero).size
render("raw_hero")
