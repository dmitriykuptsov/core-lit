<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { tr } from '../i18n/index.js'
import { translateLithology } from '../i18n/ru.js'
import { coreRegions, regionLabel, rulerTicks } from '../intervals.js'

const props = defineProps({
  cores: { type: Array, required: true },
  activeGroup: Object,
  activeRegion: Object,
  selectionKey: Number,
})
const emit = defineEmits(['inspect', 'close'])
const viewport = ref(null)
const panel = ref(null)
const sizes = reactive(new Map())
const failed = reactive(new Set())
const scrollTop = ref(0)
const height = ref(600)
const width = ref(960)
const zoom = ref(1)
const diameter = computed(() => Math.round(Math.min(76, width.value * 0.15) * zoom.value))
let observer

onMounted(() => {
  observer = new ResizeObserver(([entry]) => {
    height.value = entry.contentRect.height
    width.value = entry.contentRect.width
  })
  observer.observe(viewport.value)
})
onBeforeUnmount(() => observer?.disconnect())

// Lay out every crop in a single image coordinate system, in detection order.
// Only the interval overlays and the ruler need separate hit targets and labels.
const runs = computed(() => {
  let top = 0
  return props.cores.map(group => {
    const image = sizes.get(group.imageUrl)
    const vertical = group.prediction?.axis ? group.prediction.axis === 'vertical' : image?.height > image?.width
    const ratio = image ? (vertical ? image.height / image.width : image.width / image.height) : 8
    const length = Math.max(1, Math.round(diameter.value * ratio))
    const run = { group, top, length, vertical, image, regions: coreRegions(group),
      ticks: rulerTicks(group, length) }
    top += length
    return run
  })
})
const total = computed(() => runs.value.reduce((sum, run) => sum + run.length, 0))
const visibleImages = computed(() => runs.value.filter(run => run.image ||
  (run.top < scrollTop.value + 2 * height.value && run.top + run.length > scrollTop.value - height.value)))

// Keep the same point on the topmost core visible when zooming, resizing or
// replacing estimated heights with measured heights after a long jump.
watch(runs, (current, previous) => {
  const index = previous.findIndex(run => run.top + run.length > scrollTop.value)
  const before = previous[index]
  const after = current[index]
  if (!after || after.group.id !== before.group.id ||
      (after.top === before.top && after.length === before.length)) return
  const position = (scrollTop.value - before.top) / before.length
  viewport.value.scrollTop = after.top + position * after.length
  scrollTop.value = viewport.value.scrollTop
}, { flush: 'post' })

function measure(url, event) {
  if (sizes.has(url)) return
  // Before assigning a display size the SVG image has the intrinsic crop bounds.
  const { width, height } = event.target.getBBox()
  if (width && height) {
    sizes.set(url, { width, height })
    return
  }
  // Some browsers leave unsized SVG image bounds empty until the next layout.
  const image = new Image()
  image.onload = () => sizes.set(url, { width: image.naturalWidth, height: image.naturalHeight })
  image.onerror = () => failed.add(url)
  image.src = url
}

const activeRun = computed(() => runs.value.find(run => run.group.id === props.activeGroup?.id))
const anchor = computed(() => {
  const run = activeRun.value
  const region = props.activeRegion
  if (!run || !region) return null
  const top = run.top - scrollTop.value
  const start = Math.max(0, top + region.start * run.length)
  const end = Math.min(height.value, top + region.end * run.length)
  if (start >= end) return null
  return { start: start * 100 / height.value, end: end * 100 / height.value }
})

function jump(event) {
  const run = runs.value[event.target.value]
  if (run) {
    viewport.value.scrollTop = run.top
    scrollTop.value = viewport.value.scrollTop
    emit('inspect', run.group, run.regions[0])
  }
  event.target.value = ''
}

function reveal() {
  const run = activeRun.value
  const region = props.activeRegion
  if (run && region) {
    viewport.value.scrollTop = run.top + run.length * (region.start + region.end) / 2 - height.value / 2
    panel.value?.focus({ preventScroll: true })
  }
}

watch(() => props.selectionKey, async () => {
  await nextTick()
  if (panel.value) {
    if (!anchor.value) reveal()
    panel.value.focus({ preventScroll: true })
  }
})

function close() {
  emit('close')
  viewport.value.querySelector('[aria-pressed="true"]')?.focus({ preventScroll: true })
}
</script>

<template>
  <div class="core-log" @keydown.esc="close">
    <header>
      <div>
        <h2>{{ tr('Колонка керна', 'Kern ustuni') }}</h2>
        <p>{{ tr('Нажмите на керн, чтобы изменить длину, глубину или литологию.', 'Uzunlik, chuqurlik yoki litologiyani o‘zgartirish uchun kernni bosing.') }}</p>
      </div>
      <div class="log-controls">
        <select :aria-label="tr('Перейти к керну', 'Kernga o‘tish')" @change="jump">
          <option value="">{{ tr('Перейти к керну', 'Kernga o‘tish') }}</option>
          <option v-for="(group, index) in cores" :key="group.id" :value="index">{{ group.label }}</option>
        </select>
        <button type="button" :disabled="zoom <= 0.25" :aria-label="tr('Уменьшить', 'Kichraytirish')" @click="zoom -= 0.25">−</button>
        <button type="button" :disabled="zoom >= 1.5" :aria-label="tr('Увеличить', 'Kattalashtirish')" @click="zoom += 0.25">+</button>
        <slot name="actions" />
      </div>
    </header>
    <div class="log-workspace" :class="{ editing: activeGroup }" :style="{ '--diameter': diameter + 'px' }">
      <div ref="viewport" class="log-scroll" tabindex="0" @scroll.passive="scrollTop = $event.target.scrollTop">
        <svg class="core-strip" role="img" :aria-label="tr('Керны в порядке распознавания', 'Aniqlash tartibidagi kernlar')"
          :width="diameter" :height="total">
          <image v-for="run in visibleImages" :key="run.group.id + run.group.imageUrl" :href="run.group.imageUrl"
            :width="run.image ? (run.vertical ? diameter : run.length) : undefined"
            :height="run.image ? (run.vertical ? run.length : diameter) : undefined"
            :visibility="run.image ? 'visible' : 'hidden'" preserveAspectRatio="none"
            :transform="run.vertical ? `translate(0 ${run.top})` : `translate(${diameter} ${run.top}) rotate(90)`"
            @load="measure(run.group.imageUrl, $event)" @error="failed.add(run.group.imageUrl)" />
        </svg>
        <div v-for="{ group, length, regions, ticks } in runs" :key="group.id" class="log-run"
          :data-core="group.coreSegmentId" :style="{ height: length + 'px' }">
          <div class="run-label">
            <b>{{ group.label }}</b>
            <span v-for="tick in ticks" :key="tick.position" class="log-tick" aria-hidden="true"
              :class="{ major: tick.text }" :style="{ top: tick.position * 100 + '%' }">
              <span v-if="tick.text">{{ tick.text }}</span>
            </span>
          </div>
          <span v-if="failed.has(group.imageUrl)" class="missing-image">{{ tr('Нет изображения', 'Tasvir yo‘q') }}</span>
          <button v-for="region in regions" :key="region.row ? 'band-' + region.index : 'gap-' + region.start"
            type="button" class="log-region" :class="{ gap: !region.row }"
            :aria-pressed="activeGroup?.id === group.id && activeRegion?.start === region.start && activeRegion?.end === region.end"
            :style="{ top: region.start * 100 + '%', bottom: (1 - region.end) * 100 + '%' }"
            :aria-label="[group.label, regionLabel(group, region, tr('м', 'm')), translateLithology(region.row?.lithology) || tr('Без классификации', 'Tasniflanmagan')].join(' · ')"
            @click="emit('inspect', group, region)">
            <span class="region-info">
              <span class="region-copy">
                <span>{{ regionLabel(group, region, tr('м', 'm')) }}</span>
                <strong>{{ translateLithology(region.row?.lithology) || tr('Без классификации', 'Tasniflanmagan') }}</strong>
              </span>
            </span>
          </button>
        </div>
      </div>
      <template v-if="activeGroup">
        <svg v-if="anchor" :key="'cone-' + selectionKey" class="region-cone" aria-hidden="true"
          viewBox="0 0 100 100" preserveAspectRatio="none"
          :style="{ transformOrigin: '0 ' + (anchor.start + anchor.end) / 2 + '%' }">
          <defs>
            <linearGradient id="cone-color">
              <stop stop-color="#761f34" stop-opacity=".27" />
              <stop offset="1" stop-color="#761f34" stop-opacity=".06" />
            </linearGradient>
          </defs>
          <path :d="`M0 ${anchor.start} L100 0 L100 100 L0 ${anchor.end} Z`" fill="url(#cone-color)"
            stroke="#761f34" stroke-width="1.4" vector-effect="non-scaling-stroke" />
        </svg>
        <aside ref="panel" :key="selectionKey" class="log-editor" tabindex="-1" :aria-label="activeGroup.label">
          <div class="editor-heading">
            <strong>{{ activeGroup.label }}</strong>
            <button v-if="activeRun && activeRegion && !anchor" type="button" @click="reveal">{{ tr('Показать', 'Ko‘rsatish') }}</button>
            <button type="button" class="dismiss" :aria-label="tr('Закрыть', 'Yopish')" @click="close">×</button>
          </div>
          <slot />
          <slot name="footer" />
        </aside>
      </template>
    </div>
    <slot v-if="!activeGroup" name="footer" />
  </div>
</template>

<style scoped>
.core-log { container-type: inline-size; color: var(--core-marine); }
header, .log-controls { display: flex; align-items: center; gap: 8px; }
.log-controls { flex-wrap: wrap; }
header { justify-content: space-between; flex-wrap: wrap; margin-bottom: 15px; }
h2 { margin: 0; font-size: 18px; }
p { margin: 5px 0 0; font-size: 12px; line-height: 1.5; color: #516d80; }
.log-controls > * { height: 34px; border: 1px solid var(--core-line); border-radius: 9px; color: var(--core-marine); background: white; cursor: pointer; }
.log-controls button { width: 34px; font-size: 18px; }
.log-controls select { padding: 0 9px; font-size: 12px; }
.log-controls button:disabled { opacity: .45; cursor: default; }
.log-workspace {
  --lead: clamp(150px, 22cqw, 260px);
  --edge: calc(var(--lead) + var(--diameter));
  --panel: min(48cqw, 500px);
  --inset: 14px;
  position: relative; height: clamp(550px, 74vh, 780px); overflow: hidden;
  background: #f2f6f8; border-radius: 14px; border: 1px solid var(--core-line);
}
.log-scroll { position: absolute; inset: 0; overflow-y: auto; overflow-x: hidden; overflow-anchor: none; scrollbar-width: thin; }
.log-run { position: relative; }
.core-strip { position: absolute; top: 0; left: var(--lead); background: #d5e0e6; pointer-events: none; }
.run-label { position: relative; width: var(--lead); height: 100%; padding-right: 88px; text-align: right; box-shadow: inset 0 1px #bcced8; font: 12px 'DM Mono', monospace; }
.run-label b { display: block; position: sticky; top: 0; line-height: 30px; }
.log-tick { position: absolute; right: 0; width: 5px; height: 1px; background: #91a9b6; }
.log-tick.major { width: 11px; background: var(--core-marine-mid); }
.log-tick span { position: absolute; right: 15px; font-size: 10px; transform: translateY(-50%); }
.log-tick:first-of-type span { transform: translateY(2px); }
.log-tick:last-of-type span { transform: translateY(calc(-100% - 2px)); }
.log-tick:last-of-type { top: auto !important; bottom: 0; }
.missing-image { position: absolute; top: 20px; left: var(--lead); width: var(--diameter); text-align: center; font-size: 11px; overflow-wrap: anywhere; }
.log-region { position: absolute; left: var(--lead); right: 0; display: block; border: 0; padding: 0 0 0 var(--diameter); text-align: left; color: var(--core-marine); background: transparent; font: 13px 'DM Sans', sans-serif; cursor: pointer; }
.log-region::before { content: ''; position: absolute; inset: 0 0 0 var(--diameter); border-top: 1px solid var(--core-line); border-left: 3px solid var(--core-marine-mid); background: linear-gradient(90deg, #fff, #f7fafb); }
.log-region:first-of-type::before { border-top-color: #bcced8; }
.log-region.gap::before { border-left-color: #a7bbc6; }
.log-region:hover::before, .log-region:focus-visible::before { border-left-color: var(--core-wine); background: var(--core-wine-soft); }
.log-region:hover, .log-region:focus-visible { box-shadow: inset 0 0 0 2px var(--core-wine); }
.region-info { position: absolute; inset: 0 0 0 var(--diameter); container-type: size; overflow: clip; }
.region-copy { display: block; position: sticky; top: 0; padding: 14px 18px; }
.region-copy > span, .region-info strong { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.region-copy strong { font-size: 15px; }
.region-copy > span { font: 12px 'DM Mono', monospace; color: #526f80; margin-bottom: 4px; }
@container (height < 54px) { .region-copy { padding-block: 0; } .region-copy > span { display: none; } .region-info strong { line-height: 100cqh; } }
@container (height < 18px) { .region-info strong { display: none; } }

.log-region::after { content: ''; pointer-events: none; position: absolute; inset: 0 auto 0 0; width: var(--diameter); box-sizing: border-box; border-top: 1px solid #ffffffa8; }
.log-region.gap::after { border-top-style: dashed; }
.editing .log-region { right: auto; width: var(--diameter); padding: 0; }
.editing .log-region::before, .editing .region-info { display: none; }
.editing .log-region:not([aria-pressed=true]):not(:hover)::after { background: #123b5526; }
.log-region[aria-pressed=true]::after { border: 2px solid var(--core-wine); box-shadow: inset 0 0 0 1px white; }
.region-cone {
  position: absolute; pointer-events: none; left: var(--edge); top: 0; height: 100%;
  width: calc(100% - var(--edge) - var(--panel) - var(--inset));
  animation: fan-out 380ms cubic-bezier(.2,.75,.25,1) both;
}
.log-editor {
  position: absolute; inset: 0 var(--inset) 0 auto; width: var(--panel);
  display: flex; flex-direction: column; background: white; outline: none;
  border-left: 2px solid var(--core-wine); box-shadow: 6px 0 16px #123b5512;
  animation: unfold 310ms 130ms cubic-bezier(.2,.75,.25,1) both;
}
.editor-heading { display: flex; align-items: center; gap: 8px; padding: 12px 16px; border-bottom: 1px solid var(--core-line); }
.editor-heading strong { flex: 1; font-size: 15px; }
.editor-heading button { background: var(--core-marine-soft); color: var(--core-marine); border: none; padding: 6px; font-size: 12px; cursor: pointer; border-radius: 8px; }
.editor-heading .dismiss { font-size: 20px; width: 32px; height: 32px; line-height: 18px; }
@keyframes fan-out { from { transform: scale(.01,.08); } to { transform: scale(1); } }
@keyframes unfold {
  from { clip-path: polygon(0 0, 0 36%, 0 64%, 0 100%); }
  to { clip-path: polygon(0 0, 100% 0, 100% 100%, 0 100%); }
}
@media (prefers-reduced-motion: reduce) { .region-cone, .log-editor { animation: none; } }
@container (width < 750px) {
  .log-workspace { --lead: 85px; --panel: min(55cqw, 360px); }
  .run-label { padding: 0; }
  .run-label b { font-size: 10px; writing-mode: vertical-rl; padding-block: 3px; padding-inline: 7px; line-height: 16px; }
  .log-tick span { font-size: 9px; right: 12px; }
}
@container (width < 540px) {
  .log-workspace { --lead: 54px; --panel: calc(100% - var(--edge) - 34px); --inset: 10px; height: clamp(480px, 72vh, 690px); }
  .run-label b { line-height: 12px; padding-block: 0; }
  .editing .run-label b { display: none; }
  .log-tick span { font-size: 8px; }
  .region-copy { padding-inline: 8px; }
  .region-copy strong { font-size: 12px; }
  .editor-heading { padding: 8px; flex-wrap: wrap; }
}
</style>
