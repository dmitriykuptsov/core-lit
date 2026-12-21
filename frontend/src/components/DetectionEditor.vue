<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { localizeMessage, tr } from '../i18n/index.js'

const props = defineProps({ job: { type: Object, required: true }, apiUrl: { type: String, required: true } })
const emit = defineEmits(['close', 'saved'])
const dialog = ref(null)
const frame = ref(null)
const photo = ref(null)
const saving = ref(false)
const error = ref('')
const zoom = ref(1)
const image = ref({ width: 0, height: 0 })
function loaded(event) {
  image.value = { width: event.target.naturalWidth, height: event.target.naturalHeight }
}
function dimensions(box) {
  return Math.round(box.width * image.value.width) + ' × ' + Math.round(box.height * image.value.height)
}
const tool = ref('select')
const drag = ref(null)
const history = ref([])
const confirmed = ref(false)
const original = props.job.core_segments || []
const revision = props.job.detection_revision
const geometry = ({ x, y, width, height }) => ({ x, y, width, height })
const sameBox = (a, b) => ['x', 'y', 'width', 'height'].every(k => Math.abs(a[k] - b[k]) < 1e-7)
const boxes = ref([
  ...(props.job.tray_box ? [{ key: 'tray', ...geometry(props.job.tray_box) }] : []),
  ...original.map(run => ({ key: run.id, id: run.id, ...geometry(run), length: run.length_mm ?? '' })),
])
const runs = computed(() => boxes.value.filter(box => box.key !== 'tray'))
const tray = computed(() => boxes.value.find(box => box.key === 'tray'))
const selection = ref(runs.value[0]?.key ?? tray.value?.key)
const current = computed(() => boxes.value.find(box => box.key === selection.value))
const previous = box => original.find(run => run.id === box.id)
let nextId = 0

const removed = computed(() => original.filter(run => !runs.value.some(box => box.id === run.id)))
const affected = computed(() => original.filter(run => {
  const box = runs.value.find(item => item.id === run.id)
  return !box || !sameBox(box, run)
}))
const affectedIntervals = computed(() => affected.value.some(run => run.intervals?.length))
const changed = computed(() => {
  if (removed.value.length || affected.value.length || !!tray.value !== !!props.job.tray_box) return true
  if (tray.value && !sameBox(tray.value, props.job.tray_box)) return true
  return runs.value.some(box => !box.id || box.length !== (previous(box).length_mm ?? ''))
})
const invalidLength = computed(() => runs.value.some(box => box.length !== '' && !(Number.isFinite(box.length) && box.length > 0)))
watch(affected, () => { confirmed.value = false })
onMounted(() => dialog.value.showModal())

function label(box) {
  if (box.key === 'tray') return tr('Ящик', 'Quti')
  return tr('Керн', 'Kern') + ' ' + String(runs.value.indexOf(box) + 1).padStart(2, '0')
}

function style(box) {
  return { left: box.x * 100 + '%', top: box.y * 100 + '%', width: box.width * 100 + '%', height: box.height * 100 + '%' }
}

function snapshot() {
  return { boxes: boxes.value.map(box => ({ ...box })), key: selection.value }
}

function restore(state) {
  boxes.value = state.boxes
  selection.value = state.key
  tool.value = 'select'
  drag.value = null
  error.value = ''
}

function undo() {
  if (!saving.value && !drag.value && history.value.length) restore(history.value.pop())
}

function select(key) {
  selection.value = key
  tool.value = 'select'
}

function remove() {
  if (!current.value || drag.value || saving.value) return
  history.value.push(snapshot())
  boxes.value = boxes.value.filter(box => box.key !== selection.value)
  select(runs.value[0]?.key ?? tray.value?.key)
}

const clamp = (value, max = 1) => Math.max(0, Math.min(max, value))
function point(event) {
  const rect = frame.value.getBoundingClientRect()
  return { x: clamp((event.clientX - rect.left) / rect.width), y: clamp((event.clientY - rect.top) / rect.height) }
}

function start(event) {
  if (event.button !== 0 || drag.value || saving.value || !photo.value.naturalWidth) return
  const origin = point(event)
  const before = snapshot()
  const drawing = tool.value !== 'select'
  if (drawing) {
    const key = tool.value === 'tray' ? 'tray' : 'new-' + ++nextId
    if (key === 'tray') boxes.value = runs.value.slice()
    boxes.value.push({ key, ...origin, width: 0, height: 0, length: '' })
    selection.value = key
  } else {
    const element = event.target.closest('[data-box]')
    if (!element) return
    selection.value = boxes.value[Number(element.dataset.box)].key
  }
  frame.value.setPointerCapture(event.pointerId)
  drag.value = { before, drawing, origin, initial: geometry(current.value), handle: event.target.dataset.handle, pointer: event.pointerId }
}

function move(event) {
  const action = drag.value
  if (!action || event.pointerId !== action.pointer) return
  const p = point(event)
  const { initial: b, origin, handle } = action
  if (action.drawing) {
    Object.assign(current.value, {
      x: Math.min(p.x, origin.x), y: Math.min(p.y, origin.y),
      width: Math.abs(p.x - origin.x), height: Math.abs(p.y - origin.y),
    })
    return
  }
  const dx = p.x - origin.x, dy = p.y - origin.y
  if (!handle) {
    current.value.x = clamp(b.x + dx, 1 - b.width)
    current.value.y = clamp(b.y + dy, 1 - b.height)
    return
  }
  const minW = 1 / photo.value.naturalWidth, minH = 1 / photo.value.naturalHeight
  const x = handle.includes('w') ? clamp(b.x + dx, b.x + b.width - minW) : b.x
  const y = handle.includes('n') ? clamp(b.y + dy, b.y + b.height - minH) : b.y
  const right = handle.includes('e') ? Math.max(x + minW, clamp(b.x + b.width + dx)) : b.x + b.width
  const bottom = handle.includes('s') ? Math.max(y + minH, clamp(b.y + b.height + dy)) : b.y + b.height
  Object.assign(current.value, { x, y, width: right - x, height: bottom - y })
}

function finish(event) {
  const action = drag.value
  if (!action || action.pointer !== event.pointerId) return
  if (event.type !== 'pointerup') return restore(action.before)
  move(event)
  if (action.drawing && (current.value.width * photo.value.naturalWidth < 1 || current.value.height * photo.value.naturalHeight < 1)) {
    restore(action.before)
    error.value = tr('Протяните рамку по снимку.', 'Rasmda ramka chizing.')
    return
  }
  if (!sameBox(action.initial, current.value)) history.value.push(action.before)
  drag.value = null
  tool.value = 'select'
  error.value = ''
}

let editingLength = false
function setLength(event) {
  if (!editingLength) history.value.push(snapshot())
  editingLength = true
  current.value.length = event.target.value === '' ? '' : event.target.valueAsNumber
}

function close() {
  if (saving.value) return
  if (drag.value) return restore(drag.value.before)
  if (changed.value && !window.confirm(tr('Закрыть без сохранения разметки?', 'Belgilashni saqlamasdan yopasizmi?'))) return
  emit('close')
}

async function save() {
  if (drag.value || saving.value || !changed.value || invalidLength.value || (affectedIntervals.value && !confirmed.value)) return
  const segments = runs.value.map(box => {
    const item = { id: box.id, ...geometry(box) }
    if ((previous(box)?.length_mm ?? '') !== box.length) item.length_mm = box.length === '' ? null : box.length
    return item
  })
  saving.value = true
  error.value = ''
  try {
    const response = await fetch(props.apiUrl + '/api/analyses/' + props.job.id + '/detections', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        revision, segments, deleted_ids: removed.value.map(run => run.id),
        tray_box: tray.value ? geometry(tray.value) : null, confirm_intervals: confirmed.value,
      }),
    })
    const data = await response.json()
    if (!response.ok) error.value = localizeMessage(data.error)
    else emit('saved', data)
  } catch {
    error.value = tr('Не удалось сохранить разметку.', 'Belgilashni saqlab bo‘lmadi.')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <dialog ref="dialog" class="detection-editor" aria-labelledby="edit-heading" @cancel.prevent="close"
          @keydown.delete="!$event.target.matches('input') && remove()">
    <header>
      <div><small>{{ job.filename }}</small><h2 id="edit-heading">{{ tr('Редактор разметки', 'Belgilash muharriri') }}</h2></div>
      <button type="button" class="close" :aria-label="tr('Закрыть', 'Yopish')" :disabled="saving" @click="close">×</button>
    </header>
    <div class="tools" :inert="saving">
      <button type="button" :aria-pressed="tool === 'select'" @click="tool = 'select'">✥ {{ tr('Выбрать', 'Tanlash') }}</button>
      <button type="button" :aria-pressed="tool === 'run'" @click="tool = 'run'">＋ {{ tr('Нарисовать керн', 'Kern chizish') }}</button>
      <button type="button" :aria-pressed="tool === 'tray'" @click="tool = 'tray'">▭ {{ tr('Рамка ящика', 'Quti ramkasi') }}</button>
      <button type="button" :disabled="!history.length || saving" @click="undo">↶ {{ tr('Отменить шаг', 'Ortga qaytish') }}</button>
      <div class="zoom">
        <button type="button" :aria-label="tr('Уменьшить', 'Kichraytirish')" :disabled="zoom <= 1" @click="zoom -= 0.5">−</button>
        <span>{{ zoom * 100 }}%</span>
        <button type="button" :aria-label="tr('Увеличить', 'Kattalashtirish')" :disabled="zoom >= 4" @click="zoom += 0.5">＋</button>
      </div>
    </div>
    <div class="workspace-edit" :inert="saving">
      <div class="viewport">
        <div ref="frame" class="frame" :class="{ drawing: tool !== 'select' }"
             :style="{ width: 'calc(min(100%, 100cqh * ' + (image.width / image.height || 1) + ') * ' + zoom + ')' }"
             @pointerdown="start" @pointermove="move" @pointerup="finish" @pointercancel="finish" @lostpointercapture="finish">
          <img ref="photo" :src="apiUrl + job.image_url" :alt="job.filename" draggable="false" @load="loaded"
               @error="error = tr('Не удалось открыть снимок.', 'Rasmni ochib bo‘lmadi.')">
          <div v-for="(box, index) in boxes" :key="box.key" class="region" :data-box="index" :style="style(box)"
               :class="{ tray: box.key === 'tray', active: selection === box.key }">
            <b>{{ box.key === 'tray' ? label(box) : runs.indexOf(box) + 1 }}</b>
            <template v-if="selection === box.key && tool === 'select'">
              <i v-for="handle in ['n','e','s','w','nw','ne','sw','se']" :key="handle" :data-handle="handle"
                 :style="{ cursor: handle + '-resize', left: handle.includes('w') ? '0%' : handle.includes('e') ? '100%' : '50%',
                           top: handle.includes('n') ? '0%' : handle.includes('s') ? '100%' : '50%' }"></i>
            </template>
          </div>
        </div>
      </div>
      <aside>
        <p class="help" aria-live="polite">
          <template v-if="tool === 'select'">{{ tr('Выберите рамку. Потяните за маркер, чтобы изменить размер, или за центр, чтобы переместить.', 'Ramkani tanlang. O‘lchamini o‘zgartirish uchun tutqichni, siljitish uchun markazni torting.') }}</template>
          <template v-else-if="tool === 'tray'">{{ tr('Обведите ящик от угла до угла. Рамки керна останутся на месте.', 'Qutini burchakdan burchakkacha belgilang. Kern ramkalari joyida qoladi.') }}</template>
          <template v-else>{{ tr('Протяните новую рамку от одного угла участка керна до противоположного.', 'Kern bo‘lagining bir burchagidan qarama-qarshi burchagigacha ramka chizing.') }}</template>
        </p>
        <div v-if="current && tool === 'select'" class="properties">
          <div class="selected-title"><strong>{{ label(current) }}</strong><small>{{ dimensions(current) }} px</small></div>
          <label v-if="current.key !== 'tray'">{{ tr('Длина керна, мм', 'Kern uzunligi, mm') }}
            <input type="number" min="0.001" step="any" :value="current.length" :disabled="saving"
                   :placeholder="tr('Не указана', 'Kiritilmagan')" @input="setLength" @blur="editingLength = false" />
          </label>
          <button type="button" class="delete" :disabled="saving" @click="remove">{{ tr('Удалить рамку', 'Ramkani o‘chirish') }}</button>
        </div>
        <div class="box-list">
          <button v-for="box in boxes" :key="box.key" type="button" :aria-pressed="selection === box.key && tool === 'select'" @click="select(box.key)">
            <span>{{ label(box) }}</span><small>{{ dimensions(box) }} px</small>
          </button>
        </div>
      </aside>
    </div>
    <footer>
      <div class="feedback">
        <p v-if="error || invalidLength" role="alert">{{ error || tr('Длина керна должна быть больше нуля.', 'Kern uzunligi noldan katta bo‘lishi kerak.') }}</p>
        <label v-if="affectedIntervals" class="warn">
          <input v-model="confirmed" type="checkbox" />
          {{ tr('Подтверждаю удаление интервалов удалённых участков. Для изменённых рамок прогнозы будут сброшены, проверенные описания сохранятся.', 'O‘chirilgan bo‘laklar intervallarini o‘chirishni tasdiqlayman. O‘zgargan ramkalarda bashoratlar bekor qilinadi, tahrirlangan tavsiflar saqlanadi.') }}
        </label>
        <span v-else-if="affected.length && job.lithology_predictions?.length">{{ tr('Для изменённых участков потребуется повторная классификация.', 'O‘zgargan bo‘laklarni qayta tasniflash kerak.') }}</span>
        <span v-else>{{ tr('Изменённые и новые участки сохраняются как прямоугольные вырезки.', 'Yangi va o‘zgargan bo‘laklar to‘rtburchak shaklida saqlanadi.') }}</span>
      </div>
      <div class="actions">
        <button type="button" :disabled="saving" @click="close">{{ tr('Отмена', 'Bekor qilish') }}</button>
        <button type="button" class="save" :disabled="!changed || !!drag || saving || invalidLength || (affectedIntervals && !confirmed)" @click="save">
          {{ saving ? tr('Сохранение…', 'Saqlanmoqda…') : tr('Сохранить разметку', 'Belgilashni saqlash') }}
        </button>
      </div>
    </footer>
  </dialog>
</template>

<style scoped>
.detection-editor {
  width: min(1500px, 96vw); height: min(990px, 94dvh); max-width: none; max-height: none;
  margin: auto; padding: 0; border: 1px solid #d8e3e9; border-radius: 22px; overflow: hidden;
  background: white; color: #113b55; font: 14px/1.4 'DM Sans', sans-serif; box-shadow: 0 22px 90px #00142155;
}
.detection-editor[open] { display: grid; grid-template-rows: auto auto minmax(0, 1fr) auto }
.detection-editor::backdrop { background: #071e32b5; backdrop-filter: blur(4px) }
header, footer, .tools, .actions, .zoom, .selected-title { display: flex; align-items: center; gap: 8px }
header, footer, .selected-title { justify-content: space-between }
header, footer { padding: 15px 22px; margin: 0 }
h2, p { margin: 0 }
h2 { font-size: 21px; letter-spacing: -.5px }
small { font: 11px 'DM Mono', monospace; opacity: .8 }
header small { display: block; max-width: 70vw; overflow: hidden; white-space: nowrap; text-overflow: ellipsis }
.tools { flex-wrap: wrap; background: #f2f6f8; border-top: 1px solid #d8e3e9; padding: 10px 20px }
button { cursor: pointer; padding: 9px 13px; border-radius: 10px; border: 1px solid #cddde5; background: white;
  color: #123b55; font: 600 13px 'DM Sans', sans-serif; white-space: nowrap }
button:hover:not(:disabled) { border-color: #387a98; box-shadow: 0 2px 5px #123b551a }
button:disabled { cursor: default; opacity: .45 }
button[aria-pressed=true] { background: #123b55; color: white; border-color: #123b55 }
button.close, .zoom button { width: 33px; height: 33px; padding: 0; font-size: 19px }
.zoom { margin-left: auto; font: 12px monospace }
.workspace-edit { display: grid; grid-template-columns: minmax(0, 1fr) 252px; min-height: 0; border-block: 1px solid #d8e3e9 }
.viewport { overflow: auto; background: #0b283c; display: flex; container-type: size; overscroll-behavior: contain }
.frame { position: relative; flex: none; margin: auto; user-select: none; -webkit-user-select: none }
.frame img { display: block; width: 100%; pointer-events: none }
.frame.drawing { cursor: crosshair; touch-action: none }
.drawing .region { pointer-events: none }
.region { position: absolute; cursor: move; touch-action: none; outline: 2px solid #fd8296; outline-offset: -2px;
  box-shadow: inset 0 0 0 3px #33081966; background: #850f341c; z-index: 2 }
.region.tray { z-index: 1; outline-color: #68e1f6; background: transparent }
.region.active { outline-color: #ffdc76; background: #ffdf7521; z-index: 3 }
.region.tray.active { z-index: auto }
.region b { position: absolute; bottom: 100%; left: 0; padding: 2px 6px; font: 600 11px monospace; color: white; background: #871938; pointer-events: none }
.region.tray b { left: auto; right: 0; background: #124565 }
.region.active b { background: #ffdc76; color: #163b53 }
.region i { position: absolute; z-index: 5; width: 22px; height: 22px; transform: translate(-50%, -50%); display: grid; place-items: center }
.region i::before { content: ''; width: 10px; height: 10px; border-radius: 3px; border: 1px solid #172f3d; background: #ffdc76 }
aside { padding: 16px; overflow: auto }
.help, .feedback { font-size: 13px; color: #4c697c }
.feedback span { color: inherit; font: inherit; letter-spacing: normal }
.properties { margin: 15px 0; padding: 14px; border: 1px solid #cfdee5; background: #f3f8fa; display: grid; gap: 12px; border-radius: 13px }
.properties label { font-size: 12px; font-weight: 600 }
.properties input { margin-top: 5px; width: 100%; border: 1px solid #c3d4dd; border-radius: 8px; padding: 8px; font: 14px monospace }
.delete, .warn, [role=alert] { color: #871938 }
.delete { border-color: #e6c9d1 }
.box-list { margin-top: 15px; display: grid; gap: 6px }
.box-list button { display: flex; justify-content: space-between; align-items: center }
.save { color: white; background: #851f3a; border-color: #851f3a }
.warn { display: flex; align-items: center; gap: 8px }
@media (max-width: 800px) {
  .workspace-edit { grid-template-columns: 1fr; grid-template-rows: minmax(0, 1fr) auto }
  aside { max-height: 27dvh; padding: 8px 12px }
  header, footer, .tools { padding: 8px 12px; gap: 5px }
  footer { flex-wrap: wrap }
  .feedback, .help { font-size: 11px }
  .actions { margin-left: auto }
  .properties { display: flex; align-items: center; margin: 6px 0; padding: 6px; gap: 6px }
  .properties small, .box-list small { display: none }
  .box-list { display: flex; margin-top: 6px; overflow-x: auto }
  h2 { font-size: 16px }
  button { padding: 7px 8px; font-size: 12px }
}
</style>
