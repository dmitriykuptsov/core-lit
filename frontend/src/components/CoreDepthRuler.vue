<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { tr } from '../i18n/index.js'
import { translateLithology } from '../i18n/ru.js'
import { formatDepth } from '../intervals.js'

const props = defineProps({
  group: { type: Object, required: true },
  alt: { type: String, required: true },
  selected: [Number, String],
})
const emit = defineEmits(['select'])
const space = ref(null)
const available = ref({ width: 0, height: 0 })
const natural = ref(null)
const cursor = ref(null)
const hovered = ref(null)
let observer

onMounted(() => {
  observer = new ResizeObserver(([entry]) => { available.value = entry.contentRect })
  observer.observe(space.value)
})
onBeforeUnmount(() => observer?.disconnect())
watch(() => props.group.imageUrl, () => { natural.value = null })

function measureImage({ target }) {
  natural.value = { width: target.naturalWidth, height: target.naturalHeight }
}

const vertical = computed(() => {
  const axis = props.group.prediction?.axis
  return axis ? axis === 'vertical' : natural.value?.height > natural.value?.width
})

// Match the visible crop, excluding any blank space from fitting it inside the panel.
const crop = computed(() => {
  const { width, height } = available.value
  if (!natural.value) return { width, height }
  const scale = Math.min(width / natural.value.width, height / natural.value.height)
  return { width: natural.value.width * scale, height: natural.value.height * scale }
})
const axisLength = computed(() => vertical.value ? crop.value.height : crop.value.width)
const measured = computed(() => Number.isFinite(props.group.depthFrom) && Number.isFinite(props.group.depthTo)
  && props.group.depthTo > props.group.depthFrom)
const unit = computed(() => measured.value ? tr('м', 'm') : '%')
function label(position) {
  if (!measured.value) return String(Math.round(position * 100))
  return formatDepth(props.group.depthFrom + position * (props.group.depthTo - props.group.depthFrom))
}
function positionStyle(position, size) {
  const start = position * 100 + '%'
  const length = size == null ? undefined : size * 100 + '%'
  return vertical.value ? { top: start, height: length } : { left: start, width: length }
}

const ticks = computed(() => {
  const spacing = vertical.value ? 34 : Math.max(label(0).length, label(1).length, 7) * 7 + 16
  const span = measured.value ? props.group.depthTo - props.group.depthFrom : 100
  const target = Math.max(0.0001, span / Math.max(1, Math.floor(axisLength.value / spacing)))
  const magnitude = 10 ** Math.floor(Math.log10(target))
  const step = [1, 2, 5, 10].find(n => n * magnitude >= target) * magnitude
  const marks = [{ position: 0, text: label(0) }]
  for (let i = 1; i * step / 5 < span - step * 1e-8; i++) {
    const position = i * step / 5 / span
    const major = i % 5 === 0 && (1 - position) * axisLength.value >= spacing - 1
    marks.push({ position, text: major ? label(position) : '' })
  }
  marks.push({ position: 1, text: label(1) })
  return marks
})

const bands = computed(() => {
  const { depthFrom, depthTo, intervals, prediction } = props.group
  if (!measured.value && (intervals.length || props.group.removed?.length || prediction?.intervals_removed)) return []
  const rows = measured.value ? intervals : prediction?.bands || []
  return rows.flatMap((row, index) => {
    if (measured.value && (!Number.isFinite(row.depth_from) || !Number.isFinite(row.depth_to))) return []
    const start = measured.value ? (row.depth_from - depthFrom) / (depthTo - depthFrom) : row.position_from
    const end = measured.value ? (row.depth_to - depthFrom) / (depthTo - depthFrom) : row.position_to
    if (!(start >= 0 && end > start && end <= 1)) return []
    const number = String(index + 1).padStart(2, '0')
    const range = `${number} · ${label(start)} – ${label(end)} ${unit.value}`
    const pixels = (end - start) * axisLength.value
    return [{
      id: row.id, number, start, size: end - start,
      caption: !vertical.value && pixels > range.length * 6.5 + 12 ? range : pixels >= 22 ? number : '',
      text: `${range} · ${translateLithology(row.lithology)}`,
    }]
  })
})
const current = computed(() => bands.value.find(b => b.number === hovered.value) ||
  bands.value.find(b => b.id != null && b.id === props.selected))

function track(event) {
  const rect = event.currentTarget.getBoundingClientRect()
  const fraction = vertical.value ? (event.clientY - rect.top) / rect.height : (event.clientX - rect.left) / rect.width
  cursor.value = Math.max(0, Math.min(1, fraction))
}
</script>

<template>
  <div class="core-ruler" :class="{ vertical }">
    <div class="ruler-heading">
      <span>{{ measured ? tr('Глубина, м', 'Chuqurlik, m') : tr('Положение на керне, %', 'Kerndagi joylashuv, %') }}</span>
      <b>{{ cursor == null ? `${label(0)} – ${label(1)}` : label(cursor) }} {{ unit }}</b>
    </div>
    <div class="ruler-stage">
      <div ref="space" class="ruler-space">
        <div class="core-crop" :style="{ width: crop.width + 'px', height: crop.height + 'px' }"
          @pointermove="track" @pointerleave="cursor = null">
          <img :key="group.imageUrl" loading="lazy" :src="group.imageUrl" :alt="alt" @load="measureImage" />
          <template v-if="natural">
            <div class="depth-scale" aria-hidden="true">
              <span v-for="tick in ticks" :key="tick.position" class="depth-tick" :class="{ major: tick.text }" :style="positionStyle(tick.position)">
                <span v-if="tick.text">{{ tick.text }}</span>
              </span>
            </div>
            <component v-for="band in bands" :key="band.number" :is="band.id != null ? 'button' : 'span'"
              :type="band.id != null ? 'button' : undefined" class="interval-band"
              :class="{ active: current === band }" :style="positionStyle(band.start, band.size)"
              :aria-label="band.text" :title="band.text"
              @pointerenter="hovered = band.number" @pointerleave="hovered = null"
              @focus="hovered = band.number" @blur="hovered = null"
              @click="band.id != null && emit('select', band.id)">
              <span>{{ band.caption }}</span>
            </component>
            <i v-if="cursor != null" class="ruler-cursor" :style="positionStyle(cursor)"></i>
          </template>
        </div>
      </div>
    </div>
    <div class="ruler-detail">
      <span v-if="current">{{ current.text }}</span>
      <span v-else-if="!measured">{{ tr('Укажите глубины участка, чтобы увидеть шкалу в метрах.', 'Shkalani metrlarda ko‘rish uchun bo‘lak chuqurliklarini kiriting.') }}</span>
      <span v-else-if="bands.length">{{ tr('Выберите интервал на керне, чтобы открыть его описание.', 'Tavsifni ochish uchun kerndagi intervalni tanlang.') }}</span>
    </div>
  </div>
</template>

<style scoped>
.core-ruler { display: flex; flex-direction: column; height: 495px; padding: 14px; color: var(--core-marine); }
.ruler-heading { display: flex; align-items: baseline; justify-content: space-between; gap: 6px; font-size: 11px; flex-wrap: wrap; }
.ruler-heading b { font: 500 12px 'DM Mono', monospace; }
.ruler-stage { position: relative; flex: 1; }
.ruler-space { position: absolute; inset: 48px 3px 38px; display: grid; place-items: center; }
.vertical .ruler-space { inset: 16px 38px 16px 74px; }
.core-crop { position: relative; cursor: crosshair; }
.core-crop img { display: block; width: 100%; height: 100%; padding: 0; object-fit: contain; }
.depth-scale, .depth-tick, .depth-tick span, .interval-band, .interval-band span, .ruler-cursor { position: absolute; }
.depth-scale { inset: -5px 0 auto; height: 1px; background: var(--core-marine-mid); }
.depth-tick { bottom: 0; width: 1px; height: 5px; background: inherit; }
.depth-tick.major { height: 11px; }
.depth-tick span { bottom: 14px; font: 10px 'DM Mono', monospace; transform: translateX(-50%); }
.depth-tick:first-child span { transform: none; }
.depth-tick:last-child span { transform: translateX(-100%); }
.vertical .depth-scale { inset: 0 auto 0 -5px; width: 1px; height: auto; }
.vertical .depth-tick { right: 0; bottom: auto; height: 1px; width: 5px; }
.vertical .depth-tick.major { width: 11px; }
.vertical .depth-tick span { right: 14px; bottom: 0; transform: translateY(50%); }
.interval-band { top: 0; height: 100%; padding: 0; border: 0; border-inline: 1px solid #fff; background: transparent; color: #fff; }
button.interval-band { cursor: pointer; }
.interval-band span { inset: calc(100% + 5px) 0 auto; height: 24px; display: grid; place-items: center; border-radius: 4px; font: 500 10px 'DM Mono', monospace; background: var(--core-marine-mid); }
.interval-band:nth-child(even) span { background: var(--core-marine); }
.vertical .interval-band { left: 0; width: 100%; border: 0; border-block: 1px solid #fff; }
.vertical .interval-band span { inset: 0 auto 0 calc(100% + 5px); width: 26px; height: auto; }
.interval-band.active { outline: 2px solid var(--core-wine); outline-offset: -2px; }
.interval-band.active span { background: var(--core-wine); }
.ruler-cursor { pointer-events: none; top: 0; width: 1px; height: 100%; background: white; box-shadow: 0 0 0 1px #123b55aa; }
.vertical .ruler-cursor { left: 0; height: 1px; width: 100%; }
.ruler-detail { font-size: 11px; min-height: 30px; line-height: 1.4; overflow-wrap: anywhere; }
@media (max-width: 760px) { .core-ruler { height: 320px; padding: 10px; } }
</style>
