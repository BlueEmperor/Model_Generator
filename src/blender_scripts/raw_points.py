"""Les points et les triangles d'un brut, quel que soit le GLB : plusieurs maillages, transformations, compression.

blender -b --factory-startup --python raw_points.py -- <raw.glb> <rotation> <sortie.npz>
Repère : haut +Z, avant de l'objet vers -Y, une fois tourné de <rotation> degrés.
"""

import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.append(str(Path(__file__).parent))
import scene as setup

glb, turn, output = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
points, faces = setup.geometry(setup.load_raw(glb, int(turn)))
np.savez(output, points=points, faces=faces)
