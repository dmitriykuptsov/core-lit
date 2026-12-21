"""Trays with light dividers. Geometry is inferred on a thumbnail.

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


def _divider_grid(signal, lab):
    """Score consecutive bright dividers over pitches supported by the image."""
    h, w = signal.shape
    profile = np.median(signal[:, w // 6:-w // 6], axis=1)
    # Locate cool reference cards at the outer edges.
    cap = h // 5
    margin = (lab[:, :, 2] < 125).mean(axis=1) > 0.50
    # Use contiguous groups in the outer portion only.
    top = _longest_span(margin[:cap])
    base = _longest_span(margin[-cap:][::-1])
    first = top[1] if top[1] - top[0] > h * 0.035 else 0
    end = h - (base[1] if base[1] - base[0] > h * 0.035 else 0)
    best = None
    # Leave room for a lane at either end. Two internal dividers are the
    # minimum evidence for spacing. Smaller or ambiguous layouts go to YOLO.
    for pitch in range(max(12, w // 48), h // 3 + 1):
        smooth = cv2.blur(profile, (1, max(3, pitch // 9))).ravel()
        half = pitch // 2
        ridge = smooth[half:-half]
        # A rail should stand out from both channels and have narrower
        # shoulders than a broad patch of pale rock.
        strength = ridge - np.maximum(smooth[:-2 * half], smooth[2 * half:])
        shoulder = round(pitch * 0.28)
        sides = (smooth[half - shoulder:-half - shoulder] +
                 smooth[half + shoulder:shoulder - half]) / 2
        strength = np.minimum(strength, ridge - sides + 4)
        starts = np.flatnonzero(strength > 14) + half
        starts = starts[starts >= first + pitch * 0.92]
        scores = np.zeros(len(starts))
        offset = 0
        while starts.size:
            last = starts + offset
            valid = last < end - pitch * 0.92
            starts, last, scores = starts[valid], last[valid], scores[valid]
            contrast = strength[last - half]
            keep = contrast > 14
            starts, last = starts[keep], last[keep]
            scores = scores[keep] + np.minimum(contrast[keep], 85)
            if starts.size and offset and offset + 2 * pitch >= h * 0.5:
                # Prefer a centred sequence over one shifted onto the header or ruler.
                quality = scores - 58 * np.abs(starts + last - first - end) / pitch
                i = np.argmax(quality)
                quality *= pitch ** 0.60
                if best is None or quality[i] > best[0]:
                    best = quality[i], np.arange(starts[i], last[i] + 1, pitch), pitch
            offset += pitch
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
        if len(local) < 7:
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


def _run_extent(core, texture, lab, pitch, min_width, prediction):
    """Find supported ends without cutting the run at internal gaps or tags."""
    # Bare wood may have isolated scratches or knots. Require a neighbourhood
    # with sustained detail, relative to the stronger patches in this lane.
    strength = (core & (texture > 6)).sum(axis=0, dtype=np.float32) / pitch
    density = cv2.blur(strength, (1, round(0.4 * pitch))).ravel()
    threshold = max(0.045, 0.30 * np.percentile(density, 85))
    supported = density > threshold
    if prediction is not None:
        # A model mask can support smoother rock, but never a featureless floor.
        agreement = (prediction & core).sum(axis=0) > 0.20 * pitch
        supported |= agreement & (density > 0.65 * threshold)
    detail = core & (texture > 4) & supported
    columns = np.flatnonzero(detail.sum(axis=0) > 0.06 * pitch)
    if len(columns) < min_width:
        return None
    left, right = columns[0], columns[-1]
    # A dark wall or a knot in the wood can trigger the texture test. Near
    # either end, require a patch with lightness and colour typical of this row.
    light, _, yellow = np.median(lab[detail], axis=0)
    material = detail & (lab[:, :, 0] > 0.4 * light) & (lab[:, :, 2] < yellow + 10)
    density = cv2.blur(material.sum(axis=0, dtype=np.float32), (1, round(0.14 * pitch)))
    supported = np.flatnonzero(density.ravel() > 0.08 * pitch)
    # A long change in colour may be a different rock. Only refine the ends
    # when the stronger evidence is nearby.
    if supported.size:
        if left < supported[0] <= left + pitch / 2:
            left = supported[0]
        if right - pitch / 2 <= supported[-1] < right:
            right = supported[-1]
    return left, right


def _lane_masks(image, prediction):
    h, w = image.shape[:2]
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB).astype(np.float32)
    light = lab[:, :, 0]
    # Warm wood has higher Lab b* than most rock. Use relative contrast,
    # including on neutral dividers where brightness is the main signal.
    signal = light + 4 * (lab[:, :, 2] - 128)
    grid = _divider_grid(signal, lab)
    if grid is None:
        return None
    peaks, pitch = grid
    smooth = cv2.blur(signal, (max(3, pitch // 18), max(3, pitch // 25)))
    borders = _fit_dividers(smooth, peaks, pitch)
    if borders is None:
        return None
    top, bottom = borders[:, 0], borders[:, 1]
    # Estimate the width from continuous support across the rails.
    x = np.arange(w)
    middle = np.rint((top + bottom) / 2).astype(int)
    gaps = np.diff(middle, axis=0)
    spacing = np.median(gaps)
    if (middle.min() < pitch // 2 or middle.max() + pitch // 2 >= h or
            np.max(np.abs(gaps - pitch)) > 0.20 * pitch):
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
        if prediction is not None:
            # Relax the colour cutoff only on predicted rock inside this lane.
            threshold = np.where(prediction, np.maximum(threshold, rail - 12), threshold)
        rock = lane & (smooth < threshold) & (light > 0.14 * lane_value)
        interior = (y > start + pitch * 0.10) & (y < end - pitch * 0.10)
        core = interior & rock
        model_support = prediction is not None and (core & prediction).sum() > 0.45 * pitch**2
        min_width = 0.18 * (right - left)
        if model_support:
            min_width = min(min_width, 1.3 * pitch)
        if not core.any() or np.mean(texture[core] > 6) < (0.10 if model_support else 0.13):
            continue
        extent = _run_extent(core, texture, lab, pitch, min_width, prediction)
        if extent is None:
            continue
        run_left, run_right = extent
        rock &= (x >= run_left - rim) & (x <= run_right + rim)
        mask = cv2.morphologyEx(rock.astype(np.uint8), cv2.MORPH_CLOSE, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        _, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        keep = stats[:, cv2.CC_STAT_AREA] > 0.015 * pitch**2
        keep[0] = False
        mask = keep[labels] & lane
        if (mask.sum(axis=0) > pitch * 0.15).sum() >= min_width:
            runs.append(mask)
    return tray, runs


def detect_tray_rows(image, proposals=()):
    """Return thumbnail masks in source orientation, or None for an uncertain layout."""
    h, w = image.shape[:2]
    scale = min(1.0, 1280 / max(h, w))
    if min(h, w) * scale < 100:
        return None
    small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    prediction = None
    if proposals:
        prediction = np.zeros(small.shape[:2], dtype=np.uint8)
        for mask in proposals:
            prediction |= cv2.resize(mask, small.shape[1::-1], interpolation=cv2.INTER_NEAREST)
    vertical = h > w
    if vertical:
        small = cv2.transpose(small)
    aligned, transform = _deskew(small)
    if prediction is not None:
        if vertical:
            prediction = cv2.transpose(prediction)
        prediction = cv2.warpAffine(prediction, transform, aligned.shape[1::-1],
                                    flags=cv2.INTER_NEAREST).astype(bool)
    result = _lane_masks(aligned, prediction)
    if result is None:
        return None

    def restore(mask):
        mapped = cv2.warpAffine(mask.astype(np.uint8), transform, aligned.shape[1::-1],
                                flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP)
        return cv2.transpose(mapped) if vertical else mapped

    tray, runs = result
    return restore(tray), [restore(mask) for mask in runs]
