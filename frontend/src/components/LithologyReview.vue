<script setup>
import { computed, nextTick, ref } from 'vue'
import JoinedCoreLog from './JoinedCoreLog.vue'
import CoreRegionDialog from './CoreRegionDialog.vue'
import CoreDepthRuler from './CoreDepthRuler.vue'
import { firstGap, formatDepth } from '../intervals.js'
import LithologyIntervalEditor from './LithologyIntervalEditor.vue'
import { localizeMessage, locale, tr } from '../i18n/index.js'

const props = defineProps({
  cores: Array,
  groups: { type: Array, default: () => [] },
  job: { type: Object, required: true },
  lithologyClasses: { type: Array, default: () => [] },
  dirtyCount: { type: Number, default: 0 },
  saving: Boolean,
  busy: Boolean,
  error: { type: String, default: '' },
  exporting: Boolean,
  saveMessage: { type: String, default: '' },
})
const emit = defineEmits(['show-core', 'update-interval', 'add-interval', 'remove-interval', 'save', 'export'])
const hasIntervals = computed(() => props.job.intervals?.length || props.groups.some(group => group.intervals.length))

const coresInOrder = computed(() => props.cores ?? props.groups.filter(group => group.coreSegmentId != null))
const selected = ref(null)
const inspection = ref(null)

function inspect(group, region) {
  selected.value = region.row?.id ?? null
  inspection.value = { group, region }
}

async function editSelected() {
  const { group, region } = inspection.value
  inspection.value = null
  const index = coresInOrder.value.findIndex(core => core.id === group.id)
  if (index < 0) return
  emit('show-core', index)
  await nextTick()
  selectInterval(region.row.id)
}

const split = ref(null)
const saveGroupId = ref(null)
const splitRow = computed(() => props.groups.find(group => group.id === split.value?.groupId)
  ?.intervals.find(row => row.id === split.value.id))
const canSplit = computed(() => splitRow.value && split.value.depth > splitRow.value.depth_from && split.value.depth < splitRow.value.depth_to)
let nextDraftId = 0

function selectInterval(id) {
  selected.value = id
  const card = document.getElementById('interval-' + id)
  card?.focus({ preventScroll: true })
  card?.scrollIntoView({ block: 'nearest' })
}

function chooseSplit(group, row) {
  split.value = {
    groupId: group.id, id: row.id,
    depth: Number(((row.depth_from + row.depth_to) / 2).toFixed(4)),
  }
}

function addInterval(group, range = firstGap(group)) {
  if (!range) {
    // Model results can already fill the entire run. Let the reviewer choose the cut.
    const row = group.intervals.find(item => item.id === selected.value) || group.intervals[0]
    chooseSplit(group, row)
    return
  }
  split.value = null
  const id = 'draft-' + ++nextDraftId
  emit('add-interval', { id, coreSegmentId: group.coreSegmentId, ...range })
  nextTick(() => selectInterval(id))
}

function splitInterval(group) {
  if (!canSplit.value) return
  addInterval(group, { start: split.value.depth, end: splitRow.value.depth_to, splitFrom: splitRow.value.id })
}

function save(group) {
  split.value = null
  saveGroupId.value = group.id
  emit('save')
}

function plural(count, one, few, many, uzbekLabel) {
  if (locale.value === 'uz') return `ta ${uzbekLabel}`
  const n = Math.abs(count) % 100
  const last = n % 10
  if (n > 10 && n < 20) return many
  if (last > 1 && last < 5) return few
  if (last === 1) return one
  return many
}
</script>

<template>
  <JoinedCoreLog v-if="coresInOrder.length" :cores="coresInOrder" @inspect="inspect" />
  <CoreRegionDialog v-if="inspection" v-bind="inspection" @close="inspection = null" @edit="editSelected" />
  <section v-if="hasIntervals" class="lithology-export-toolbar" :aria-label="tr('Экспорт литологии', 'Litologiyani eksport qilish')">
    <div>
      <span class="section-kicker">{{ tr('ТАБЛИЦА ДЛЯ ОТЧЁТА', 'HISOBOT UCHUN JADVAL') }}</span>
      <h2>{{ tr('Экспорт интервалов литологии', 'Litologiya intervallarini eksport qilish') }}</h2>
      <p>{{ dirtyCount ? tr('Сначала сохраните исправления, чтобы выгрузить актуальные данные.', 'Joriy ma’lumotlarni yuklashdan oldin tuzatishlarni saqlang.') : tr('Выгрузите глубины, интервалы и проверенные описания в Excel.', 'Chuqurlik, intervallar va tekshirilgan tavsiflarni Excel fayliga yuklab oling.') }}</p>
    </div>
    <button type="button" class="excel-export-button" :disabled="exporting || saving || dirtyCount > 0" @click="emit('export')">
      <span class="excel-file-mark">XLSX</span>
      {{ exporting ? tr('Подготовка файла…', 'Fayl tayyorlanmoqda…') : dirtyCount ? tr('Сохраните изменения', 'O‘zgarishlarni saqlang') : tr('Скачать Excel', 'Excel faylini yuklab olish') }}
      <span class="excel-download-mark">↓</span>
    </button>
  </section>
  <section v-for="group in groups" :key="group.id" class="results-section" :aria-label="tr('Результаты классификации литологии', 'Litologiya tasnifi natijalari')">
    <div class="results-heading">
      <div><div class="step-label">{{ tr('ШАГ 03', '03-BOSQICH') }} <span>—</span> {{ tr('ЛИТОЛОГИЯ', 'LITOLOGIYA') }}</div><h2>{{ group.label }}: {{ tr('интервалы', 'intervallari') }}</h2></div>
      <div class="interval-heading-actions">
        <div class="result-count">{{ group.intervals.length }} {{ plural(group.intervals.length, 'ИНТЕРВАЛ', 'ИНТЕРВАЛА', 'ИНТЕРВАЛОВ', 'interval') }}</div>
        <button v-if="group.coreSegmentId != null" type="button" class="add-interval-button" :disabled="busy || saving" @click="addInterval(group)">
          ＋ {{ tr('Добавить интервал', 'Interval qo‘shish') }}
        </button>
      </div>
    </div>
    <div class="results-layout">
      <div class="core-image-panel">
        <div class="panel-label"><span>{{ group.label.toUpperCase() }}</span><span>{{ tr('Изображение выделенного керна', 'Ajratilgan kern tasviri') }}</span></div>
        <CoreDepthRuler v-if="group.coreSegmentId != null" :group="group" :alt="`${group.label}, ${job.filename}`" :selected="selected" @inspect="inspect(group, $event)" />
        <img v-else loading="lazy" :src="group.imageUrl" :alt="`${group.label}, ${job.filename}`" />
        <div class="image-caption"><span class="image-dot"></span>{{ group.label }} · {{ job.filename }}</div>
      </div>
      <div class="interval-panel">
        <div class="panel-label"><span>{{ tr('ГЛУБИНА И ОПИСАНИЕ ЛИТОЛОГИИ', 'CHUQURLIK VA LITOLOGIYA TAVSIFI') }}</span><span>{{ tr('Прокрутите для просмотра', 'Ko‘rish uchun aylantiring') }}</span></div>
        <form v-if="splitRow && split.groupId === group.id" class="split-interval" @submit.prevent="splitInterval(group)">
          <b>{{ tr('Весь керн размечен. Выберите, где разделить интервал.', 'Kern to‘liq belgilangan. Intervalni qayerdan ajratishni tanlang.') }}</b>
          <label>{{ tr('Интервал', 'Interval') }}
            <select :value="split.id" @change="chooseSplit(group, group.intervals[$event.target.selectedIndex])">
              <option v-for="(row, index) in group.intervals" :key="row.id" :value="row.id">
                {{ index + 1 }} · {{ formatDepth(row.depth_from) }} – {{ formatDepth(row.depth_to) }} {{ tr('м', 'm') }}
              </option>
            </select>
          </label>
          <label>{{ tr('Глубина, м', 'Chuqurlik, m') }}<input v-model.number="split.depth" type="number" step="any" required /></label>
          <button type="button" class="add-interval-button" @click="split = null">{{ tr('Отмена', 'Bekor qilish') }}</button>
          <button type="submit" class="add-interval-button" :disabled="busy || saving || !canSplit">{{ tr('Разделить', 'Ajratish') }}</button>
        </form>
        <fieldset class="interval-list" :disabled="busy || saving">
          <div v-for="row in group.removed" :key="row.id" class="removed-interval">
            <span>{{ tr('К удалению', 'O‘chiriladi') }} · {{ formatDepth(row.depth_from) }} – {{ formatDepth(row.depth_to) }} {{ tr('м', 'm') }}</span>
            <button type="button" class="add-interval-button" @click="emit('update-interval', { id: row.id, field: '_removed', value: false })">{{ tr('Вернуть', 'Tiklash') }}</button>
          </div>
          <div v-if="!group.intervals.length && !group.removed?.length" class="no-intervals">
            <b>{{ tr('Интервалов литологии пока нет', 'Litologiya intervallari hali yo‘q') }}</b>
            <span v-if="group.prediction?.bands?.length && !group.prediction.intervals_removed && group.depthTo == null">
              {{ tr('Сохраните начальную и конечную глубину участка, чтобы получить интервалы по готовому прогнозу.', 'Tayyor bashorat asosida intervallarni olish uchun bo‘lakning boshlang‘ich va yakuniy chuqurligini saqlang.') }}
            </span>
            <span v-else-if="group.prediction">{{ tr('Добавьте интервал вручную.', 'Intervalni qo‘lda qo‘shing.') }}</span>
            <span v-else>{{ tr('Добавьте интервалы вручную или укажите глубины и запустите классификацию.', 'Intervallarni qo‘lda qo‘shing yoki chuqurliklarni kiritib, tasniflashni boshlang.') }}</span>
          </div>
          <LithologyIntervalEditor v-for="(interval, index) in group.intervals" :key="interval.id"
            :interval="interval" :index="index" :lithology-classes="lithologyClasses" :class="{ selected: selected === interval.id }"
            @click="selected = interval.id" @focusin="selected = interval.id" @update="emit('update-interval', $event)"
            @remove="split = null; emit('remove-interval', interval)" />
        </fieldset>
        <p v-if="error && saveGroupId === group.id" class="interval-error" role="alert">{{ localizeMessage(error) }}</p>
        <div class="save-bar">
          <span>{{ dirtyCount ? tr(`Не сохранено: ${dirtyCount} ${plural(dirtyCount, 'изменение', 'изменения', 'изменений', 'o‘zgarish')}`, `${dirtyCount} ${plural(dirtyCount, '', '', '', 'o‘zgarish')} saqlanmagan`) : localizeMessage(saveMessage) || tr('Прогнозы и исправления сохраняются вместе', 'Bashoratlar va tuzatishlar birga saqlanadi') }}</span>
          <button class="primary-button" :disabled="!dirtyCount || busy || saving" @click="save(group)">{{ saving ? tr('Сохранение…', 'Saqlanmoqda…') : tr('Сохранить исправления', 'Tuzatishlarni saqlash') }}<span>↗</span></button>
        </div>
      </div>
    </div>
    <p v-if="dirtyCount" class="feedback-note">{{ tr('Сохранённые исправления можно использовать как проверенные геологом примеры для дальнейшего дообучения модели.', 'Saqlangan tuzatishlardan modelni keyinchalik qayta o‘rgatishda geolog tekshirgan misollar sifatida foydalanish mumkin.') }}</p>
  </section>
</template>
