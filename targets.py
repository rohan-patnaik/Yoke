"""Find repeated rectangular controls on custom-drawn surfaces."""


def rectangles(surface):
    import numpy as np

    width, height = surface.get_width(), surface.get_height()
    rgb = np.frombuffer(surface.get_data(), np.uint8).reshape(height, width, 4)[:, :, :3]
    pixels = rgb.astype(np.int16)

    def runs(axis, minimum):
        edges = np.max(np.abs(np.diff(pixels, axis=axis)), axis=2) >= 6
        if axis == 1:
            edges = edges.T
        starts, ends = np.where(np.diff(np.pad(edges, ((0, 0), (1, 1))), axis=1))
        return [
            (int(i), int(a), int(b))
            for i, a, b in zip(starts[::2], ends[::2], ends[1::2])
            if b - a >= minimum
        ]

    horizontal = runs(0, 23)
    vertical = runs(1, 10)
    if max(len(horizontal), len(vertical)) > 900:
        return []
    candidates = {}
    for y, left, right in horizontal:
        if not 30 <= right - left <= width * 0.7:
            continue
        for bottom, lo, hi in horizontal:
            if (
                not 18 <= bottom - y <= min(125, height * 0.35)
                or abs(lo - left) > 5
                or abs(hi - right) > 5
            ):
                continue
            sides = [x for x, a, b in vertical if abs(a - y) < 12 and abs(b - bottom) < 12]
            if not any(abs(x - left) < 12 for x in sides) or not any(abs(x - right) < 12 for x in sides):
                continue
            center = (left + right) // 2, (y + bottom) // 2
            if not any(abs(cx - center[0]) < 8 and abs(cy - center[1]) < 8 for cx, cy in candidates):
                candidates[center] = (left, y, right - left, bottom - y)
    boxes = sorted(candidates.values(), key=lambda b: (round(b[1] / 10), b[0]))
    if len(boxes) > 48:
        return []
    return [
        box
        for box in boxes
        if sum(abs(other[2] - box[2]) < 8 and abs(other[3] - box[3]) < 6 for other in boxes) >= 3
    ]


def unchanged(before, after, window, point):
    """Compare the intended target at capture resolution, tolerating minor antialiasing."""
    import io
    import cairo
    import numpy as np

    def region(png):
        surface = cairo.ImageSurface.create_from_png(io.BytesIO(png))
        w, h = surface.get_width(), surface.get_height()
        x, y = (
            int((p - origin) * extent / length)
            for p, origin, extent, length in zip(point, window["at"], (w, h), window["size"])
        )
        if not 0 <= x < w or not 0 <= y < h:
            raise ValueError("Target outside the shared window.")
        pixels = np.frombuffer(surface.get_data(), np.uint8).reshape(h, w, 4)
        return pixels[max(0, y - 18) : y + 19, max(0, x - 18) : x + 19, :3].astype(np.int16)

    a, b = region(before), region(after)
    return a.shape == b.shape and np.mean(np.max(abs(a - b), axis=2) > 24) <= 0.025
