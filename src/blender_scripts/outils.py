"""La partie Blender de outils.py : build.py du moment, face au brut.

blender -b --factory-startup --python outils.py -- apercu <build.py> <views> <hero.png> <sortie.png>
blender -b --factory-startup --python outils.py -- coupe <build.py> <views> <hero.png> <sortie.json> <raw.glb> <rotation> <axe> <valeur> ...
blender -b --factory-startup --python outils.py -- point <build.py> <views> <hero.png> <sortie.json> <raw.glb> <rotation> <x> <y> ...
"""

import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.append(str(Path(__file__).parent))
import scene as setup


def render_preview(parts: list[bpy.types.Object], path: str) -> None:
    """Le même rendu que render_hero.png du contrôle, sans passer par une texture."""
    for material in {m for part in parts for m in part.data.materials}:
        material.diffuse_color = setup.base_color(material).default_value
    setup.flat_light().color_type = "MATERIAL"
    scene.display.render_aa = "FXAA"  # le bac à sable dessine sans la carte graphique : l'anticrénelage complet y prend plus d'une seconde
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.resolution_percentage = 100
    setup.render(scene, Path(path))


def triangles(objects: list[bpy.types.Object]) -> np.ndarray:
    """Les coins de tous les triangles : (triangle, coin, axe)."""
    points, faces = setup.geometry(objects)
    return points[faces]


def section(corners: np.ndarray, axis: int, value: float) -> list:
    """Les segments où le plan traverse les triangles : (segment, bout, axe)."""
    above = corners[:, :, axis] >= value
    crossed = above.any(1) & ~above.all(1)
    corners, above = corners[crossed], above[crossed]
    alone = np.where(above.sum(1) == 1, above.argmax(1), above.argmin(1))  # le coin seul de son côté : ses deux arêtes sont coupées
    rows = np.arange(len(corners))
    tip = corners[rows, alone]
    ends = []
    for step in (1, 2):
        other = corners[rows, (alone + step) % 3]
        part = (value - tip[:, axis]) / (other[:, axis] - tip[:, axis])
        ends.append(tip + (other - tip) * part[:, None])
    return np.stack(ends, 1).round(5).tolist()


def cast(camera: bpy.types.Object, pixels: list[tuple[int, int]]) -> list[dict | None]:
    """Le premier point de la scène derrière chaque pixel."""
    right_top, _, left_bottom, left_top = camera.data.view_frame(scene=scene)  # décalages et format de l'image compris
    graph, origin, hits = bpy.context.evaluated_depsgraph_get(), camera.matrix_world.translation, []
    for x, y in pixels:
        across, down = (x + 0.5) / scene.render.resolution_x, (y + 0.5) / scene.render.resolution_y
        seen = left_top + (right_top - left_top) * across + (left_bottom - left_top) * down
        hit, place, _, _, obj, _ = scene.ray_cast(graph, origin, (camera.matrix_world.to_3x3() @ seen).normalized())
        hits.append({"place": place[:], "distance": (place - origin).length, "part": obj.name} if hit else None)
    return hits


command, build, views, hero, output, *rest = sys.argv[sys.argv.index("--") + 1:]
camera = setup.run_build(build, Path(views))
scene = bpy.context.scene
parts = setup.frozen_parts()
scene.render.resolution_x, scene.render.resolution_y = bpy.data.images.load(hero).size

if command == "apercu":
    render_preview(parts, output)
else:
    glb, turn, *wanted = rest
    if command == "coupe":
        axis, values = int(wanted[0]), [float(value) for value in wanted[1:]]
        surfaces = {"brut": triangles(setup.load_raw(glb, int(turn))), "reconstruction": triangles(parts)}
        result = {
            "extents": {name: [float(corners[:, :, axis].min()), float(corners[:, :, axis].max())] for name, corners in surfaces.items()},
            "sections": [{name: section(corners, axis, value) for name, corners in surfaces.items()} for value in values],
        }
    else:
        pixels = [(int(x), int(y)) for x, y in zip(wanted[::2], wanted[1::2])]
        rebuilt = cast(camera, pixels)
        for part in parts:
            bpy.data.objects.remove(part)
        setup.load_raw(glb, int(turn))
        result = [{"brut": a, "reconstruction": b} for a, b in zip(cast(camera, pixels), rebuilt)]
    Path(output).write_text(json.dumps(result))
