"""Rendus argile d'un GLB : ses 6 faces en gris neutre, caméra orthographique, sur fond blanc.

blender -b --factory-startup --python clay_views.py -- <glb> <dossier> <rotation> <taille> <caméras.json>
Repère : haut +Z, avant de l'objet vers -Y. <rotation> (degrés, autour de Z) y ramène un brut mal orienté.
"""

import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.append(str(Path(__file__).parent))
import scene as setup

VIEWS = {  # vue : (direction de l'objet vers la caméra, haut de l'image)
    "front": (Vector((0, -1, 0)), Vector((0, 0, 1))),
    "back": (Vector((0, 1, 0)), Vector((0, 0, 1))),
    "left": (Vector((1, 0, 0)), Vector((0, 0, 1))),  # le côté gauche de l'objet lui-même
    "right": (Vector((-1, 0, 0)), Vector((0, 0, 1))),
    "top": (Vector((0, 0, 1)), Vector((0, -1, 0))),
    "bottom": (Vector((0, 0, -1)), Vector((0, -1, 0))),
}
FRAMING = 1.15  # largeur de l'image / plus grande dimension de l'objet dans la vue

glb, folder, turn, size, cameras_file = sys.argv[sys.argv.index("--") + 1:]

bpy.ops.wm.read_factory_settings(use_empty=True)
corners = [obj.matrix_world @ Vector(c) for obj in setup.load_raw(glb, int(turn)) for c in obj.bound_box]
low, high = (Vector([limit(c[i] for c in corners) for i in range(3)]) for limit in (min, max))
center, extent = (low + high) / 2, high - low

scene = bpy.context.scene
scene.camera = setup.ortho_camera(extent.length * 10)
scene.render.resolution_x = scene.render.resolution_y = int(size)
scene.render.image_settings.color_mode = "RGB"
shading = setup.flat_light()
shading.color_type = "SINGLE"
shading.single_color = (0.5, 0.5, 0.5)

cameras = {}
for name, (toward_camera, up) in VIEWS.items():
    right = up.cross(toward_camera)
    scale = max(abs(extent.dot(right)), abs(extent.dot(up))) * FRAMING
    setup.aim(scene.camera, center, right, up, scale, extent.length)
    scene.render.filepath = str(Path(folder) / f"clay_{name}.png")
    bpy.ops.render.render(write_still=True)
    cameras[name] = {"center": list(center), "right": list(right), "up": list(up), "scale": scale}
Path(cameras_file).write_text(json.dumps({"turn": int(turn), "views": cameras}, indent=1))
