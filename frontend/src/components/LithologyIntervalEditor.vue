<script setup>
import { computed, ref } from 'vue'
import { formatDepth } from '../intervals.js'
import { locale, tr } from '../i18n/index.js'
import { displayDescription, lithologyKey, translateCategory, translateLithology } from '../i18n/ru.js'

const props = defineProps({
  interval: { type: Object, required: true },
  index: { type: Number, required: true },
  lithologyClasses: { type: Array, default: () => [] },
})
const emit = defineEmits(['update', 'remove'])
const customMode = ref(false)
const catalogClasses = computed(() => props.lithologyClasses || [])
const categories = computed(() => {
  const grouped = new Map()
  for (const item of catalogClasses.value) {
    if (!grouped.has(item.category)) grouped.set(item.category, [])
    grouped.get(item.category).push(item)
  }
  return [...grouped.entries()].map(([name, classes]) => ({
    name,
    label: locale.value === 'uz' ? classes[0]?.category_uz || translateCategory(name) : classes[0]?.category_ru || translateCategory(name),
    classes,
  }))
})
const catalogClass = computed(() => {
  const raw = props.interval.lithology
  const key = lithologyKey(raw)
  return catalogClasses.value.find(item => item.name === raw || item.name === key)
})
const selectedClass = computed(() => customMode.value ? '__custom__' : catalogClass.value?.name ?? '__current__')

function classLabel(item) {
  const label = locale.value === 'uz' ? item.name_uz : item.name_ru
  return label && label !== item.name ? label : translateLithology(item.name)
}

function update(field, event) {
  const value = event.target.type === 'number'
    ? (event.target.value === '' ? '' : Number(event.target.value))
    : event.target.value
  emit('update', { id: props.interval.id, field, value })
}

function selectLithology(event) {
  const value = event.target.value
  customMode.value = value === '__custom__'
  if (value !== '__custom__' && value !== '__current__') {
    emit('update', { id: props.interval.id, field: 'lithology', value })
  }
}
</script>

<template>
  <article :id="'interval-' + interval.id" class="interval-card" tabindex="-1">
    <div class="interval-title">
      <span class="interval-index">{{ String(index + 1).padStart(2, '0') }}</span>
      <span class="depth-range">{{ formatDepth(interval.depth_from) }} — {{ formatDepth(interval.depth_to) }} {{ tr('м', 'm') }}</span>
      <span v-if="interval._isNew" class="edited-tag">{{ tr('НОВЫЙ', 'YANGI') }}</span>
      <span v-else-if="interval.corrected" class="edited-tag">{{ tr('ИЗМЕНЕНО', 'O‘ZGARTIRILDI') }}</span>
      <span v-else-if="interval.confidence != null" class="confidence">{{ Math.round(interval.confidence * 100) }}% · {{ tr('МОДЕЛЬ', 'MODEL') }}</span>
      <button type="button" class="remove-interval-button" :aria-label="tr(`Удалить интервал ${index + 1}`, `${index + 1}-intervalni o‘chirish`)" @click.stop="emit('remove')">
        {{ tr('Удалить', 'O‘chirish') }}
      </button>
    </div>
    <div class="depth-inputs">
      <label>{{ tr('ОТ', 'DAN') }} ({{ tr('м', 'm') }})<input type="number" min="0" step="0.0001" :value="interval.depth_from" @input="update('depth_from', $event)" /></label>
      <span>→</span>
      <label>{{ tr('ДО', 'GACHA') }} ({{ tr('м', 'm') }})<input type="number" min="0" step="0.0001" :value="interval.depth_to" @input="update('depth_to', $event)" /></label>
    </div>
    <label class="field-label">{{ tr('КЛАСС ЛИТОЛОГИИ', 'LITOLOGIYA SINFI') }}
      <select class="lithology-select" :value="selectedClass" @change="selectLithology">
        <option v-if="!catalogClass" value="__current__">{{ tr('Текущий класс / прогноз модели:', 'Joriy sinf / model bashorati:') }} {{ translateLithology(interval.lithology) }}</option>
        <optgroup v-for="category in categories" :key="category.name" :label="category.label">
          <option v-for="item in category.classes" :key="item.id" :value="item.name">{{ classLabel(item) }}</option>
        </optgroup>
        <option value="__custom__">{{ tr('Другое / ввести свой класс…', 'Boshqa / sinfni o‘zingiz kiriting…') }}</option>
      </select>
      <input v-if="customMode" class="lithology-custom-input" type="text" maxlength="120" :value="interval.lithology" :placeholder="tr('Введите класс литологии', 'Litologiya sinfini kiriting')" @input="update('lithology', $event)" />
    </label>
    <label class="field-label">{{ tr('ОПИСАНИЕ ЛИТОЛОГИИ', 'LITOLOGIYA TAVSIFI') }}<textarea rows="3" :value="displayDescription(interval.description, interval.predicted_lithology || interval.lithology)" :placeholder="tr('Укажите размер зёрен, цвет, текстуру и структуры…', 'Donalar o‘lchami, rangi, teksturasi va tuzilishini tavsiflang…')" @input="update('description', $event)"></textarea></label>
    <div v-if="interval.predicted_lithology || interval.predicted_description" class="model-output">
      <span>{{ tr('ИСХОДНЫЙ ПРОГНОЗ МОДЕЛИ', 'MODELNING DASTLABKI BASHORATI') }}</span>
      <p><b>{{ translateLithology(interval.predicted_lithology) || tr('Литология не указана', 'Litologiya ko‘rsatilmagan') }}</b><span v-if="interval.predicted_description"> · {{ displayDescription(interval.predicted_description, interval.predicted_lithology) }}</span></p>
    </div>
  </article>
</template>

<style scoped>
.interval-card { padding: 0; border: 0; container-type: inline-size; }
.interval-title { gap: 7px; font-size: 12px; letter-spacing: 0; }
.confidence, .edited-tag { font-size: 10px; }
.remove-interval-button { font-size: 12px; min-height: 30px; }
.field-label, .depth-inputs label, .model-output > span { font-size: 10px; letter-spacing: .04em; color: #49677a; }
.depth-inputs { grid-template-columns: minmax(0,1fr) 12px minmax(0,1fr); margin: 16px 0; }
.depth-inputs input, .field-label input, .lithology-select, .field-label textarea { font-size: 13px; min-width: 0; color: var(--core-text); }
.field-label textarea { min-height: 95px; }
.lithology-select { min-height: 38px; width: 100%; }
.field-label { margin-top: 16px; }
.model-output { background: var(--core-marine-soft); padding: 12px; border-radius: 10px; }
.model-output p, .model-output b { font-size: 12px; color: var(--core-marine); overflow-wrap: anywhere; }
@container (width < 245px) {
  .depth-inputs { grid-template-columns: minmax(0,1fr); }
  .depth-inputs > span { display: none; }
  .depth-range { white-space: normal; }
}
</style>
