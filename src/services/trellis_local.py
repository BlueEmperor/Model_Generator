"""TRELLIS.2 sur la carte graphique de cette machine, avec trellis.cpp (l'installer : notes/fonctionnement.md). Forme seule, sans texture."""

import json
import struct
import subprocess
from pathlib import Path

import numpy as np

import config
import link


def generate(image: Path, raw: Path, pipeline_type: str) -> int:
    """Écrit le brut de cette image détourée dans `raw`, dont le dossier reçoit aussi les fichiers de travail. Rend son nombre de faces."""
    if not (config.TRELLIS_CLI.is_file() and config.TRELLIS_WEIGHTS.is_dir()):
        raise RuntimeError(f"TRELLIS.2 n'est pas installé dans {config.TRELLIS_CLI.parent.parent} : voir notes/fonctionnement.md, ou choisis Colab dans les réglages.")
    whole = raw.with_name("complet.glb")
    command = [
        config.TRELLIS_CLI, image, whole, "--models", config.TRELLIS_WEIGHTS, "--res", pipeline_type.removesuffix("_cascade"),
        "--seed", config.TRELLIS_SEED, "--no-texture", "--require-gpu",
    ]
    result = subprocess.run([str(part) for part in command], cwd=raw.parent, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace")
    if result.returncode != 0 or not whole.is_file():
        output = result.stdout + result.stderr
        print(output[-3000:], flush=True)
        if "allocate" in output or "out of memory" in output:
            raise RuntimeError("La carte graphique n'a pas assez de mémoire libre. Ferme les programmes qui s'en servent, baisse la résolution, ou choisis Colab dans les réglages.")
        raise RuntimeError(f"TRELLIS.2 a échoué sur cette machine (code {result.returncode}), voir le terminal.")
    link.task(1)
    points, faces = _merge(*_read(whole), config.TRELLIS_GRID)
    _write(raw, points, faces)
    return len(faces)


def _read(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """Les points et les triangles du seul maillage qu'écrit trellis.cpp."""
    content = np.memmap(path, np.uint8, "r")
    length = int(content[12:16].view("<u4")[0])
    model, start = json.loads(content[20:20 + length].tobytes()), 28 + length
    primitive = model["meshes"][0]["primitives"][0]

    def values(number: int, kind: str) -> np.ndarray:
        accessor = model["accessors"][number]
        first = start + model["bufferViews"][accessor["bufferView"]].get("byteOffset", 0) + accessor.get("byteOffset", 0)
        return np.frombuffer(content, kind, accessor["count"] * (3 if accessor["type"] == "VEC3" else 1), first).reshape(-1, 3)

    return values(primitive["attributes"]["POSITION"], "<f4"), values(primitive["indices"], "<u4")


def _merge(points: np.ndarray, faces: np.ndarray, grid: int) -> tuple[np.ndarray, np.ndarray]:
    """Remplace les points d'une même case par leur moyenne. `grid` : le nombre de cases sur la plus grande dimension."""
    low = points.min(0)
    x, y, z = ((points - low) / (points - low).max() * grid).astype(np.int64).T
    _, case, count = np.unique((x * (grid + 1) + y) * (grid + 1) + z, return_inverse=True, return_counts=True)
    merged = np.stack([np.bincount(case, axis) / count for axis in points.T], 1)
    faces = case[faces]
    faces = faces[(faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 0] != faces[:, 2])]
    corners = np.sort(faces, 1)
    order = np.lexsort(corners.T)
    fresh = np.r_[True, (np.diff(corners[order], axis=0) != 0).any(1)]  # les deux côtés d'une paroi mince sont devenus les mêmes triangles
    return merged, faces[order[fresh]]


def _write(path: Path, points: np.ndarray, faces: np.ndarray) -> None:
    points = points.astype("<f4")
    parts = points.tobytes(), faces.astype("<u4").tobytes()
    model = {
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}],
        "materials": [{"doubleSided": True, "pbrMetallicRoughness": {"baseColorFactor": [0.5, 0.5, 0.5, 1], "metallicFactor": 0}}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(points), "type": "VEC3", "min": points.min(0).tolist(), "max": points.max(0).tolist()},
            {"bufferView": 1, "componentType": 5125, "count": faces.size, "type": "SCALAR"},
        ],
        "bufferViews": [{"buffer": 0, "byteLength": len(parts[0])}, {"buffer": 0, "byteOffset": len(parts[0]), "byteLength": len(parts[1])}],
        "buffers": [{"byteLength": len(parts[0]) + len(parts[1])}],
    }
    header, size = json.dumps(model).encode(), len(parts[0]) + len(parts[1])
    header += b" " * (-len(header) % 4)
    with path.open("wb") as file:
        file.write(struct.pack("<4sIII4s", b"glTF", 2, 28 + len(header) + size, len(header), b"JSON") + header)
        file.write(struct.pack("<I4s", size, b"BIN\0"))
        file.writelines(parts)
