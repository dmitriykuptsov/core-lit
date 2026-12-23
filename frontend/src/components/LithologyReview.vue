<script setup>
import { computed, ref, watch } from 'vue'
import JoinedCoreLog from './JoinedCoreLog.vue'
import CoreMeasurements from './CoreMeasurements.vue'
import LithologyIntervalEditor from './LithologyIntervalEditor.vue'
import { coreRegions, firstGap, formatDepth, hasDepths, regionLabel } from '../intervals.js'
import { localizeMessage, tr } from '../i18n/index.js'
import { translateLithology } from '../i18n/ru.js'

const props = defineProps({
  groups: { type: Array, required: true },
  lithologyClasses: { type: Array, default: () => [] },
  dirtyCount: { type: Number, default: 0 },
  saving: Boolean,
  savingSegmentId: [Number, String],
  measurementError: Object,
  busy: Boolean,
  error: { type: String, default: '' },
  exporting: Boolean,
  saveMessage: { type: String, default: '' },
})
const emit = defineEmits(['update-interval', 'add-interval', 'remove-interval', 'save-measurements', 'save', 'export'])
const cores = computed(() => props.groups.filter(group => group.coreSegmentId != null))
const unassigned = computed(() => props.groups.find(group => group.coreSegmentId == null))
const hasIntervals = computed(() => props.groups.some(group => group.intervals.length))
const locked = computed(() => props.busy || props.saving)
const selection = ref(null)
const selectionKey = ref(0)
const splitDepth = ref(null)
let nextDraftId = 0

const group = computed(() => props.groups.find(item => item.id === selection.value?.groupId))
const regions = computed(() => group.value ? coreRegions(group.value) : [])
// Keep the editor mounted while a depth field is temporarily blank. When a
// draft is saved its server ID replaces the temporary one at the same depth.
const selectedRow = computed(() => {
  const current = selection.value
  if (!group.value || current.id == null) return null
  const rows = group.value.intervals
  return rows.find(row => row.id === current.id) ||
    (current.draft && rows.find(row => row.depth_from === current.start))
})
const region = computed(() => {
  if (!group.value || group.value.coreSegmentId == null) return null
  if (selectedRow.value && hasDepths(group.value)) {
    return regions.value.find(item => item.row?.id === selectedRow.value.id)
  }
  return regions.value.find(item => item.start <= selection.value.position && item.end > selection.value.position)
})
const row = computed(() => selectedRow.value || (region.value?.row?.id != null ? region.value.row : null))
const canSplit = computed(() => row.value && Number.isFinite(splitDepth.value) &&
  splitDepth.value > row.value.depth_from && splitDepth.value < row.value.depth_to)

// Saving depths can turn a model band into an editable interval. Follow its
// new ID so clearing a depth input temporarily does not close the editor.
watch(row, interval => {
  if (interval && selection.value.id == null) selection.value.id = interval.id
})

watch(() => props.saving, saving => {
  if (!saving && !props.dirtyCount && selection.value?.draft && selectedRow.value) {
    selection.value.id = selectedRow.value.id
    selection.value.draft = false
  }
})

function selectRow(target, interval, position = 0.5) {
  splitDepth.value = null
  selection.value = {
    groupId: target.id, id: interval?.id, draft: interval?._isNew, start: interval?.depth_from, position,
  }
  selectionKey.value++
}

function inspect(target, part) {
  const interval = hasDepths(target) ? part.row : target.intervals[0]
  selectRow(target, interval, (part.start + part.end) / 2)
}

function update(edit) {
  if (edit.field === 'depth_from') selection.value.start = edit.value
  emit('update-interval', edit)
}

function create(start, end, splitFrom) {
  const id = 'draft-' + ++nextDraftId
  const target = group.value
  emit('add-interval', { id, coreSegmentId: target.coreSegmentId, start, end, splitFrom })
  selectRow(target, { id, depth_from: start, _isNew: true })
}

function add() {
  const target = group.value
  const part = region.value
  // Use the exact endpoints of the clicked gap, including gaps after the first.
  if (hasDepths(target) && part && !part.row) {
    const index = regions.value.indexOf(part)
    create(regions.value[index - 1]?.row?.depth_to ?? target.depthFrom,
      regions.value[index + 1]?.row?.depth_from ?? target.depthTo)
    return
  }
  const gap = firstGap(target)
  if (gap) create(gap.start, gap.end)
  else if (row.value) splitDepth.value = Number(((row.value.depth_from + row.value.depth_to) / 2).toFixed(4))
}

function remove() {
  const interval = row.value
  const part = region.value
  selectRow(group.value, null, part ? (part.start + part.end) / 2 : 0.5)
  emit('remove-interval', interval)
}

function restore(interval) {
  selectRow(group.value, interval)
  emit('update-interval', { id: interval.id, field: '_removed', value: false })
}
</script>

<template>
  <section class="lithology-review">
    <JoinedCoreLog :cores="cores" :active-group="group" :active-region="region" :selection-key="selectionKey"
      @inspect="inspect" @close="selection = null">
      <template #actions>
        <button v-if="hasIntervals" type="button" class="export" :disabled="exporting || locked || dirtyCount > 0" @click="emit('export')">
          {{ exporting ? tr('Подготовка файла…', 'Fayl tayyorlanmoqda…') : tr('Скачать Excel', 'Excel faylini yuklab olish') }} ↓
        </button>
        <button v-if="unassigned" type="button" class="unassigned" @click="selectRow(unassigned, unassigned.intervals[0])">
          {{ unassigned.label }}
        </button>
      </template>
      <fieldset v-if="group" class="editing-fields" :disabled="locked">
        <CoreMeasurements v-if="group.coreSegmentId != null" compact :core-id="group.coreSegmentId"
          :draft="group.measurements" :saving="savingSegmentId === group.coreSegmentId"
          :dirty-intervals="dirtyCount > 0" :error="measurementError" @save="emit('save-measurements', $event)" />
        <div class="interval-actions">
          <select v-if="group.intervals.length" :value="row?.id ?? ''" :aria-label="tr('Интервал', 'Interval')"
            @change="selectRow(group, group.intervals.find(item => String(item.id) === $event.target.value))">
            <option v-if="!row" disabled value="">{{ tr('Выберите интервал', 'Intervalni tanlang') }}</option>
            <option v-for="(item, index) in group.intervals" :key="item.id" :value="item.id">
              {{ index + 1 }} · {{ formatDepth(item.depth_from) }} – {{ formatDepth(item.depth_to) }} {{ tr('м', 'm') }}
            </option>
          </select>
          <button v-if="group.coreSegmentId != null" type="button" class="add-interval-button" @click="add">
            ＋ {{ tr('Добавить интервал', 'Interval qo‘shish') }}
          </button>
        </div>
        <form v-if="splitDepth !== null && row" class="split-interval" @submit.prevent="canSplit && create(splitDepth, row.depth_to, row.id)">
          <b>{{ tr('Керн размечен полностью. Укажите глубину разделения.', 'Kern to‘liq belgilangan. Ajratish chuqurligini kiriting.') }}</b>
          <label>{{ tr('Глубина, м', 'Chuqurlik, m') }}<input v-model.number="splitDepth" type="number" step="any" required /></label>
          <button type="submit" class="add-interval-button" :disabled="!canSplit">{{ tr('Разделить', 'Ajratish') }}</button>
          <button type="button" class="cancel-split" @click="splitDepth = null">{{ tr('Отмена', 'Bekor qilish') }}</button>
        </form>
        <LithologyIntervalEditor v-if="row" :key="row.id" :interval="row" :index="group.intervals.indexOf(row)"
          :lithology-classes="lithologyClasses" @update="update" @remove="remove" />
        <div v-else-if="region" class="region-summary">
          <span>{{ regionLabel(group, region, tr('м', 'm')) }}</span>
          <h3>{{ translateLithology(region.row?.lithology) || tr('Без классификации', 'Tasniflanmagan') }}</h3>
          <p v-if="region.row?.confidence != null">{{ tr('Прогноз модели', 'Model bashorati') }} · {{ (region.row.confidence * 100).toFixed(1) }}%</p>
          <p v-if="!hasDepths(group)">{{ tr('Сохраните глубины керна в измерениях, чтобы связать интервалы с изображением.', 'Intervallarni tasvir bilan bog‘lash uchun kern chuqurliklarini o‘lchovlarda saqlang.') }}</p>
          <p v-else>{{ tr('Добавьте интервал для этого участка.', 'Bu qism uchun interval qo‘shing.') }}</p>
        </div>
        <div v-for="item in group.removed" :key="item.id" class="removed-interval">
          <span>{{ tr('К удалению', 'O‘chiriladi') }} · {{ formatDepth(item.depth_from) }} – {{ formatDepth(item.depth_to) }} {{ tr('м', 'm') }}</span>
          <button type="button" class="add-interval-button" @click="restore(item)">{{ tr('Вернуть', 'Tiklash') }}</button>
        </div>
      </fieldset>
      <template #footer>
        <p v-if="error" class="interval-error" role="alert">{{ localizeMessage(error) }}</p>
        <div v-if="group || dirtyCount || saveMessage" class="review-actions">
          <span role="status">{{ dirtyCount ? tr(`Не сохранено изменений: ${dirtyCount}`, `${dirtyCount} ta o‘zgarish saqlanmagan`) : localizeMessage(saveMessage) }}</span>
          <button v-if="group || dirtyCount" type="button" class="primary-button" :disabled="!dirtyCount || locked" @click="emit('save')">
            {{ saving ? tr('Сохранение…', 'Saqlanmoqda…') : tr('Сохранить исправления', 'Tuzatishlarni saqlash') }} <span>↗</span>
          </button>
        </div>
      </template>
    </JoinedCoreLog>
  </section>
</template>

<style scoped>
.lithology-review { margin-top: 24px; padding: 20px; background: white; border: 1px solid var(--core-line); border-radius: 16px; }
.editing-fields { flex: 1; margin: 0; padding: 16px; min-width: 0; min-height: 0; overflow-y: auto; border: none; scrollbar-width: thin; }
.interval-actions, .review-actions { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.interval-actions { margin-bottom: 14px; }
.interval-actions select { flex: 1 1 140px; min-width: 0; width: 100%; color: var(--core-marine); padding: 9px 6px; border: 1px solid var(--core-line); border-radius: 9px; font-size: 12px; }
.interval-actions button { flex: 1 1 auto; font-size: 12px; min-height: 36px; }
.log-controls .unassigned, .log-controls .export { width: auto; padding: 0 12px; font-size: 12px; }
.log-controls .export { color: white; background: var(--core-marine); }
.log-controls .export:disabled { opacity: .5; }
.split-interval { border-radius: 10px; margin-bottom: 12px; align-items: end; }
.cancel-split { background: transparent; color: var(--core-wine); border: 0; cursor: pointer; justify-self: start; }
.region-summary { font-size: 13px; line-height: 1.6; padding: 16px 0; }
.region-summary h3 { margin: 5px 0; }
.review-actions { padding: 12px 14px; border-top: 1px solid var(--core-line); }
.review-actions > span { flex: 1; text-align: right; font-size: 12px; color: var(--core-marine-mid); }
.interval-error { margin-top: 12px; }
@media (max-width: 680px) {
  .lithology-review { padding: 10px; }
  .editing-fields { padding: 8px; }
  .review-actions { padding: 8px; gap: 6px; }
  .review-actions > span { text-align: left; }
  .review-actions > span:empty { display: none; }
  .review-actions button { width: 100%; justify-content: space-between; }
  .split-interval { grid-template-columns: 1fr; }
}
</style>
