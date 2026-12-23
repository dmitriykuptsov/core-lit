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
