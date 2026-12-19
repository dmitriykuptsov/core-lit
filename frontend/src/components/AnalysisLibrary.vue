<script setup>
import { computed, ref, watch } from 'vue'
import { localizeMessage, locale, tr } from '../i18n/index.js'

const props = defineProps({
  analyses: { type: Array, default: () => [] },
  projects: { type: Array, default: () => [] },
  filters: { type: Object, default: () => ({ project_id: '', borehole_id: '', depth_from: '', depth_to: '' }) },
  page: { type: Number, default: 1 },
  pageSize: { type: Number, default: 12 },
  total: { type: Number, default: 0 },
  loading: Boolean,
  error: { type: String, default: '' },
  apiUrl: { type: String, required: true },
})
const emit = defineEmits(['open', 'new-analysis', 'search', 'page-change'])
const runCount = computed(() => props.analyses.reduce((sum, analysis) => sum + (analysis.matched_core_segment_ids?.length ?? analysis.core_segments?.length ?? 0), 0))
const draft = ref({ ...props.filters })
const totalPages = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)))
const firstItem = computed(() => props.total ? (props.page - 1) * props.pageSize + 1 : 0)
const lastItem = computed(() => Math.min(props.page * props.pageSize, props.total))
const pageNumbers = computed(() => {
  const first = Math.max(1, Math.min(props.page - 2, totalPages.value - 4))
  const last = Math.min(totalPages.value, first + 4)
  return Array.from({ length: last - first + 1 }, (_, index) => first + index)
})
const selectedProject = computed(() => props.projects.find((project) => project.id === Number(draft.value.project_id)) || null)
const hasActiveFilters = computed(() => Object.values(props.filters).some((value) => value !== '' && value != null))

watch(() => props.filters, (filters) => { draft.value = { ...filters } }, { deep: true })

function applyFilters() {
  emit('search', { ...draft.value })
}

function clearFilters() {
  draft.value = { project_id: '', borehole_id: '', depth_from: '', depth_to: '' }
  emit('search', { ...draft.value })
}

function statusLabel(status) {
  return ({
    segment_queued: tr('В очереди', 'Navbatda'),
    processing_image: tr('Обработка', 'Qayta ishlanmoqda'),
    awaiting_segmentation_model: tr('Нет модели', 'Model mavjud emas'),
    segmentation_complete: tr('Распознавание готово', 'Aniqlash tugadi'),
    classification_queued: tr('Классификация', 'Tasniflanmoqda'),
    classifying_lithology: tr('Классификация', 'Tasniflanmoqda'),
    awaiting_lithology_model: tr('Нет модели литологии', 'Litologiya modeli mavjud emas'),
    complete: tr('Завершено', 'Tugallandi'),
    failed: tr('Нужна проверка', 'Tekshirish kerak'),
  })[status] || tr('Обработка', 'Qayta ishlanmoqda')
}

function dateLabel(value) {
  if (!value) return tr('Недавно добавлено', 'Yaqinda qo‘shilgan')
  const date = new Date(value)
  return Number.isNaN(date.valueOf()) ? tr('Недавно добавлено', 'Yaqinda qo‘shilgan') : new Intl.DateTimeFormat(locale.value === 'uz' ? 'uz-UZ' : 'ru-RU', { month: 'short', day: 'numeric', year: 'numeric' }).format(date)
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

function analysisRuns(analysis) {
  const runs = analysis.core_segments || []
  if (!Array.isArray(analysis.matched_core_segment_ids)) return runs
  const matchedIds = new Set(analysis.matched_core_segment_ids)
  return runs.filter((run) => matchedIds.has(run.id))
}

function analysisContext(analysis) {
  const runs = analysisRuns(analysis)
  const projects = [...new Set(runs.map((run) => run.project?.name).filter(Boolean))]
  const boreholes = [...new Set(runs.map((run) => run.borehole?.identifier).filter(Boolean))]
  const intervals = runs.filter((run) => run.depth_from != null && run.depth_to != null)
  const depthFrom = intervals.length ? Math.min(...intervals.map((run) => Number(run.depth_from))) : null
  const depthTo = intervals.length ? Math.max(...intervals.map((run) => Number(run.depth_to))) : null
  return {
    depthCount: intervals.length,
    project: projects.length ? projects.join(', ') : tr('Проект не указан', 'Loyiha ko‘rsatilmagan'),
    borehole: boreholes.length ? boreholes.join(', ') : tr('Скважина не указана', 'Quduq ko‘rsatilmagan'),
    depth: depthFrom == null ? tr('Глубина не указана', 'Chuqurlik ko‘rsatilmagan') : `${depthFrom.toFixed(2)}–${depthTo.toFixed(2)} ${tr('м', 'm')}`,
  }
}
</script>

<template>
  <section class="library-page" :aria-label="tr('Архив изображений керна', 'Kern rasmlari arxivi')">
    <div class="library-hero">
      <div>
        <div class="eyebrow"><span></span> {{ tr('РАБОЧЕЕ ПРОСТРАНСТВО ГЕОЛОГА', 'GEOLOG ISH MAYDONI') }}</div>
        <h1><em>{{ tr('Архив', 'Arxiv') }}</em> {{ tr('ящиков керна', 'kern qutilari') }}</h1>
        <p>{{ tr('Снимки ящиков, результаты распознавания и измерения — в одном месте.', 'Quti rasmlari, aniqlash natijalari va o‘lchovlar — barchasi bir joyda.') }}</p>
      </div>
      <button class="run-button library-upload" @click="emit('new-analysis')"><span>{{ tr('Анализировать ящик', 'Qutini tahlil qilish') }}</span><span class="button-arrow">＋</span></button>
    </div>

    <div class="library-stats">
      <div><span class="stat-icon">▧</span><span><b>{{ total.toString().padStart(2, '0') }}</b><small>{{ tr('СНИМКОВ ЯЩИКОВ', 'QUTI RASMLARI') }}</small></span></div>
      <i></i>
      <div><span class="stat-icon run-stat-icon">⌗</span><span><b>{{ runCount.toString().padStart(2, '0') }}</b><small>{{ tr('УЧАСТКОВ НА СТРАНИЦЕ', 'SAHIFADAGI BO‘LAKLAR') }}</small></span></div>
      <div class="library-note"><span class="workspace-status-dot"></span> {{ tr('ЛОКАЛЬНОЕ ХРАНИЛИЩЕ', 'MAHALLIY XOTIRA') }}</div>
    </div>

    <form class="archive-filters" @submit.prevent="applyFilters">
      <div class="archive-filter-heading">
        <div><span class="section-kicker">{{ tr('ПОИСК ПО АРХИВУ', 'ARXIVDAN QIDIRISH') }}</span><h2>{{ tr('Найти снимок керна', 'Kern rasmini topish') }}</h2></div>
        <span class="filter-symbol">⌕</span>
      </div>
      <div class="archive-filter-grid">
        <label>{{ tr('ПРОЕКТ', 'LOYIHA') }}
          <select v-model="draft.project_id" @change="draft.borehole_id = ''">
            <option value="">{{ tr('Все проекты', 'Barcha loyihalar') }}</option>
            <option v-for="project in projects" :key="project.id" :value="String(project.id)">{{ project.name }}</option>
          </select>
        </label>
        <label>{{ tr('СКВАЖИНА', 'QUDUQ') }}
          <select v-model="draft.borehole_id" :disabled="!selectedProject">
            <option value="">{{ selectedProject ? tr('Все скважины', 'Barcha quduqlar') : tr('Сначала выберите проект', 'Avval loyihani tanlang') }}</option>
            <option v-for="borehole in selectedProject?.boreholes || []" :key="borehole.id" :value="String(borehole.id)">{{ borehole.identifier }}</option>
          </select>
        </label>
        <label>{{ tr('ГЛУБИНА ОТ, М', 'CHUQURLIKDAN, M') }}
          <input v-model="draft.depth_from" type="number" min="0" step="0.01" :placeholder="tr('Например, 120', 'Masalan, 120')" />
        </label>
        <label>{{ tr('ГЛУБИНА ДО, М', 'CHUQURLIKGACHA, M') }}
          <input v-model="draft.depth_to" type="number" min="0" step="0.01" :placeholder="tr('Например, 125', 'Masalan, 125')" />
        </label>
      </div>
      <div class="archive-filter-actions">
        <span>{{ tr('Одна глубина ищет интервал с этой отметкой, две — пересекающийся диапазон.', 'Bitta chuqurlik shu belgini qamragan intervalni, ikkita qiymat esa kesishuvchi oraliqni topadi.') }}</span>
        <div><button v-if="hasActiveFilters" type="button" class="filter-clear" @click="clearFilters">{{ tr('Сбросить', 'Tozalash') }}</button><button type="submit" class="filter-submit">{{ tr('Найти снимки', 'Rasmlarni topish') }}<span>⌕</span></button></div>
      </div>
    </form>

    <div class="archive-heading">
      <div><span class="section-kicker">{{ tr('ВАША КОЛЛЕКЦИЯ', 'SIZNING TO‘PLAMINGIZ') }}</span><h2>{{ tr('Сохранённые изображения', 'Saqlangan rasmlar') }}</h2></div>
      <span v-if="total" class="archive-count">{{ total }} {{ plural(total, 'ЗАПИСЬ', 'ЗАПИСИ', 'ЗАПИСЕЙ', 'yozuv') }}</span>
    </div>

    <p v-if="error" class="review-error" role="alert">{{ localizeMessage(error) }}</p>
    <div v-if="loading" class="archive-empty archive-loading"><span class="loading-rings"></span><strong>{{ tr('Загружаем архив ящиков', 'Qutilar arxivi yuklanmoqda') }}</strong><p>{{ tr('Получаем результаты поиска…', 'Qidiruv natijalari olinmoqda…') }}</p></div>
    <div v-else-if="!total && hasActiveFilters" class="archive-empty no-search-results">
      <div class="empty-search-mark">⌕</div><span class="section-kicker">{{ tr('ПОИСК ЗАВЕРШЁН', 'QIDIRUV YAKUNLANDI') }}</span><h3>{{ tr('Подходящих снимков нет', 'Mos rasmlar topilmadi') }}</h3><p>{{ tr('Попробуйте изменить проект, скважину или диапазон глубины.', 'Loyiha, quduq yoki chuqurlik oralig‘ini o‘zgartirib ko‘ring.') }}</p><button class="filter-submit" @click="clearFilters">{{ tr('Сбросить фильтры', 'Filtrlarni tozalash') }}</button>
    </div>
    <div v-else-if="!total" class="archive-empty">
      <div class="empty-tray-mark"><span></span><span></span><span></span></div><span class="section-kicker">{{ tr('ВАШ ПЕРВЫЙ ЯЩИК КЕРНА', 'BIRINCHI KERN QUTINGIZ') }}</span><h3>{{ tr('В архиве пока пусто', 'Arxiv hozircha bo‘sh') }}</h3><p>{{ tr('Загрузите чёткий снимок ящика, чтобы выделить участки керна и указать их глубину.', 'Kern bo‘laklarini ajratish va ularning chuqurligini kiritish uchun qutining aniq rasmini yuklang.') }}</p><button class="run-button" @click="emit('new-analysis')"><span>{{ tr('Загрузить снимок ящика', 'Quti rasmini yuklash') }}</span><span class="button-arrow">↗</span></button>
    </div>
    <div v-else>
      <div class="archive-grid">
        <button v-for="analysis in analyses" :key="analysis.id" class="archive-card" @click="emit('open', analysis.id)">
          <div class="archive-thumb"><img :src="`${apiUrl}${analysis.image_url}`" :alt="analysis.filename" /><span class="thumb-status" :class="{ ready: ['segmentation_complete', 'complete'].includes(analysis.status) }"><i></i>{{ statusLabel(analysis.status) }}</span><span class="archive-open">↗</span></div>
          <div class="archive-card-body">
            <div class="archive-card-title"><strong>{{ analysis.filename }}</strong><span>{{ dateLabel(analysis.created_at) }}</span></div>
            <div class="archive-card-context"><span><i>⌂</i>{{ analysisContext(analysis).project }}</span><span><i>⌖</i>{{ analysisContext(analysis).borehole }}</span><span><i>↕</i>{{ analysisContext(analysis).depth }}</span></div>
            <div v-if="analysisRuns(analysis).length" class="archive-core-strip"><span>{{ tr('НАЙДЕННЫЕ УЧАСТКИ', 'TOPILGAN BO‘LAKLAR') }}</span><div><img v-for="run in analysisRuns(analysis).slice(0, 4)" :key="run.id" :src="`${apiUrl}${run.image_url}`" :alt="tr(`Участок керна ${run.sort_order + 1}`, `Kern bo‘lagi ${run.sort_order + 1}`)" /><small v-if="analysisRuns(analysis).length > 4">+{{ analysisRuns(analysis).length - 4 }}</small></div></div>
            <div class="archive-card-footer">
              <span><b>⌗</b>{{ analysisRuns(analysis).length }} {{ plural(analysisRuns(analysis).length, 'участок керна', 'участка керна', 'участков керна', 'kern bo‘lagi') }}</span>
              <span v-if="analysisRuns(analysis).length"><b>↕</b>{{ tr('Глубина указана', 'Chuqurlik kiritilgan') }} {{ analysisContext(analysis).depthCount }} / {{ analysisRuns(analysis).length }}</span>
            </div>
          </div>
        </button>
      </div>
      <nav v-if="totalPages > 1" class="archive-pagination" :aria-label="tr('Страницы архива', 'Arxiv sahifalari')">
        <span class="archive-page-range">{{ tr(`${firstItem}–${lastItem} из ${total}`, `${total} tadan ${firstItem}–${lastItem}`) }}</span>
        <div class="archive-page-controls">
          <button type="button" :disabled="page <= 1" :aria-label="tr('Предыдущая страница', 'Oldingi sahifa')" @click="emit('page-change', page - 1)">‹</button>
          <button v-for="number in pageNumbers" :key="number" type="button" :class="{ active: number === page }" :aria-current="number === page ? 'page' : undefined" @click="emit('page-change', number)">{{ number }}</button>
          <button type="button" :disabled="page >= totalPages" :aria-label="tr('Следующая страница', 'Keyingi sahifa')" @click="emit('page-change', page + 1)">›</button>
        </div>
      </nav>
    </div>
  </section>
</template>
