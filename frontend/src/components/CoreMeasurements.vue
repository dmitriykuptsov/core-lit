<script setup>
import { localizeMessage, tr } from '../i18n/index.js'

const props = defineProps({
  coreId: { type: [Number, String], required: true },
  draft: { type: Object, default: () => ({}) },
  compact: Boolean,
  disabled: Boolean,
  saving: Boolean,
  dirtyIntervals: Boolean,
  error: Object,
})
const emit = defineEmits(['save'])

function save() {
  const { depth_from, depth_to, length_mm } = props.draft
  emit('save', {
    id: props.coreId,
    depth_from: depth_from === '' ? null : depth_from,
    depth_to: depth_to === '' ? null : depth_to,
    length_mm: length_mm === '' ? null : length_mm,
  })
}
</script>

<template>
  <form class="measurement-editor" :class="{ compact }" @submit.prevent="save">
    <div v-if="!compact" class="measurement-editor-title">
      <b>{{ tr('Измерения участка', 'Bo‘lak o‘lchovlari') }}</b>
      <span>{{ tr('Введите значения, указанные на ящике керна', 'Kern qutisida ko‘rsatilgan qiymatlarni kiriting') }}</span>
    </div>
    <div class="measurement-fields">
      <label>{{ tr('Начало глубины, м', 'Boshlang‘ich chuqurlik, m') }}
        <input v-model.number="draft.depth_from" name="depth_from" type="number" min="0" step="any"
          :disabled="saving" :placeholder="tr('например, 124,50', 'masalan, 124.50')" />
      </label>
      <label>{{ tr('Конец глубины, м', 'Yakuniy chuqurlik, m') }}
        <input v-model.number="draft.depth_to" name="depth_to" type="number" min="0" step="any"
          :disabled="saving" :placeholder="tr('например, 125,50', 'masalan, 125.50')" />
      </label>
      <label>{{ tr('Длина керна, мм', 'Kern uzunligi, mm') }}
        <input v-model.number="draft.length_mm" name="length_mm" type="number" min="0" step="any"
          :disabled="saving" :placeholder="tr('например, 1000', 'masalan, 1000')" />
      </label>
    </div>
    <p v-if="error?.id === coreId" class="interval-error" role="alert">{{ localizeMessage(error.message) }}</p>
    <p v-if="dirtyIntervals" class="save-hint">{{ tr('Сначала сохраните изменения интервалов.', 'Avval interval o‘zgarishlarini saqlang.') }}</p>
    <button type="submit" class="measurement-save" :disabled="disabled || dirtyIntervals || saving">
      {{ saving ? tr('Сохранение…', 'Saqlanmoqda…') : tr('Сохранить измерения', 'O‘lchovlarni saqlash') }}<span>↗</span>
    </button>
  </form>
</template>

<style scoped>
.measurement-fields label { display: flex; flex-direction: column; justify-content: space-between; font-size: 10px; letter-spacing: 0; }
.save-hint { margin: 8px 0; color: var(--core-marine); font-size: 12px; }
.measurement-save:disabled { cursor: default; }
.compact { margin: 0 0 14px; padding: 12px; container-type: inline-size; }
.compact label { color: #49677a; font-size: 11px; }
.compact input { font-size: 13px; padding: 0 6px; }
.compact .measurement-save { font-size: 12px; }
@container (width < 310px) {
  .measurement-fields { grid-template-columns: 1fr; }
}
</style>
