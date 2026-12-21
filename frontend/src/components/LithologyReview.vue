<script setup>
import { computed } from 'vue'
import LithologyIntervalEditor from './LithologyIntervalEditor.vue'
import { localizeMessage, locale, tr } from '../i18n/index.js'

const props = defineProps({
  groups: { type: Array, default: () => [] },
  job: { type: Object, required: true },
  lithologyClasses: { type: Array, default: () => [] },
  dirtyCount: { type: Number, default: 0 },
  saving: Boolean,
  exporting: Boolean,
  saveMessage: { type: String, default: '' },
})
const emit = defineEmits(['update-interval', 'add-interval', 'save', 'export'])
const hasIntervals = computed(() => props.job.intervals?.length || props.groups.some(group => group.intervals.length))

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
      <div class="interval-heading-actions"><div class="result-count">{{ group.intervals.length }} {{ plural(group.intervals.length, 'ИНТЕРВАЛ', 'ИНТЕРВАЛА', 'ИНТЕРВАЛОВ', 'interval') }}</div><button v-if="group.coreSegmentId != null" class="add-interval-button" @click="emit('add-interval', group.coreSegmentId)">＋ {{ tr('Добавить интервал', 'Interval qo‘shish') }}</button></div>
    </div>
    <div class="results-layout">
      <div class="core-image-panel">
        <div class="panel-label"><span>{{ group.label.toUpperCase() }}</span><span>{{ tr('Изображение выделенного керна', 'Ajratilgan kern tasviri') }}</span></div>
        <img loading="lazy" :src="group.imageUrl" :alt="`${group.label}, ${job.filename}`" />
        <div class="image-caption"><span class="image-dot"></span>{{ group.label }} · {{ job.filename }}</div>
      </div>
      <div class="interval-panel">
        <div class="panel-label"><span>{{ tr('ГЛУБИНА И ОПИСАНИЕ ЛИТОЛОГИИ', 'CHUQURLIK VA LITOLOGIYA TAVSIFI') }}</span><span>{{ tr('Прокрутите для просмотра', 'Ko‘rish uchun aylantiring') }}</span></div>
        <div class="interval-list">
          <div v-if="!group.intervals.length" class="no-intervals">
            <b>{{ tr('Интервалов литологии пока нет', 'Litologiya intervallari hali yo‘q') }}</b>
            <span v-if="job.lithology_predictions?.some(item => item.core_segment_id === group.coreSegmentId && item.bands?.length)">
              {{ tr('Сохраните начальную и конечную глубину участка, чтобы получить интервалы по готовому прогнозу.', 'Tayyor bashorat asosida intervallarni olish uchun bo‘lakning boshlang‘ich va yakuniy chuqurligini saqlang.') }}
            </span>
            <span v-else>{{ tr('Добавьте интервалы вручную или укажите глубины и запустите классификацию.', 'Intervallarni qo‘lda qo‘shing yoki chuqurliklarni kiritib, tasniflashni boshlang.') }}</span>
          </div>
          <LithologyIntervalEditor v-for="(interval, index) in group.intervals" :key="interval.id" :interval="interval" :index="index" :lithology-classes="lithologyClasses" @update="emit('update-interval', $event)" />
        </div>
        <div class="save-bar">
          <span>{{ dirtyCount ? tr(`Не сохранено: ${dirtyCount} ${plural(dirtyCount, 'изменение', 'изменения', 'изменений', 'o‘zgarish')}`, `${dirtyCount} ${plural(dirtyCount, '', '', '', 'o‘zgarish')} saqlanmagan`) : localizeMessage(saveMessage) || tr('Прогнозы и исправления сохраняются вместе', 'Bashoratlar va tuzatishlar birga saqlanadi') }}</span>
          <button class="primary-button" :disabled="!dirtyCount || saving" @click="emit('save')">{{ saving ? tr('Сохранение…', 'Saqlanmoqda…') : tr('Сохранить исправления', 'Tuzatishlarni saqlash') }}<span>↗</span></button>
        </div>
      </div>
    </div>
    <p v-if="dirtyCount" class="feedback-note">{{ tr('Сохранённые исправления можно использовать как проверенные геологом примеры для дальнейшего дообучения модели.', 'Saqlangan tuzatishlardan modelni keyinchalik qayta o‘rgatishda geolog tekshirgan misollar sifatida foydalanish mumkin.') }}</p>
  </section>
</template>
