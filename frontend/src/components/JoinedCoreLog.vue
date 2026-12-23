<script setup>
import { computed, nextTick, reactive, ref } from 'vue'
import { tr } from '../i18n/index.js'
import { translateLithology } from '../i18n/ru.js'
import { coreRegions, regionLabel, rulerTicks } from '../intervals.js'

const props = defineProps({ cores: { type: Array, required: true } })
const emit = defineEmits(['inspect'])
const viewport = ref(null)
const sizes = reactive(new Map())
const diameter = ref(60)
const runs = computed(() => props.cores.map(group => {
  const image = sizes.get(group.imageUrl)
  const vertical = group.prediction?.axis ? group.prediction.axis === 'vertical' : image?.height > image?.width
  const ratio = image ? (vertical ? image.height / image.width : image.width / image.height) : 8
  const length = Math.round(diameter.value * ratio)
  return { group, vertical, length, regions: coreRegions(group), ticks: image ? rulerTicks(group, length, true) : [] }
}))

function measure(url, { target }) {
  sizes.set(url, { width: target.naturalWidth, height: target.naturalHeight })
}

function jump(event) {
  const container = viewport.value
  const run = container.children[event.target.value]
  if (run) container.scrollTop = run.offsetTop
  event.target.value = ''
}

async function zoom(delta) {
  const container = viewport.value
  const run = [...container.children].find(item => item.offsetTop + item.offsetHeight > container.scrollTop)
  const position = run && (container.scrollTop - run.offsetTop) / run.offsetHeight
  diameter.value += delta
  await nextTick()
  if (run) container.scrollTop = run.offsetTop + position * run.offsetHeight
}

function className(region) {
  return translateLithology(region.row?.lithology) || tr('Без классификации', 'Tasniflanmagan')
}
</script>

<template>
  <section class="core-log" aria-labelledby="log-title">
    <header>
      <div>
        <h2 id="log-title">{{ tr('Колонка керна', 'Kern ustuni') }}</h2>
        <p>{{ tr('Участки соединены в порядке распознавания. Нажмите на керн, чтобы открыть описание.', 'Bo‘laklar aniqlash tartibida birlashtirilgan. Tavsifni ko‘rish uchun kernni bosing.') }}</p>
      </div>
      <div class="log-controls">
        <select :aria-label="tr('Перейти к керну', 'Kernga o‘tish')" @change="jump">
          <option value="">{{ tr('Перейти к керну', 'Kernga o‘tish') }}</option>
          <option v-for="(group, index) in cores" :key="group.id" :value="index">{{ group.label }}</option>
        </select>
        <button type="button" :disabled="diameter <= 30" :aria-label="tr('Уменьшить', 'Kichraytirish')" @click="zoom(-15)">−</button>
        <button type="button" :disabled="diameter >= 120" :aria-label="tr('Увеличить', 'Kattalashtirish')" @click="zoom(15)">+</button>
      </div>
    </header>
    <div ref="viewport" class="log-scroll" tabindex="0" :style="{ '--diameter': diameter + 'px' }">
      <div v-for="{ group, vertical, length, regions, ticks } in runs" :key="group.id"
        class="log-run" :data-core="group.coreSegmentId" :style="{ '--length': length + 'px' }">
        <div class="run-label">
          <b>{{ group.label }}</b>
          <span v-for="tick in ticks" :key="tick.position" class="log-tick" aria-hidden="true"
            :class="{ major: tick.text }" :style="{ top: tick.position * 100 + '%' }">
            <span v-if="tick.text">{{ tick.text }}</span>
          </span>
        </div>
        <div class="log-image">
          <img loading="lazy" :alt="group.label" :src="group.imageUrl" :class="{ rotated: !vertical }"
            @load="measure(group.imageUrl, $event)" />
        </div>
        <button v-for="region in regions" :key="region.row ? 'band-' + region.index : 'gap-' + region.start" type="button" class="log-region"
          :class="{ gap: !region.row }"
          :style="{ top: region.start * 100 + '%', bottom: (1 - region.end) * 100 + '%' }"
          :aria-label="[group.label, regionLabel(group, region, tr('м', 'm')), className(region)].join(' · ')"
          @click="emit('inspect', group, region)">
          <span class="region-info">
            <span class="region-copy">
              <span>{{ regionLabel(group, region, tr('м', 'm')) }}</span>
              <strong>{{ className(region) }}</strong>
            </span>
          </span>
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.core-log { margin-top: 24px; padding: 20px; border: 1px solid var(--core-line); border-radius: 16px; color: var(--core-marine); background: white; }
header, .log-controls { display: flex; align-items: center; gap: 8px; }
header { justify-content: space-between; flex-wrap: wrap; margin-bottom: 15px; }
h2 { margin: 0; font-size: 18px; }
p { margin: 5px 0 0; font-size: 12px; line-height: 1.5; color: #516d80; }
.log-controls > * { height: 34px; border: 1px solid var(--core-line); border-radius: 9px; color: var(--core-marine); background: white; cursor: pointer; }
.log-controls button { width: 34px; font-size: 18px; }
.log-controls select { padding: 0 9px; font-size: 12px; }
.log-controls button:disabled { opacity: .45; cursor: default; }
.log-scroll { position: relative; max-height: min(65vh, 640px); overflow-y: auto; border: 1px solid var(--core-line); border-radius: 12px; background: #f3f7f9; }
.log-run { position: relative; height: var(--length); --lead: 32%; }
.run-label { position: relative; width: var(--lead); height: 100%; padding-right: 88px; text-align: right; box-shadow: inset 0 1px #bcced8; font: 12px 'DM Mono', monospace; }
.run-label b { display: block; position: sticky; top: 0; line-height: 30px; }
.log-tick { position: absolute; right: 0; width: 5px; height: 1px; background: #91a9b6; }
.log-tick.major { width: 11px; background: var(--core-marine-mid); }
.log-tick span { position: absolute; right: 15px; font-size: 10px; transform: translateY(-50%); }
.log-tick:first-of-type span { transform: translateY(2px); }
.log-tick:last-of-type span { transform: translateY(calc(-100% - 2px)); }
.log-tick:last-of-type { top: auto !important; bottom: 0; }
.log-image { position: absolute; left: var(--lead); top: 0; width: var(--diameter); height: 100%; overflow: hidden; background: #dfe8ed; }
.log-image img { display: block; width: 100%; height: 100%; }
/* The classifier reads horizontal images from the left. Rotate that end to the top. */
.log-image img.rotated { width: var(--length); height: var(--diameter); transform-origin: 0 0; transform: translateX(var(--diameter)) rotate(90deg); }
.log-region { position: absolute; left: var(--lead); right: 0; display: block; border: 0; padding: 0 0 0 var(--diameter); text-align: left; color: var(--core-marine); background: transparent; font: 13px 'DM Sans', sans-serif; cursor: pointer; }
.log-region::before { content: ''; position: absolute; inset: 0 0 0 var(--diameter); border-top: 1px solid var(--core-line); border-left: 3px solid var(--core-marine-mid); background: white; }
.log-region:first-of-type::before { border-top-color: #bcced8; }
.log-region.gap::before { border-left-color: #a7bbc6; }
.log-region:hover::before, .log-region:focus-visible::before { border-left-color: var(--core-wine); background: var(--core-wine-soft); }
.log-region:hover, .log-region:focus-visible { box-shadow: inset 0 0 0 2px var(--core-wine); }
.region-info { position: absolute; inset: 0 0 0 var(--diameter); container-type: size; overflow: clip; }
.region-copy { display: block; position: sticky; top: 0; padding: 12px 14px; }
.region-copy > span, .region-info strong { display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.region-copy > span { font: 11px 'DM Mono', monospace; color: #526f80; margin-bottom: 4px; }
@container (height < 54px) { .region-copy { padding-block: 0; } .region-copy > span { display: none; } .region-info strong { line-height: 100cqh; } }
@container (height < 18px) { .region-info strong { display: none; } }
@media (max-width: 640px) {
  .core-log { padding: 12px; }
  .log-run { --lead: 23%; }
  .run-label { font-size: 10px; padding-right: 12px; }
  .log-tick span { display: none; }
  .region-copy { padding-inline: 7px; font-size: 11px; }
  .region-copy > span { font-size: 10px; }
}
</style>
