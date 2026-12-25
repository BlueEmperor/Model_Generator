"""Indices visuels sur une seule vue. Le masque est une estimation, sans modèle ni réseau."""

import numpy as np
from PIL import Image
from scipy import ndimage


def analyse(image):
    image.thumbnail((256, 256), Image.Resampling.LANCZOS)
    pixels = np.asarray(image.convert("RGBA"), dtype=float)
    rgb, alpha = pixels[:, :, :3], pixels[:, :, 3]
    border = np.zeros(alpha.shape, dtype=bool)
    border[[0, -1], :] = border[:, [0, -1]] = True
    transparent = np.median(alpha[border]) < 128
    if transparent:
        signal = alpha
    else:
        background = np.median(rgb[border], axis=0)
        signal = np.max(np.abs(rgb - background), axis=2)
    mask = signal >= (128 if transparent else 36)
    labels, count = ndimage.label(mask, np.ones((3, 3)))
    areas = np.bincount(labels.ravel())[1:]
    if not count or areas.max() < max(16, mask.size * .005) or mask.mean() > .97:
        raise ValueError("Sujet indiscernable. Essaie une vue plus grande sur fond uni ou transparent.")

    main = labels == areas.argmax() + 1
    area = main.sum()
    edge = main & ~ndimage.binary_erosion(main)
    # Périmètre rapporté à celui d'un carré de même surface.
    contour = edge.sum() / (4 * np.sqrt(area))
    coverage = main.mean()
    cut = main[border].mean()
    # Différences internes de couleur, hors contour et fond.
    detail = pairs = 0
    for axis in (0, 1):
        rows = np.moveaxis(main, axis, 0)
        inside = rows[1:] & rows[:-1]
        changes = np.max(np.abs(np.diff(np.moveaxis(rgb, axis, 0), axis=0)), axis=2)
        detail += np.sum(inside & (changes > 32))
        pairs += inside.sum()
    density = detail / max(1, pairs)
    islands = areas[areas >= max(4, area * .002)]
    detached = 1 - area / islands.sum()
    # Stabilité du masque quand le seuil varie, notamment sur les ombres.
    low, high = (64, 192) if transparent else (22, 50)
    uncertain = np.sum((signal >= low) & (signal < high)) / mask.sum()

    criteria = []

    def add(title, fraction, measure):
        criteria.append(dict(title=title, points=round(float(np.clip(fraction, 0, 1)) * 20), measure=measure))

    add("Silhouette", 1 - max(0, contour - 1) / 3, f"Contour relatif au carré de même aire ×{contour:.2f}")
    add("Visibilité", min(1, coverage / .25) - cut * 3,
        f"Sujet principal {coverage:.0%} de la vue · bords touchés {cut:.0%}")
    add("Simplicité", 1 - density * 4, f"Contrastes internes marqués sur {density:.1%} des paires voisines")
    add("Éléments flottants", 1 - detached * 3,
        f"{len(islands) - 1} zone(s) séparée(s) · {detached:.1%} du premier plan hors sujet principal")
    add("Détourage", 1 - uncertain, f"Pixels incertains rapportés au masque · {uncertain:.1%}")
    return dict(score=sum(row["points"] for row in criteria), criteria=criteria,
                method="Transparence" if transparent else "Écart à la couleur médiane du bord")
