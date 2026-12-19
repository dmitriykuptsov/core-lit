<script setup>
defineProps({
  job: { type: Object, required: true },
  apiUrl: { type: String, required: true },
  classifying: Boolean,
  segmenting: Boolean,
  error: { type: String, default: '' },
})
const emit = defineEmits(['classify', 'retry-segmentation'])
const hasSegments = (job) => (job.core_segments?.length || 0) > 0

function statusLabel(status) {
  return ({
    segment_queued: 'Segmenting core box',
    processing_image: 'Reading image and box markings',
    awaiting_segmentation_model: 'Segmentation model needed',
    segmentation_complete: 'Cores segmented',
    classification_queued: 'Classification queued',
    awaiting_lithology_model: 'Lithology model needed',
    complete: 'Classified',
    failed: 'Failed',
  })[status] || status
}
</script>

<template>
  <section class="segmentation-section" aria-label="Core segmentation review">
    <div class="results-heading"><div><div class="step-label">STEP 02 <span>—</span> CORE DETECTION</div><h2>Extracted core runs</h2></div><div class="result-count">{{ job.core_segments?.length || 0 }} CORE RUN{{ job.core_segments?.length === 1 ? '' : 'S' }}</div></div>
    <div v-if="hasSegments(job)" class="segmentation-layout">
      <div class="segmented-image-panel"><div class="panel-label"><span>DETECTED CORE REGIONS</span><span>{{ job.filename }}</span></div>
        <div class="segmented-image-wrap"><img :src="`${apiUrl}${job.image_url}`" :alt="`Core box: ${job.filename}`" />
          <img v-if="job.segmentation_overlay_url" class="core-mask-overlay" :src="`${apiUrl}${job.segmentation_overlay_url}`" alt="Detected tray and core-run masks" />
          <span v-if="job.tray_box" class="tray-outline" :style="{ left: `${job.tray_box.x * 100}%`, top: `${job.tray_box.y * 100}%`, width: `${job.tray_box.width * 100}%`, height: `${job.tray_box.height * 100}%` }"><b>BOX</b></span>
          <span v-for="(segment, index) in job.core_segments" :key="segment.id" class="segment-outline" :style="{ left: `${segment.x * 100}%`, top: `${segment.y * 100}%`, width: `${segment.width * 100}%`, height: `${segment.height * 100}%` }"><b>{{ String(index + 1).padStart(2, '0') }}</b></span>
        </div>
      </div>
      <div class="segment-side"><div class="panel-label"><span>MASKED CORE RUNS</span><span>Ordered by box position</span></div>
        <div class="segment-list"><article v-for="(segment, index) in job.core_segments" :key="segment.id" class="segment-card"><img :src="`${apiUrl}${segment.image_url}`" :alt="`Core run ${index + 1}`" /><div><strong>Core run {{ String(index + 1).padStart(2, '0') }}</strong><span v-if="segment.depth_from != null && segment.depth_to != null">{{ Number(segment.depth_from).toFixed(2) }} — {{ Number(segment.depth_to).toFixed(2) }} m</span><span v-else-if="segment.depth_from != null">From {{ Number(segment.depth_from).toFixed(2) }} m · end not read</span><span v-else>Depth markers not assigned</span><span v-if="segment.length_mm">Approx. length: {{ Number(segment.length_mm).toFixed(1) }} mm</span><span v-if="segment.pixel_length">Mask-axis length: {{ Math.round(segment.pixel_length) }} px</span></div></article></div>
        <div class="classify-bar"><span>Core runs and OCR depth estimates are ready for review.</span><button class="primary-button" :disabled="classifying || ['classification_queued', 'awaiting_lithology_model', 'complete'].includes(job.status)" @click="emit('classify')">{{ classifying ? 'Queueing…' : 'Classify lithology' }}<span>↗</span></button></div>
      </div>
    </div>
    <div v-else class="segmentation-empty"><span class="segment-symbol">▤</span><strong>{{ job.status === 'failed' ? 'No core runs were detected' : job.status === 'awaiting_segmentation_model' ? 'Core detection is not connected yet' : 'Waiting for core detection' }}</strong>
      <p>{{ job.error || (job.status === 'awaiting_segmentation_model' ? 'The image is saved. Add a trained core segmentation checkpoint to extract each core here.' : 'The image is queued for core-box detection. Each extracted core will appear here when processing finishes.') }}</p>
      <div class="segmentation-state"><span class="analysis-status"></span>{{ statusLabel(job.status) }}</div>
      <button v-if="['awaiting_segmentation_model', 'failed'].includes(job.status)" class="primary-button retry-segmentation" :disabled="segmenting" @click="emit('retry-segmentation')">{{ segmenting ? 'Queueing…' : 'Retry core detection' }}<span>↻</span></button>
    </div>
    <div v-if="!hasSegments(job) && job.tray_box" class="tray-preview"><div class="panel-label"><span>DETECTED BOX · REVIEW</span><span>{{ job.filename }}</span></div><div class="segmented-image-wrap"><img :src="`${apiUrl}${job.image_url}`" :alt="`Detected tray box in ${job.filename}`" /><span class="tray-outline" :style="{ left: `${job.tray_box.x * 100}%`, top: `${job.tray_box.y * 100}%`, width: `${job.tray_box.width * 100}%`, height: `${job.tray_box.height * 100}%` }"><b>BOX</b></span></div></div>
    <div v-if="job.ocr_results?.engine" class="ocr-review">
      <div class="panel-label"><span>BOX MARKINGS · OCR REVIEW</span><span>{{ job.ocr_results.depth_ranges?.length || 0 }} DEPTH RANGES</span></div>
      <p v-if="job.ocr_results.error" class="ocr-error">{{ job.ocr_results.error }}</p>
      <div v-if="job.ocr_results.depth_ranges?.length" class="ocr-ranges">
        <span v-for="(range, index) in job.ocr_results.depth_ranges" :key="`${range.text}-${index}`">{{ range.from }}–{{ range.to }} <small>{{ range.confidence }}% · “{{ range.text }}”</small></span>
      </div>
      <div v-if="job.ocr_results.depth_labels?.length" class="ocr-ranges ocr-markers"><span v-for="(label, index) in job.ocr_results.depth_labels" :key="`depth-${index}`">{{ label.depth }} <small>{{ label.confidence }}%</small></span></div>
      <p v-else-if="!job.ocr_results.error" class="ocr-note">No depth-like numeric ranges were detected.</p>
      <details v-if="job.ocr_results.detections?.length"><summary>Review {{ job.ocr_results.detections.length }} recognized text lines</summary><ul><li v-for="(line, index) in job.ocr_results.detections" :key="index">{{ line.text }} <small>{{ line.confidence }}%</small></li></ul></details>
      <p class="ocr-note">Run depth ranges are associated by OCR marker order and image position. Confirm readings before using them.</p>
    </div>
    <p v-if="error" class="error-message" role="alert">{{ error }}</p>
  </section>
</template>
