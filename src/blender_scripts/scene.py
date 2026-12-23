"""Mise en place commune des scripts Blender : import du brut, caméra et éclairage des rendus."""

import math
from pathlib import Path

import bpy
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
