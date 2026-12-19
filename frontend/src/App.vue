<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import AnalysisLibrary from './components/AnalysisLibrary.vue'
import AppHeader from './components/AppHeader.vue'
import CoreSegmentationReview from './components/CoreSegmentationReview.vue'
import CoreUploadView from './components/CoreUploadView.vue'
import LithologyReview from './components/LithologyReview.vue'

const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:5000'
const view = ref('library')
const analyses = ref([])
const loadingLibrary = ref(false)
const libraryError = ref('')
const uploadError = ref('')
const error = ref('')
const uploading = ref(false)
const classifying = ref(false)
const segmenting = ref(false)
const saving = ref(false)
const saveMessage = ref('')
const job = ref(null)
const savedIntervals = ref({})
let pollTimer

const dirtyIntervals = computed(() => (job.value?.intervals || []).filter((interval) => {
  const saved = savedIntervals.value[interval.id]
  return saved && ['depth_from', 'depth_to', 'lithology', 'description'].some((key) => interval[key] !== saved[key])
}))

const resultGroups = computed(() => {
  if (!job.value) return []
  const groups = (job.value.core_segments || [])
    .map((segment, index) => ({
      id: `core-${segment.id}`,
      label: `Core ${String(index + 1).padStart(2, '0')}`,
      imageUrl: `${apiUrl}${segment.image_url}`,
      intervals: segment.intervals || [],
    }))
    .filter((group) => group.intervals.length)
  const unassigned = (job.value.intervals || []).filter((interval) => interval.core_segment_id == null)
  if (unassigned.length) {
    groups.push({
      id: 'unassigned',
      label: job.value.core_segments?.length ? 'Unassigned intervals' : 'Core box',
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

function beginNewAnalysis() {
  clearInterval(pollTimer)
  job.value = null
  uploadError.value = ''
  error.value = ''
  view.value = 'new'
}

async function loadLibrary() {
  loadingLibrary.value = true
  libraryError.value = ''
  try {
    const response = await fetch(`${apiUrl}/api/analyses`)
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Could not load core images.')
    analyses.value = data
  } catch (err) {
    libraryError.value = err.message || 'Could not reach the analysis service.'
  } finally {
    loadingLibrary.value = false
  }
}

async function openAnalysis(id) {
  clearInterval(pollTimer)
  error.value = ''
  try {
    const response = await fetch(`${apiUrl}/api/analyses/${id}`)
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Could not open this core image.')
    job.value = data
    rememberIntervals(data.intervals)
    saveMessage.value = ''
    view.value = 'review'
  } catch (err) {
    libraryError.value = err.message || 'Could not open this core image.'
  }
}

async function startAnalysis(file) {
  if (!file || uploading.value) return
  uploading.value = true
  uploadError.value = ''
  error.value = ''
  try {
    const body = new FormData()
    body.append('image', file)
    const response = await fetch(`${apiUrl}/api/analyses`, { method: 'POST', body })
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Upload failed.')
    job.value = data
    rememberIntervals(data.intervals)
    view.value = 'review'
    await loadLibrary()
    pollTimer = setInterval(loadJob, 1800)
  } catch (err) {
    uploadError.value = err.message || 'Could not reach the analysis service.'
  } finally {
    uploading.value = false
  }
}

async function loadJob() {
  if (!job.value?.id) return
  try {
    const response = await fetch(`${apiUrl}/api/analyses/${job.value.id}`)
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Could not refresh analysis status.')
    job.value = data
    rememberIntervalsWhenNew(data.intervals)
    if (['awaiting_segmentation_model', 'awaiting_lithology_model', 'complete', 'failed'].includes(data.status)) {
      clearInterval(pollTimer)
    }
    if (data.status === 'complete') await loadLibrary()
  } catch (err) {
    clearInterval(pollTimer)
    error.value = err.message || 'Could not refresh analysis status.'
  }
}

async function requestClassification() {
  if (!job.value?.id || classifying.value) return
  classifying.value = true
  error.value = ''
  try {
    const response = await fetch(`${apiUrl}/api/analyses/${job.value.id}/classify`, { method: 'POST' })
    const data = await response.json()
    if (!response.ok) throw new Error(data.error || 'Could not queue lithology classification.')
    job.value = data
    clearInterval(pollTimer)
    pollTimer = setInterval(loadJob, 1800)
  } catch (err) {
    error.value = err.message || 'Could not queue lithology classification.'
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
    if (!response.ok) throw new Error(data.error || 'Could not queue core detection.')
    job.value = data
    clearInterval(pollTimer)
    pollTimer = setInterval(loadJob, 1800)
  } catch (err) {
    error.value = err.message || 'Could not queue core detection.'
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

async function saveCorrections() {
  if (!job.value || !dirtyIntervals.value.length || saving.value) return
  saving.value = true
  error.value = ''
  saveMessage.value = ''
  try {
    const updates = await Promise.all(dirtyIntervals.value.map(async (interval) => {
      const response = await fetch(`${apiUrl}/api/analyses/${job.value.id}/intervals/${interval.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          depth_from: interval.depth_from,
          depth_to: interval.depth_to,
          lithology: interval.lithology,
          description: interval.description,
        }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.error || 'Could not save interval edits.')
      return data
    }))
    const updated = new Map(updates.map((interval) => [interval.id, interval]))
    const update = (items = []) => items.map((interval) => updated.get(interval.id) || interval)
    job.value.intervals = update(job.value.intervals)
    job.value.core_segments = (job.value.core_segments || []).map((segment) => ({ ...segment, intervals: update(segment.intervals) }))
    rememberIntervals(job.value.intervals)
    saveMessage.value = 'Corrections saved with their original model predictions.'
  } catch (err) {
    error.value = err.message || 'Could not save corrections.'
  } finally {
    saving.value = false
  }
}

onMounted(loadLibrary)
onBeforeUnmount(() => clearInterval(pollTimer))
</script>

<template>
  <main class="shell">
    <AppHeader :active-view="view" @navigate="showLibrary" @new-analysis="beginNewAnalysis" />
    <AnalysisLibrary v-if="view === 'library'" :analyses="analyses" :loading="loadingLibrary" :error="libraryError" :api-url="apiUrl" @open="openAnalysis" @new-analysis="beginNewAnalysis" />
    <CoreUploadView v-else-if="view === 'new'" :uploading="uploading" :error="uploadError" @upload="startAnalysis" @upload-error="uploadError = $event" />
    <template v-else-if="view === 'review' && job">
      <CoreSegmentationReview :job="job" :api-url="apiUrl" :classifying="classifying" :segmenting="segmenting" :error="error" @classify="requestClassification" @retry-segmentation="retrySegmentation" />
      <LithologyReview v-if="resultGroups.length" :groups="resultGroups" :job="job" :dirty-count="dirtyIntervals.length" :saving="saving" :save-message="saveMessage" @update-interval="updateInterval" @save="saveCorrections" />
      <section class="pipeline" aria-label="Analysis pipeline">
        <div class="pipeline-title">YOUR ANALYSIS PIPELINE <span>· CORE IMAGE WORKFLOW</span></div>
        <div class="pipeline-steps">
          <div class="pipeline-step active"><span class="pipeline-number">01</span><div><strong>Core box</strong><small>Image upload</small></div><span class="check">✓</span></div>
          <span class="connector"></span><div class="pipeline-step"><span class="pipeline-number">02</span><div><strong>Core run masks</strong><small>YOLO segmentation, OCR &amp; length</small></div></div>
          <span class="connector"></span><div class="pipeline-step"><span class="pipeline-number">03</span><div><strong>Lithology</strong><small>Model classification</small></div></div>
          <span class="connector"></span><div class="pipeline-step"><span class="pipeline-number">04</span><div><strong>Core log</strong><small>Structured output</small></div></div>
        </div>
      </section>
    </template>
    <footer><span>CORELIT <b>·</b> GEOLOGICAL IMAGE INTERPRETATION</span><span>Built for the field, refined in the lab.</span></footer>
  </main>
</template>
