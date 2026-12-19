<script setup>
defineProps({
  analyses: { type: Array, default: () => [] },
  loading: Boolean,
  error: { type: String, default: '' },
  apiUrl: { type: String, required: true },
})
const emit = defineEmits(['open', 'new-analysis'])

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
  <section class="library-section" aria-label="Core image library">
    <div class="library-heading">
      <div>
        <div class="eyebrow"><span></span> GEOLOGICAL CORE WORKSPACE</div>
        <h1>Classified <em>cores.</em></h1>
        <p class="lede">Open a core box image to review its segmented cores, depths, and lithological descriptions.</p>
      </div>
      <button class="primary-button" @click="emit('new-analysis')">Upload core box <span>＋</span></button>
    </div>
    <p v-if="error" class="error-message" role="alert">{{ error }}</p>
    <div v-if="loading" class="library-empty">Loading your core images…</div>
    <div v-else-if="!analyses.length" class="library-empty">
      <span class="empty-mark">C</span><strong>No core images yet</strong>
      <span>Upload a core box photograph to start an analysis.</span>
      <button class="text-button" @click="emit('new-analysis')">Upload your first image ↗</button>
    </div>
    <div v-else class="analysis-grid">
      <button v-for="analysis in analyses" :key="analysis.id" class="analysis-card" @click="emit('open', analysis.id)">
        <img :src="`${apiUrl}${analysis.image_url}`" :alt="analysis.filename" />
        <span class="analysis-card-content">
          <span class="analysis-card-title">{{ analysis.filename }}</span>
          <span class="analysis-card-meta"><span :class="['analysis-status', { ready: analysis.status === 'complete' }]"></span>{{ statusLabel(analysis.status) }}<span class="card-separator">·</span>{{ analysis.intervals?.length || 0 }} intervals · {{ analysis.core_segments?.length || 0 }} cores</span>
        </span>
        <span class="card-open">↗</span>
      </button>
    </div>
  </section>
</template>
