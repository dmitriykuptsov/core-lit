"""Five-channel trays with light dividers. Geometry is inferred on a thumbnail.

The detector deliberately abstains when the repeated divider pattern is weak.
Its masks refer to the original photograph, never to a colour-corrected crop.
"""

import cv2
import numpy as np


def _deskew(image):
    """Use long edges to compensate for a small camera roll."""
    height, width = image.shape[:2]
    edges = cv2.Canny(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), 45, 110)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 360, 45,
                            minLineLength=width // 5, maxLineGap=width // 40)
    angle = 0
    if lines is not None:
        x, y, xx, yy = lines[:, 0].T
        slopes = np.degrees(np.arctan2(yy - y, xx - x))
        horizontal = slopes[np.abs(slopes) < 10]
        if len(horizontal) >= 3:
            angle = float(np.median(horizontal))
    transform = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1)
    return cv2.warpAffine(image, transform, (width, height), borderMode=cv2.BORDER_REPLICATE), transform


def _divider_grid(signal):
    """Find four regularly spaced ridges brighter than the intervening lanes."""
    h, w = signal.shape
    profile = np.median(signal[:, w // 6:-w // 6], axis=1)
    best = None
    # Search position and pitch together. Leave space for the two outside rows.
    for pitch in range(max(12, h // 11, w // 24), int(h / 4.6) + 1):
        smooth = cv2.blur(profile, (1, max(3, pitch // 9))).ravel()
        starts = np.arange(int(0.8 * pitch), h - int(3.8 * pitch))
        if not starts.size:
            continue
        peaks = starts[:, None] + pitch * np.arange(4)
        contrast = smooth[peaks] - (smooth[peaks - pitch // 2] + smooth[peaks + pitch // 2]) / 2
        scores = contrast.mean(axis=1) + contrast.min(axis=1)
        i = np.argmax(scores)
        if contrast[i].min() >= 16 and (best is None or scores[i] > best[0]):
            best = scores[i], peaks[i], pitch
    return None if best is None else best[1:]


def _fit_dividers(signal, peaks, pitch):
    """Measure both edges in strips so taper, perspective and writing are tolerated."""
    w = signal.shape[1]
    radius = round(pitch * 0.30)
    breaks = np.linspace(w * 0.08, w * 0.92, 13).astype(int)
    profiles = [np.median(signal[:, a:b], axis=1) for a, b in zip(breaks, breaks[1:])]
    borders = []
    for peak in peaks:
        local = []
        for index, profile in enumerate(profiles):
            window = profile[peak - radius:peak + radius + 1]
            low, high = np.percentile(window, [15, 94])
            if high - low < 18:
                continue
            start, end = _longest_span(window > (low + high) / 2)
            if not 0.045 * pitch <= end - start < 0.43 * pitch:
                continue
            local.append(((breaks[index] + breaks[index + 1]) / 2,
                          peak - radius + start, peak - radius + end))
        if len(local) < 8:
            return None
        points = np.array(local)
        fit = np.polyfit(points[:, 0], points[:, 1:], 1)
        edges = np.arange(w) * fit[0, :, None] + fit[1, :, None]
        if np.min(edges[1] - edges[0]) < 0.03 * pitch:
            return None
        borders.append(edges)
    return np.array(borders)


def _longest_span(valid):
    edges = np.diff(np.pad(valid.astype(np.int8), 1))
    starts = np.flatnonzero(edges == 1)
    ends = np.flatnonzero(edges == -1)
    if not len(starts):
        return 0, 0
    i = np.argmax(ends - starts)
    return int(starts[i]), int(ends[i])


def _lane_masks(image):
    h, w = image.shape[:2]
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.float32)
    light = lab[:, :, 0]
    # Warm wood has higher Lab b* than most rock. Use relative contrast,
    # including on neutral dividers where brightness is the main signal.
    signal = light + 1.5 * (lab[:, :, 2] - 128)
    grid = _divider_grid(signal)
    if grid is None:
        return None
    peaks, pitch = grid
    smooth = cv2.blur(signal, (max(3, pitch // 18), max(3, pitch // 25)))
    borders = _fit_dividers(smooth, peaks, pitch)
    if borders is None:
        return None
    top, bottom = borders[:, 0], borders[:, 1]
    # Estimate the width from continuous support across the four rails.
    x = np.arange(w)
    middle = np.rint((top + bottom) / 2).astype(int)
    gaps = np.diff(middle, axis=0)
    spacing = np.median(gaps)
    if (middle.min() < pitch // 2 or middle.max() + pitch // 2 >= h or
            np.max(np.abs(gaps - pitch)) > 0.16 * pitch):
        return None
    # A sixth channel would be silently lost if we accepted a subset of
    # the dividers in a larger tray. Defer such layouts to the trained model.
    for edge, direction in ((middle[0], -1), (middle[-1], 1)):
        extra = edge + direction * round(spacing)
        outside = extra + direction * (pitch // 2)
        # Allow for the width of the outer wall and its drop shadow.
        if outside.min() >= pitch * 0.35 and outside.max() < h - pitch * 0.35:
            if np.median(smooth[extra, x] - smooth[outside, x]) > 16:
                return None
    wood = smooth[middle, x]
    contrast = wood - (smooth[middle - pitch // 2, x] + smooth[middle + pitch // 2, x]) / 2
    support = (contrast > max(14, 0.35 * np.median(contrast))).mean(axis=0)
    span = cv2.blur(support, (1, max(3, pitch // 3))).ravel()
    # Tags across adjacent rows can interrupt a rail's contrast locally.
    columns = np.flatnonzero(span > 0.55)
    if not columns.size:
        return None
    groups = np.split(columns, np.flatnonzero(np.diff(columns) > pitch) + 1)
    longest = max(groups, key=len)
    left, right = longest[0], longest[-1] + 1
    if right - left < max(w * 0.55, 5 * pitch):
        return None

    # Extend only the measured pitch to the outer rows. Do not include the
    # identification board or ruler in the tray area.
    starts = np.vstack([bottom[0] - spacing, bottom]) + pitch * 0.07
    ends = np.vstack([top, top[-1] + spacing]) - pitch * 0.02
    if np.min(ends - starts) < 0.4 * pitch or np.median(starts[0]) < 0 or np.median(ends[-1]) > h:
        return None
    rim = round(pitch * 0.06)
    inside = (x >= left + rim) & (x < right - rim)
    y = np.arange(h)[:, None]
    tray = (y >= starts[0]) & (y < ends[-1]) & (x >= left) & (x < right)
    # The same divider can be in shade at one end. Estimate its colour
    # locally along the length, smoothing over knots and pencil markings.
    rail = np.median(wood, axis=0)
    rail[:left], rail[right:] = rail[left], rail[right - 1]
    rail = cv2.blur(rail, (1, pitch)).ravel()
    radius = max(1, round(pitch / 28))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1))
    texture = cv2.absdiff(light, cv2.blur(light, (9, 9)))
    runs = []
    for start, end in zip(starts, ends):
        lane = (y >= start) & (y < end) & inside
        lane_value = np.median(smooth[lane])
        # Require distributed material and detail. An empty channel can be
        # darker than the rails but has little interior texture.
        threshold = rail - np.maximum(12, 0.43 * (rail - lane_value))
        rock = lane & (smooth < threshold) & (light > 0.14 * lane_value)
        interior = (y > start + pitch * 0.10) & (y < end - pitch * 0.10)
        detail = np.count_nonzero(rock & interior & (texture > 4), axis=0)
        textured = np.flatnonzero(detail > 0.06 * pitch)
        if (np.count_nonzero(rock) < 0.18 * np.count_nonzero(lane) or
                len(textured) < 0.18 * (right - left)):
            continue
        # Trim plain, dark floor at the ends of a partially filled channel.
        # Keep the span between fragments intact for the depth review.
        rock &= (x >= textured[0] - rim) & (x <= textured[-1] + rim)
        mask = cv2.morphologyEx(rock.astype(np.uint8), cv2.MORPH_CLOSE, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        _, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        keep = stats[:, cv2.CC_STAT_AREA] > 0.015 * pitch**2
        keep[0] = False
        mask = keep[labels] & lane
        if (mask.sum(axis=0) > pitch * 0.15).sum() >= 0.2 * (right - left):
            runs.append(mask)
    return tray, runs


def detect_tray_rows(image):
    """Return thumbnail masks in source orientation, or None for an uncertain layout."""
    h, w = image.shape[:2]
    scale = min(1.0, 1280 / max(h, w))
    if min(h, w) * scale < 100:
        return None
    small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    vertical = h > w
    if vertical:
        small = cv2.transpose(small)
    aligned, transform = _deskew(small)
    result = _lane_masks(aligned)
    if result is None:
        return None

    def restore(mask):
        mapped = cv2.warpAffine(mask.astype(np.uint8), transform, aligned.shape[1::-1],
                                flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP)
        return cv2.transpose(mapped) if vertical else mapped

    tray, runs = result
    return restore(tray), [restore(mask) for mask in runs]
