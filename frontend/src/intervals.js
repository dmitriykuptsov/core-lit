export function formatDepth(value) {
  if (!Number.isFinite(value)) return '—'
  return value.toFixed(4).replace(/(\.\d{2}\d*?)0+$/, '$1')
}

// Return the first uncovered range, or null if adding requires a split.
export function firstGap({ intervals, depthFrom, depthTo }) {
  let start = depthFrom ?? ''
  const ordered = intervals.filter(row => Number.isFinite(row.depth_from) && row.depth_to > row.depth_from)
    .sort((a, b) => a.depth_from - b.depth_from)
  for (const row of ordered) {
    if (start !== '' && row.depth_from > start) return { start, end: row.depth_from }
    start = Math.max(start, row.depth_to)
  }
  if (depthTo != null && start >= depthTo) return null
  return { start, end: depthTo ?? '' }
}

export function hasDepths(group) {
  return Number.isFinite(group.depthFrom) && Number.isFinite(group.depthTo) && group.depthTo > group.depthFrom
}

// Positions increase along the classifier axis. Keep gaps clickable without
// reintroducing model results that the reviewer has already removed.
export function coreRegions(group) {
  const { depthFrom, depthTo, intervals, prediction } = group
  const measured = hasDepths(group)
  const showPrediction = !intervals.length && !group.removed?.length && !prediction?.intervals_removed
  const rows = measured ? intervals : (showPrediction && prediction?.bands) || []
  const regions = []
  for (const [index, row] of rows.entries()) {
    if (measured && (!Number.isFinite(row.depth_from) || !Number.isFinite(row.depth_to))) continue
    const start = measured ? (row.depth_from - depthFrom) / (depthTo - depthFrom) : row.position_from
    const end = measured ? (row.depth_to - depthFrom) / (depthTo - depthFrom) : row.position_to
    if (!(start >= 0 && end > start && end <= 1)) continue
    regions.push({ start, end, row, index })
  }
  regions.sort((a, b) => a.start - b.start)
  let cursor = 0
  const parts = []
  for (const region of regions) {
    if (region.start > cursor) parts.push({ start: cursor, end: region.start })
    parts.push(region)
    cursor = Math.max(cursor, region.end)
  }
  if (cursor < 1) parts.push({ start: cursor, end: 1 })
  return parts
}

export function positionLabel(group, position) {
  if (!hasDepths(group)) return String(Number((position * 100).toFixed(2)))
  return formatDepth(group.depthFrom + position * (group.depthTo - group.depthFrom))
}

export function regionLabel(group, region, metre) {
  const unit = hasDepths(group) ? metre : '%'
  return `${positionLabel(group, region.start)} – ${positionLabel(group, region.end)} ${unit}`
}

export function rulerTicks(group, axisLength, vertical) {
  const label = position => positionLabel(group, position)
  const spacing = vertical ? 34 : Math.max(label(0).length, label(1).length, 7) * 7 + 16
  const span = hasDepths(group) ? group.depthTo - group.depthFrom : 100
  const target = Math.max(0.0001, span / Math.max(1, Math.floor(axisLength / spacing)))
  const magnitude = 10 ** Math.floor(Math.log10(target))
  const step = [1, 2, 5, 10].find(n => n * magnitude >= target) * magnitude
  const marks = [{ position: 0, text: label(0) }]
  for (let i = 1; i * step / 5 < span - step * 1e-8; i++) {
    const position = i * step / 5 / span
    const major = i % 5 === 0 && (1 - position) * axisLength >= spacing - 1
    marks.push({ position, text: major ? label(position) : '' })
  }
  marks.push({ position: 1, text: label(1) })
  return marks
}
