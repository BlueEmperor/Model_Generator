"""Mise en place commune des scripts Blender : import du brut, caméra et éclairage des rendus."""

import json
import math
import runpy
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector


def load_raw(glb: str, turn: int) -> list[bpy.types.Object]:
    """Importe le brut, tourné de `turn` degrés autour de Z pour mettre son avant vers -Y, et rend ses maillages."""
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=glb)
    new = [obj for obj in bpy.context.scene.objects if obj not in before]
    rotation = Matrix.Rotation(math.radians(turn), 4, "Z")
    for obj in new:
        if obj.parent is None:
            obj.matrix_world = rotation @ obj.matrix_world
    bpy.context.view_layer.update()
    return [obj for obj in new if obj.type == "MESH"]


def hero_camera(about: dict) -> bpy.types.Object:
    """La caméra du héros, décrite par views/camera_heros.json (camera.py)."""
    camera = bpy.data.objects.new("camera_heros", bpy.data.cameras.new("camera_heros"))
    camera.matrix_world = Matrix(about["matrix"])
    camera.data.lens, camera.data.shift_x, camera.data.shift_y = about["lens"], about["shift_x"], about["shift_y"]
    camera.data.clip_start, camera.data.clip_end = about["distance"] / 100, about["distance"] * 100
    bpy.context.scene.collection.objects.link(camera)
    return camera


def run_build(build: str, views: Path) -> bpy.types.Object:
    """Exécute build.py dans une scène vide et rend la caméra du héros : la sienne, sinon celle que la pipeline a calculée."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    runpy.run_path(build, run_name="__main__")
    bpy.context.view_layer.update()
    provided = views / "camera_heros.json"
    if not bpy.context.scene.camera and provided.is_file():
        bpy.context.scene.camera = hero_camera(json.loads(provided.read_text()))
        bpy.context.view_layer.update()
    camera = bpy.context.scene.camera
    if not camera:
        raise SystemExit("build.py doit définir scene.camera : views/camera_heros.json n'existe pas pour cet objet.")
    camera.matrix_world, camera.parent = camera.matrix_world.copy(), None
    camera.constraints.clear()
    return camera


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


def geometry(objects: list[bpy.types.Object]) -> tuple[np.ndarray, np.ndarray]:
    """Les points de tous ces maillages, dans le repère du monde, et leurs triangles."""
    points, faces, count = [], [], 0
    for obj in objects:
        mesh = obj.data
        mesh.calc_loop_triangles()
        here, corners = np.empty(len(mesh.vertices) * 3, np.float32), np.empty(len(mesh.loop_triangles) * 3, np.int32)
        mesh.vertices.foreach_get("co", here)
        mesh.loop_triangles.foreach_get("vertices", corners)
        matrix = np.array(obj.matrix_world)
        points.append(here.reshape(-1, 3) @ matrix[:3, :3].T + matrix[:3, 3])
        faces.append(corners.reshape(-1, 3) + count)
        count += len(mesh.vertices)
    return np.concatenate(points), np.concatenate(faces)


def base_color(material: bpy.types.Material) -> bpy.types.NodeSocket:
    """L'entrée « Base Color » d'un matériau, qui doit être une couleur unie."""
    shader = material.node_tree and material.node_tree.nodes.get("Principled BSDF")
    if not shader or shader.inputs["Base Color"].is_linked:
        raise SystemExit(f"Matériau « {material.name} » : une couleur unie dans « Base Color » du Principled BSDF est attendue.")
    return shader.inputs["Base Color"]


def ortho_camera(clip_end: float) -> bpy.types.Object:
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.type = "ORTHO"
    camera.data.clip_end = clip_end
    bpy.context.scene.collection.objects.link(camera)
    return camera


def aim(camera: bpy.types.Object, center: Vector, right: Vector, up: Vector, scale: float, distance: float) -> None:
    toward_camera = right.cross(up)
    camera.data.ortho_scale = scale
    axes = Matrix((right, up, toward_camera)).transposed().to_4x4()
    camera.matrix_world = Matrix.Translation(center + toward_camera * distance) @ axes


def flat_light() -> bpy.types.View3DShading:
    """Rendu Workbench sur fond blanc ; rend le réglage d'ombrage, où il reste à choisir la couleur."""
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new("fond")
    scene.world.color = (1, 1, 1)
    scene.view_settings.view_transform = "Standard"
    scene.render.engine = "BLENDER_WORKBENCH"
    shading = scene.display.shading
    shading.light = "STUDIO"
    shading.show_cavity = True
    shading.cavity_type = "BOTH"
    shading.show_specular_highlight = False  # aucun pixel blanc sur l'objet : la silhouette se lit sur le fond
    return shading


def render(scene: bpy.types.Scene, path: Path) -> None:
    scene.render.filepath = str(path).replace("{", "{{").replace("}", "}}")  # Blender y lirait une variable à remplacer
    bpy.ops.render.render(write_still=True)
