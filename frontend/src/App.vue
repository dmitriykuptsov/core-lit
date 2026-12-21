<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch, watchEffect } from 'vue'
import AnalysisLibrary from './components/AnalysisLibrary.vue'
import AppHeader from './components/AppHeader.vue'
import CoreSegmentationReview from './components/CoreSegmentationReview.vue'
import CoreUploadView from './components/CoreUploadView.vue'
import LithologyReview from './components/LithologyReview.vue'
import TrainingCenter from './components/TrainingCenter.vue'
import { locale, tr } from './i18n/index.js'

const apiUrl = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'
const view = ref('library')
const analyses = ref([])
const libraryFilters = ref({ project_id: '', borehole_id: '', depth_from: '', depth_to: '' })
const libraryPage = ref(1)
const libraryPageSize = ref(12)
const libraryView = ref('trays')
const runPageSize = 12
const runPage = ref(1)
const runOffset = computed(() => (runPage.value - 1) * runPageSize)
const selectedRun = ref(null)
const libraryTotal = ref(0)
const lithologyClasses = ref([])
const projects = ref([])
const loadingLibrary = ref(false)
const loadingProjects = ref(false)
const libraryError = ref('')
const catalogError = ref('')
const uploadError = ref('')
const error = ref('')
const uploading = ref(false)
const classifying = ref(false)
const segmenting = ref(false)
const savingSegmentId = ref(null)
const savingMetadataSegmentId = ref(null)
const catalogSaving = ref(false)
const exportingExcel = ref(false)
const saving = ref(false)
const saveMessage = ref('')
const job = ref(null)
watch(() => job.value?.core_segments?.length, count => {
  runPage.value = Math.min(runPage.value, Math.max(1, Math.ceil((count || 0) / runPageSize)))
})
const savedIntervals = ref({})
let pollTimer
let libraryRequestId = 0

const dirtyIntervals = computed(() => (job.value?.intervals || []).filter((interval) => {
  if (interval._isNew) return true
  const saved = savedIntervals.value[interval.id]
  return saved && ['depth_from', 'depth_to', 'lithology', 'description'].some((key) => interval[key] !== saved[key])
}))
const hasCoreLength = computed(() => Boolean(job.value?.core_segments?.some((run) => run.pixel_length != null)))
const needsClassification = computed(() => job.value?.core_segments?.some(run =>
  !job.value.lithology_predictions?.some(item => item.core_segment_id != null
    ? item.core_segment_id === run.id : item.sort_order === run.sort_order)
))
const depthsComplete = computed(() => {
  const runs = job.value?.core_segments || []
  return runs.length > 0 && runs.every((run) => run.depth_from != null && run.depth_to != null)
})

const resultGroups = computed(() => {
  if (!job.value) return []
  const groups = (job.value.core_segments || [])
    .slice(runOffset.value, runOffset.value + runPageSize)
    .map((segment, index) => ({
      id: `core-${segment.id}`,
      coreSegmentId: segment.id,
      label: `${tr('Керн', 'Kern')} ${String(runOffset.value + index + 1).padStart(2, '0')}`,
      imageUrl: `${apiUrl}${segment.image_url}`,
      intervals: segment.intervals || [],
    }))
  const unassigned = (job.value.intervals || []).filter((interval) => interval.core_segment_id == null)
  if (unassigned.length && runPage.value === 1) {
    groups.push({
      id: 'unassigned',
      label: job.value.core_segments?.length ? tr('Интервалы без участка', 'Bo‘lakka biriktirilmagan intervallar') : tr('Ящик керна', 'Kern qutisi'),
      imageUrl: `${apiUrl}${job.value.image_url}`,
      intervals: unassigned,
    })
  }
  return groups
})

function rememberIntervals(intervals = []) {
  savedIntervals.value = Object.fromEntries(intervals.map((interval) => [interval.id, {
    depth_from: interval.depth_from,
    depth_to: interval.depth_to,
    lithology: interval.lithology,
    description: interval.description,
  }]))
}

function rememberIntervalsWhenNew(intervals = []) {
  for (const interval of intervals) {
    if (!savedIntervals.value[interval.id]) {
      savedIntervals.value[interval.id] = {
        depth_from: interval.depth_from,
        depth_to: interval.depth_to,
        lithology: interval.lithology,
        description: interval.description,
      }
    }
  }
}

function showLibrary() {
  clearInterval(pollTimer)
  view.value = 'library'
  loadLibrary()
}

function navigate(viewName) {
  if (viewName === 'training') {
    clearInterval(pollTimer)
    view.value = 'training'
    return
  }
  showLibrary()
}

function beginNewAnalysis() {
  clearInterval(pollTimer)
  job.value = null
  uploadError.value = ''
  error.value = ''
  view.value = 'new'
}

async function loadLibrary({ filters = libraryFilters.value, page = libraryPage.value } = {}) {
  const requestId = ++libraryRequestId
  libraryFilters.value = { ...filters }
  libraryPage.value = page
  loadingLibrary.value = true
  libraryError.value = ''
  try {
    const params = new URLSearchParams({ view: libraryView.value, page: String(page), per_page: String(libraryPageSize.value) })
    for (const [key, value] of Object.entries(filters)) {
      if (value !== '' && value != null) params.set(key, String(value))
    }
    const response = await fetch(`${apiUrl}/api/analyses/search?${params}`)
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Не удалось загрузить изображения керна.')
    if (requestId !== libraryRequestId) return
    analyses.value = data.items
    libraryTotal.value = data.total
    libraryPage.value = data.page
  } catch (err) {
    if (requestId !== libraryRequestId) return
    libraryError.value = err.message || 'Не удалось подключиться к сервису анализа.'
    analyses.value = []
    libraryTotal.value = 0
  } finally {
    if (requestId === libraryRequestId) loadingLibrary.value = false
  }
}

function searchLibrary(filters) {
  libraryPage.value = 1
  return loadLibrary({ filters, page: 1 })
}

async function changeLibraryPage(page, mode = libraryView.value, size = libraryPageSize.value) {
  if (page < 1) return
  libraryView.value = mode
  libraryPageSize.value = size
  await loadLibrary({ page })
  await nextTick()
  document.querySelector('.archive-heading')?.scrollIntoView({ block: 'start' })
}

function removedAnalysis(id) {
  if (job.value?.id === id) job.value = null
  return loadLibrary()
}

async function changeRunPage(page) {
  runPage.value = page
  await nextTick()
  document.querySelector('.runs-section')?.scrollIntoView()
}

async function loadLithologyClasses() {
  try {
    const response = await fetch(`${apiUrl}/api/lithology-classes`)
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Не удалось загрузить классы литологии.')
    lithologyClasses.value = data
  } catch (err) {
    console.warn(err.message || 'Не удалось загрузить классы литологии.')
  }
}

async function loadProjects() {
  loadingProjects.value = true
  catalogError.value = ''
  try {
    const response = await fetch(`${apiUrl}/api/projects`)
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Не удалось загрузить проекты и скважины.')
    projects.value = data
  } catch (err) {
    catalogError.value = err.message || 'Не удалось загрузить проекты и скважины.'
  } finally {
    loadingProjects.value = false
  }
}

async function catalogRequest(url, method, payload = null) {
  if (catalogSaving.value) return
  catalogSaving.value = true
  catalogError.value = ''
  try {
    const response = await fetch(`${apiUrl}${url}`, {
      method,
      ...(payload ? {
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      } : {}),
    })
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Не удалось обновить каталог проектов и скважин.')
    await loadProjects()
    if (job.value?.id) await loadJob()
  } catch (err) {
    catalogError.value = err.message || 'Не удалось обновить каталог проектов и скважин.'
  } finally {
    catalogSaving.value = false
  }
}

function createProject(name) {
  return catalogRequest('/api/projects', 'POST', { name })
}

function renameProject({ id, name }) {
  return catalogRequest(`/api/projects/${id}`, 'PUT', { name })
}

function deleteProject(id) {
  if (Number(libraryFilters.value.project_id) === id) {
    libraryFilters.value = { ...libraryFilters.value, project_id: '', borehole_id: '' }
  }
  return catalogRequest(`/api/projects/${id}`, 'DELETE')
}

function createBorehole({ project_id, identifier }) {
  return catalogRequest(`/api/projects/${project_id}/boreholes`, 'POST', { identifier })
}

function renameBorehole({ id, identifier }) {
  return catalogRequest(`/api/boreholes/${id}`, 'PUT', { identifier })
}

function deleteBorehole(id) {
  if (Number(libraryFilters.value.borehole_id) === id) {
    libraryFilters.value = { ...libraryFilters.value, borehole_id: '' }
  }
  return catalogRequest(`/api/boreholes/${id}`, 'DELETE')
}

async function openAnalysis(id, segmentId = null) {
  clearInterval(pollTimer)
  error.value = ''
  try {
    const response = await fetch(`${apiUrl}/api/analyses/${id}`)
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Не удалось открыть это изображение керна.')
    job.value = data
    selectedRun.value = segmentId
    const index = data.core_segments.findIndex(run => run.id === segmentId)
    runPage.value = 1 + Math.floor(Math.max(0, index) / runPageSize)
    rememberIntervals(data.intervals)
    saveMessage.value = ''
    view.value = 'review'
    await nextTick()
    if (index >= 0) document.getElementById('run-' + segmentId)?.scrollIntoView({ block: 'center' })
    else window.scrollTo(0, 0)
  } catch (err) {
    libraryError.value = err.message || 'Не удалось открыть это изображение керна.'
  }
}

async function startAnalysis(file) {
  selectedRun.value = null
  runPage.value = 1
  if (!file || uploading.value) return
  uploading.value = true
  uploadError.value = ''
  error.value = ''
  try {
    const body = new FormData()
    body.append('image', file)
    const response = await fetch(`${apiUrl}/api/analyses`, { method: 'POST', body })
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Не удалось загрузить изображение.')
    job.value = data
    rememberIntervals(data.intervals)
    view.value = 'review'
    await loadLibrary()
    pollTimer = setInterval(loadJob, 1800)
  } catch (err) {
    uploadError.value = err.message || 'Не удалось подключиться к сервису анализа.'
  } finally {
    uploading.value = false
  }
}

async function loadJob() {
  if (!job.value?.id) return
  try {
    const response = await fetch(`${apiUrl}/api/analyses/${job.value.id}`)
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Не удалось обновить статус анализа.')
    job.value = data
    rememberIntervalsWhenNew(data.intervals)
    if (['ready_for_detection', 'awaiting_segmentation_model', 'awaiting_lithology_model', 'segmentation_complete', 'complete', 'failed'].includes(data.status)) {
      clearInterval(pollTimer)
    }
    if (['segmentation_complete', 'complete'].includes(data.status)) await loadLibrary()
  } catch (err) {
    clearInterval(pollTimer)
    error.value = err.message || 'Не удалось обновить статус анализа.'
  }
}

function detectionsSaved(data) {
  job.value = data
  rememberIntervals(data.intervals)
  error.value = ''
  saveMessage.value = ''
  loadLibrary()
}

async function requestClassification() {
  if (!job.value?.id || classifying.value) return
  classifying.value = true
  error.value = ''
  try {
    const response = await fetch(`${apiUrl}/api/analyses/${job.value.id}/classify`, { method: 'POST' })
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Не удалось добавить классификацию литологии в очередь.')
    job.value = data
    clearInterval(pollTimer)
    pollTimer = setInterval(loadJob, 1800)
  } catch (err) {
    error.value = err.message || 'Не удалось добавить классификацию литологии в очередь.'
  } finally {
    classifying.value = false
  }
}

async function retrySegmentation() {
  if (!job.value?.id || segmenting.value) return
  segmenting.value = true
  error.value = ''
  try {
    const response = await fetch(`${apiUrl}/api/analyses/${job.value.id}/segment`, { method: 'POST' })
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Не удалось добавить распознавание керна в очередь.')
    job.value = data
    clearInterval(pollTimer)
    pollTimer = setInterval(loadJob, 1800)
  } catch (err) {
    error.value = err.message || 'Не удалось добавить распознавание керна в очередь.'
  } finally {
    segmenting.value = false
  }
}

function updateInterval({ id, field, value }) {
  if (!job.value) return
  const update = (items = []) => items.map((interval) => interval.id === id ? { ...interval, [field]: value } : interval)
  job.value.intervals = update(job.value.intervals)
  job.value.core_segments = (job.value.core_segments || []).map((segment) => ({
    ...segment,
    intervals: update(segment.intervals),
  }))
  saveMessage.value = ''
}

function addManualInterval(coreSegmentId) {
  const segment = (job.value?.core_segments || []).find((item) => item.id === coreSegmentId)
  if (!segment) return
  const orderedIntervals = [...(segment.intervals || [])].sort((left, right) => Number(left.depth_from) - Number(right.depth_from))
  const previousEnd = orderedIntervals.length ? orderedIntervals[orderedIntervals.length - 1].depth_to : null
  const draft = {
    id: `draft-${Date.now()}-${Math.random().toString(16).slice(2)}`,
    core_segment_id: coreSegmentId,
    sort_order: (segment.intervals || []).length,
    depth_from: previousEnd ?? segment.depth_from ?? '',
    depth_to: segment.depth_to ?? '',
    predicted_depth_from: null,
    predicted_depth_to: null,
    predicted_lithology: null,
    lithology: 'Unknown / Unclassified',
    predicted_description: null,
    description: '',
    confidence: null,
    corrected: true,
    _isNew: true,
  }
  job.value.intervals = [...(job.value.intervals || []), draft]
  job.value.core_segments = job.value.core_segments.map((item) => item.id === coreSegmentId
    ? { ...item, intervals: [...(item.intervals || []), draft] }
    : item)
  saveMessage.value = ''
}

async function saveSegmentMeasurements(payload) {
  if (!job.value?.id || savingSegmentId.value != null) return
  if (dirtyIntervals.value.length) {
    error.value = 'Сначала сохраните изменения интервалов литологии, затем меняйте измерения участка керна.'
    return
  }
  savingSegmentId.value = payload.id
  error.value = ''
  try {
    const response = await fetch(`${apiUrl}/api/analyses/${job.value.id}/segments/${payload.id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ depth_from: payload.depth_from, depth_to: payload.depth_to, length_mm: payload.length_mm }),
    })
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Не удалось сохранить измерения участка.')
    job.value = data
    rememberIntervals(data.intervals)
    saveMessage.value = 'Измерения участка сохранены.'
    await loadLibrary()
  } catch (err) {
    error.value = err.message || 'Не удалось сохранить измерения участка.'
  } finally {
    savingSegmentId.value = null
  }
}

async function saveCoreMetadata(payload) {
  if (!job.value?.id || savingMetadataSegmentId.value != null) return
  savingMetadataSegmentId.value = payload.id
  error.value = ''
  try {
    const response = await fetch(`${apiUrl}/api/analyses/${job.value.id}/segments/${payload.id}/metadata`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project_id: payload.project_id, borehole_id: payload.borehole_id }),
    })
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Не удалось сохранить проект и скважину.')
    job.value = data
    await loadLibrary()
  } catch (err) {
    error.value = err.message || 'Не удалось сохранить проект и скважину.'
  } finally {
    savingMetadataSegmentId.value = null
  }
}

async function exportLithologyExcel() {
  if (!job.value?.id || exportingExcel.value || dirtyIntervals.value.length) return
  exportingExcel.value = true
  error.value = ''
  try {
    const response = await fetch(`${apiUrl}/api/analyses/${job.value.id}/export.xlsx?lang=${locale.value}`)
    if (!response.ok) {
      const data = await response.json()
      throw new Error(data.error || 'Не удалось экспортировать описание литологии.')
    }
    const file = URL.createObjectURL(await response.blob())
    const link = document.createElement('a')
    const baseName = (job.value.filename || `analysis-${job.value.id.slice(0, 8)}`)
      .replace(/\.[^.]+$/, '')
      .replace(/[^\p{L}\p{N}._-]+/gu, '-')
    link.href = file
    link.download = `${baseName}-lithology.xlsx`
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(file), 1000)
  } catch (err) {
    error.value = err.message || 'Не удалось экспортировать описание литологии.'
  } finally {
    exportingExcel.value = false
  }
}

async function saveCorrections() {
  if (!job.value || !dirtyIntervals.value.length || saving.value) return
  saving.value = true
  error.value = ''
  saveMessage.value = ''
  try {
    for (const interval of dirtyIntervals.value) {
      if (interval.depth_from === '' || interval.depth_to === '' || !Number.isFinite(Number(interval.depth_from)) || !Number.isFinite(Number(interval.depth_to)) || Number(interval.depth_from) < 0 || Number(interval.depth_to) <= Number(interval.depth_from)) {
        throw new Error('Для каждого интервала укажите корректную начальную глубину и большую конечную глубину.')
      }
      if (!interval.lithology?.trim()) {
        throw new Error('Перед сохранением укажите класс литологии для каждого интервала.')
      }
      const url = interval._isNew
        ? `${apiUrl}/api/analyses/${job.value.id}/segments/${interval.core_segment_id}/intervals`
        : `${apiUrl}/api/analyses/${job.value.id}/intervals/${interval.id}`
      const response = await fetch(url, {
        method: interval._isNew ? 'POST' : 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          depth_from: interval.depth_from,
          depth_to: interval.depth_to,
          lithology: interval.lithology,
          description: interval.description,
        }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.error || 'Не удалось сохранить изменения интервала.')
      const replace = (items = []) => items.map((item) => item.id === interval.id ? data : item)
      job.value.intervals = replace(job.value.intervals)
      job.value.core_segments = (job.value.core_segments || []).map((segment) => ({ ...segment, intervals: replace(segment.intervals) }))
    }
    rememberIntervals(job.value.intervals)
    saveMessage.value = 'Исправления сохранены вместе с исходными прогнозами модели.'
  } catch (err) {
    error.value = err.message || 'Не удалось сохранить исправления.'
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  loadLibrary()
  loadLithologyClasses()
  loadProjects()
})
watchEffect(() => {
  document.documentElement.lang = locale.value
  document.title = locale.value === 'uz' ? 'CoreLit · Kern ish maydoni' : 'CoreLit · Рабочее пространство керна'
})
onBeforeUnmount(() => clearInterval(pollTimer))
</script>

<template>
  <main class="shell">
    <AppHeader :active-view="view" @navigate="navigate" @new-analysis="beginNewAnalysis" />
    <AnalysisLibrary v-if="view === 'library'" :mode="libraryView" @removed="removedAnalysis"
       :analyses="analyses" :projects="projects" :filters="libraryFilters" :page="libraryPage" :page-size="libraryPageSize" :total="libraryTotal" :loading="loadingLibrary" :error="libraryError" :api-url="apiUrl" @open="openAnalysis" @new-analysis="beginNewAnalysis" @search="searchLibrary" @page-change="changeLibraryPage" />
    <CoreUploadView v-else-if="view === 'new'" :uploading="uploading" :error="uploadError" @upload="startAnalysis" @upload-error="uploadError = $event" />
    <TrainingCenter v-else-if="view === 'training'" />
    <template v-else-if="view === 'review' && job">
      <CoreSegmentationReview :job="job" :page="runPage" :page-size="runPageSize" :selected-run="selectedRun"
        @page-change="changeRunPage" :review-busy="classifying || saving" :dirty-intervals="!!dirtyIntervals.length" @detections-saved="detectionsSaved" :api-url="apiUrl" :segmenting="segmenting" :saving-segment-id="savingSegmentId" :saving-metadata-segment-id="savingMetadataSegmentId" :projects="projects" :catalog-saving="catalogSaving || loadingProjects" :catalog-error="catalogError" :error="error" @navigate="showLibrary" @retry-segmentation="retrySegmentation" @save-measurements="saveSegmentMeasurements" @save-core-metadata="saveCoreMetadata" @create-project="createProject" @rename-project="renameProject" @delete-project="deleteProject" @create-borehole="createBorehole" @rename-borehole="renameBorehole" @delete-borehole="deleteBorehole" />
      <section v-if="job.core_segments?.length" class="classifier-launch">
        <div><span class="section-kicker">{{ tr('КЛАССИФИКАТОР ЛИТОЛОГИИ DCID', 'DCID LITOLOGIYA TASNIFLAGICHI') }}</span><p>{{ ['classification_queued', 'classifying_lithology'].includes(job.status) ? tr('Классифицируем текстуры керна…', 'Kern teksturalari tasniflanmoqda…') : job.status === 'complete' ? tr('Прогнозы готовы к проверке.', 'Bashoratlar tekshirishga tayyor.') : tr('Фрагменты изображения будут сопоставлены с глубиной после ввода её начального и конечного значений. Вы также можете создать интервалы вручную.', 'Boshlang‘ich va yakuniy chuqurlik kiritilgach, rasm bo‘laklari chuqurlik bilan bog‘lanadi. Intervallarni qo‘lda ham yaratishingiz mumkin.') }}</p></div>
        <button v-if="['segmentation_complete', 'awaiting_lithology_model', 'failed'].includes(job.status) && needsClassification" class="primary-button" :disabled="classifying || !!dirtyIntervals.length" @click="requestClassification">{{ classifying ? tr('Добавление в очередь…', 'Navbatga qo‘shilmoqda…') : tr('Классифицировать литологию', 'Litologiyani tasniflash') }}<span>↗</span></button>
      </section>
      <LithologyReview v-if="resultGroups.length" :groups="resultGroups" :job="job" :lithology-classes="lithologyClasses" :dirty-count="dirtyIntervals.length" :saving="saving" :exporting="exportingExcel" :save-message="saveMessage" @update-interval="updateInterval" @add-interval="addManualInterval" @save="saveCorrections" @export="exportLithologyExcel" />
      <section class="workflow-summary" :aria-label="tr('Этапы анализа', 'Tahlil bosqichlari')">
        <div class="workflow-summary-heading"><div><span class="section-kicker">{{ tr('ЭТАПЫ АНАЛИЗА', 'TAHLIL BOSQICHLARI') }}</span><h2>{{ tr('От снимка ящика до измерений', 'Quti rasmlaridan o‘lchovlargacha') }}</h2></div><span class="workflow-local"><i></i> {{ tr('ЛОКАЛЬНАЯ ОБРАБОТКА', 'MAHALLIY QAYTA ISHLASH') }}</span></div>
        <div class="workflow-summary-steps">
          <div class="summary-step complete"><span>01</span><div><b>{{ tr('Изображение получено', 'Rasm qabul qilindi') }}</b><small>{{ tr('Снимок ящика сохранён', 'Quti rasmi saqlandi') }}</small></div><i>✓</i></div><span class="summary-connector"></span>
          <div class="summary-step" :class="{ active: ['segment_queued', 'processing_image'].includes(job.status), complete: !!job.core_segments?.length }"><span>02</span><div><b>{{ tr('Маски ящика и керна', 'Quti va kern maskalari') }}</b><small>{{ tr('Сегментация объектов', 'Obyektlarni segmentlash') }}</small></div><i>{{ job.core_segments?.length ? '✓' : '·' }}</i></div><span class="summary-connector"></span>
          <div class="summary-step" :class="{ complete: hasCoreLength }"><span>03</span><div><b>{{ tr('Оценка длины', 'Uzunlikni baholash') }}</b><small>{{ tr('Ось маски и масштаб', 'Maska o‘qi va masshtab') }}</small></div><i>{{ hasCoreLength ? '✓' : '·' }}</i></div><span class="summary-connector"></span>
          <div class="summary-step" :class="{ complete: depthsComplete, active: job.core_segments?.length && !depthsComplete }">
            <span>04</span>
            <div><b>{{ tr('Ввод глубины', 'Chuqurlikni kiritish') }}</b><small>{{ tr('Начало и конец каждого участка', 'Har bir bo‘lakning boshi va oxiri') }}</small></div>
            <i>{{ depthsComplete ? '✓' : '·' }}</i>
          </div>
        </div>
      </section>
    </template>
    <footer><span>CORELIT <b>·</b> {{ tr('РАБОЧЕЕ ПРОСТРАНСТВО ДЛЯ КЕРНА', 'KERN BILAN ISHLASH MAYDONI') }}</span><span>{{ tr('От полевых данных к геологическому журналу.', 'Dala ma’lumotlaridan geologik jurnalga.') }}</span></footer>
  </main>
</template>
