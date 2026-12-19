<script setup>
import LithologyIntervalEditor from './LithologyIntervalEditor.vue'

defineProps({
  groups: { type: Array, default: () => [] },
  job: { type: Object, required: true },
  dirtyCount: { type: Number, default: 0 },
  saving: Boolean,
  saveMessage: { type: String, default: '' },
})
const emit = defineEmits(['update-interval', 'save'])
</script>

<template>
  <section v-for="group in groups" :key="group.id" class="results-section" aria-label="Lithology classification results">
    <div class="results-heading">
      <div><div class="step-label">STEP 03 <span>—</span> LITHOLOGY</div><h2>{{ group.label }} intervals</h2></div>
      <div class="result-count">{{ group.intervals.length }} INTERVAL{{ group.intervals.length === 1 ? '' : 'S' }}</div>
    </div>
    <div class="results-layout">
      <div class="core-image-panel">
        <div class="panel-label"><span>{{ group.label.toUpperCase() }}</span><span>Extracted core image</span></div>
        <img :src="group.imageUrl" :alt="`${group.label} from ${job.filename}`" />
        <div class="image-caption"><span class="image-dot"></span>{{ group.label }} · {{ job.filename }}</div>
      </div>
      <div class="interval-panel">
        <div class="panel-label"><span>DEPTH &amp; LITHOLOGICAL DESCRIPTION</span><span>Scroll to review all</span></div>
        <div class="interval-list">
          <LithologyIntervalEditor v-for="(interval, index) in group.intervals" :key="interval.id" :interval="interval" :index="index" @update="emit('update-interval', $event)" />
        </div>
        <div class="save-bar">
          <span>{{ dirtyCount ? `${dirtyCount} unsaved change${dirtyCount === 1 ? '' : 's'}` : saveMessage || 'Predictions and edits are stored together' }}</span>
          <button class="primary-button" :disabled="!dirtyCount || saving" @click="emit('save')">{{ saving ? 'Saving…' : 'Save corrections' }}<span>↗</span></button>
        </div>
      </div>
    </div>
    <p v-if="dirtyCount" class="feedback-note">Saved corrections can be used as human-reviewed examples for future model fine-tuning.</p>
  </section>
</template>
