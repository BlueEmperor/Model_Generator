"""La caméra du dessin : d'où le héros est vu, retrouvé en comparant son contour et ses arêtes à un brut de forme voisine."""

import math

import numpy as np
from PIL import Image
from scipy.ndimage import binary_closing, binary_erosion, gaussian_filter
from scipy.optimize import minimize
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

MARGIN = 1.1  # Pixal3D cadre l'objet avec 10 % de marge : son angle de vue est celui de ce cadre
COARSE, FINE = 64, 192  # côté des images comparées, en pixels
NORMALS = 0.1  # poids de l'orientation des surfaces face à leur position, pour un objet de taille 1
SAMPLES = 60_000  # points tirés sur le brut
SENSOR = 36  # largeur du capteur d'une caméra Blender neuve, en mm


def find(points: np.ndarray, faces: np.ndarray, hero: Image.Image) -> tuple[float, np.ndarray, float]:
    """L'angle de vue en degrés, la rotation du repère du brut (haut +Z) vers celui de la caméra (droite, haut, vers elle), et le recouvrement."""
    cloud, normals = _sample(points, faces)
    few = slice(8000)
    small, large = _drawing(hero, COARSE), _drawing(hero, FINE)
    starts = [(turn, height, 0, math.log(fov)) for turn in range(0, 360, 12) for height in range(-15, 76, 10) for fov in (12, 35)]
    ranked = sorted(starts, key=lambda pose: _gap(pose, cloud[few], small[0]))
    # Un objet symétrique a presque le même contour vu de devant et de derrière : plusieurs départs éloignés, départagés par leurs arêtes.
    kept: list[tuple] = []
    for pose in ranked:
        if all(abs((pose[0] - other[0] + 180) % 360 - 180) > 30 or abs(pose[1] - other[1]) > 30 for other in kept):
            kept.append(pose)
        if len(kept) == 6:
            break
    first = [_refine(pose, lambda pose: _gap(pose, cloud[few], small[0]), (8, 8, 4, 0.4)) for pose in kept]
    best = min(first, key=lambda pose: _gap(pose, cloud, large[0]) - _edges(pose, cloud, normals, large))
    soft = gaussian_filter(large[0].astype(float), 2)  # des contours adoucis : un recouvrement compté en pixels avance par à-coups
    best = min((_refine((*best[:3], best[3] + shift), lambda pose: _blur_gap(pose, cloud, soft), (2, 2, 1, 0.2)) for shift in (-0.4, 0, 0.4)), key=lambda pose: _blur_gap(pose, cloud, soft))
    return math.exp(best[3]), _rotation(best), 1 - _gap(best, cloud, large[0])


def place(points: np.ndarray, faces: np.ndarray, hero: Image.Image, fov: float, rotation: np.ndarray) -> dict:
    """La caméra de Blender qui voit le brut comme le héros entier, d'après `find` : sa matrice dans le repère de `_upright`, sa distance à l'objet, sa focale et ses décalages."""
    cloud, _, center, size = _scatter(points, faces)
    position, _, _, middle, side = _frame(rotation, math.tan(math.radians(fov) / 2), (cloud - center) / size)
    matrix = np.eye(4)
    matrix[:3, :3] = rotation.T
    matrix[:3, 3] = center + size * rotation.T @ position
    x, y, half = _square(hero)
    focal = 2 * half / side  # en pixels du héros
    across, down = x - middle[0, 0] * focal, y + middle[1, 0] * focal  # où tombe l'axe optique
    large = max(hero.size)
    return {"matrix": matrix.tolist(), "distance": size * position[2], "lens": SENSOR * focal / large, "shift_x": (hero.width / 2 - across) / large, "shift_y": (down - hero.height / 2) / large}


def _refine(pose, cost, steps: tuple) -> np.ndarray:
    simplex = np.vstack([pose, np.asarray(pose) + np.diag(steps)])
    return minimize(cost, pose, method="Nelder-Mead", options={"initial_simplex": simplex, "maxfev": 250, "xatol": 0.02, "fatol": 1e-5}).x


def _sample(points: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Des points répartis sur la surface et leur normale, haut +Z, centrés et ramenés à une taille de 1."""
    cloud, normals, center, size = _scatter(points, faces)
    return (cloud - center) / size, normals


def _scatter(points: np.ndarray, faces: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Les points de `_sample` à leur vraie place, leurs normales, le centre de l'objet et sa taille."""
    corners = _upright(points)[faces]
    cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    area = np.linalg.norm(cross, axis=1)
    random = np.random.default_rng(0)
    chosen = random.choice(len(faces), SAMPLES, p=area / area.sum())
    a, b = random.random((2, SAMPLES, 1))
    a, b = np.where(a + b > 1, 1 - a, a), np.where(a + b > 1, 1 - b, b)
    one, two, three = corners[chosen].transpose(1, 0, 2)
    cloud = one + a * (two - one) + b * (three - one)
    low, high = cloud.min(0), cloud.max(0)
    return cloud, cross[chosen] / area[chosen, None], (low + high) / 2, np.linalg.norm(high - low)


def _upright(points: np.ndarray) -> np.ndarray:
    """Du repère d'un GLB (haut +Y) à celui de Blender (haut +Z)."""
    return np.stack([points[:, 0], -points[:, 2], points[:, 1]], 1).astype(float)


def _drawing(hero: Image.Image, size: int) -> tuple[np.ndarray, np.ndarray]:
    """Le contour et les arêtes du héros détouré, cadrés comme `_project`."""
    x, y, half = _square(hero)
    square = hero.crop([round(edge) for edge in (x - half, y - half, x + half, y + half)]).resize((size, size), Image.Resampling.BOX)
    pixels = np.asarray(square, float) / 255
    return pixels[..., 3] > 0.5, _contrast(pixels[..., :3].mean(2) * pixels[..., 3] + 1 - pixels[..., 3])


def _square(hero: Image.Image) -> tuple[float, float, float]:
    """Le cadre carré autour du héros détouré : son centre et son demi-côté, en pixels."""
    left, top, right, bottom = hero.getchannel("A").point(lambda value: 255 * (value > 127)).getbbox()
    return (left + right) / 2, (top + bottom) / 2, max(right - left, bottom - top) / 2 * MARGIN


def _contrast(image: np.ndarray) -> np.ndarray:
    return np.hypot(gaussian_filter(image, 1, (0, 1)), gaussian_filter(image, 1, (1, 0)))


def _rotation(pose) -> np.ndarray:
    turn, height, roll, _ = pose
    return Rotation.from_euler("zxz", (-turn, height - 90, roll), degrees=True).as_matrix()


def _frame(rotation: np.ndarray, slope: float, cloud: np.ndarray) -> tuple:
    """La caméra qui centre l'objet dans le cadre : sa position dans ses propres axes, puis les points vus par elle, leur profondeur, et le milieu et le côté du cadre."""
    seen = rotation @ cloud.T
    flat, near = seen[:2], seen[2]  # une ligne par axe : les minimums y sont dix fois plus rapides
    middle, distance = np.zeros((2, 1)), 0.5 / slope
    for _ in range(4):
        image = (flat - middle) / np.maximum(distance - near, 0.05)
        low, high = image.min(1, keepdims=True), image.max(1, keepdims=True)
        middle = middle + (low + high) / 2 * distance
        distance *= ((high - low).max() / 2 * MARGIN / slope) ** 0.8
    image = (flat - middle) / np.maximum(distance - near, 0.05)
    low, high = image.min(1, keepdims=True), image.max(1, keepdims=True)
    return np.array([*middle[:, 0], distance]), image, near, (low + high) / 2, (high - low).max() * MARGIN


def _project(pose, cloud: np.ndarray, size: int) -> tuple[np.ndarray, np.ndarray]:
    """Le pixel de chaque point et sa profondeur. La distance découle de l'angle de vue, l'objet étant centré dans le cadre."""
    _, image, near, middle, side = _frame(_rotation(pose), math.tan(math.radians(min(math.exp(pose[3]), 100)) / 2), cloud)
    column, row = np.clip((((image - middle) / side * ((1,), (-1,)) + 0.5) * size).astype(int), 0, size - 1)
    return row * size + column, near


def _shape(pose, cloud: np.ndarray, size: int) -> np.ndarray:
    shape = np.zeros(size * size, bool)
    shape[_project(pose, cloud, size)[0]] = True
    return binary_closing(shape.reshape(size, size))


def _blur_gap(pose, cloud: np.ndarray, soft: np.ndarray) -> float:
    return float(((gaussian_filter(_shape(pose, cloud, len(soft)).astype(float), 2) - soft) ** 2).mean()) * 100


def _gap(pose, cloud: np.ndarray, mask: np.ndarray) -> float:
    """1 moins le recouvrement des contours."""
    shape = _shape(pose, cloud, len(mask))
    return 1 - (shape & mask).sum() / (shape | mask).sum()


def _edges(pose, cloud: np.ndarray, normals: np.ndarray, drawing: tuple[np.ndarray, np.ndarray]) -> float:
    """La ressemblance des arêtes à l'intérieur du contour, de -1 à 1."""
    mask, lines = drawing
    size = len(mask)
    pixel, near = _project(pose, cloud, size)
    order = np.argsort(near)  # le plus proche s'écrit en dernier
    shade = np.zeros((size * size, 3))
    shade[pixel[order]] = (normals @ _rotation(pose).T)[order]
    found = sum(_contrast(axis.reshape(size, size)) for axis in shade.T)
    inside = binary_erosion(mask, iterations=4)
    return float(np.corrcoef(gaussian_filter(found, 1.5)[inside], gaussian_filter(lines, 1.5)[inside])[0, 1])


def straighten(points: np.ndarray, faces: np.ndarray, rotation: np.ndarray, straight: tuple[np.ndarray, np.ndarray]) -> np.ndarray:
    """Les points d'un brut sorti dans le repère de la caméra, remis droits : par la rotation de `find`, puis collés au brut `straight`."""
    moved = _upright(points) @ rotation
    cloud, facing = (part[:20_000] for part in _sample(moved[:, (0, 2, 1)] * (1, 1, -1), faces))
    target, normals = _sample(*straight)
    # Rapprocher aussi les orientations : sur une forme longue, les positions seules glissent et laissent l'objet penché.
    tree, turn, scale, shift = cKDTree(np.hstack([target, NORMALS * normals])), np.eye(3), 1.0, np.zeros(3)
    for _ in range(40):
        now = np.hstack([scale * cloud @ turn.T + shift, NORMALS * facing @ turn.T])
        gap, near = tree.query(now)
        kept = gap <= np.quantile(gap, 0.7)  # le reste : ce que les deux bruts ont inventé chacun de leur côté
        one, two = cloud[kept], target[near[kept]]
        middle, goal = one.mean(0), two.mean(0)
        u, size, v = np.linalg.svd((two - goal).T @ (one - middle))
        turn = u @ np.diag([1, 1, np.sign(np.linalg.det(u @ v))]) @ v
        scale = size.sum() / ((one - middle) ** 2).sum()
        shift = goal - scale * turn @ middle
    moved = moved @ turn.T
    return np.stack([moved[:, 0], moved[:, 2], -moved[:, 1]], 1)
