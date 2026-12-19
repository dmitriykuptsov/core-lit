<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'

defineProps({ uploading: Boolean, error: { type: String, default: '' } })
const emit = defineEmits(['upload', 'upload-error'])
const file = ref(null)
const preview = ref('')
const dragOver = ref(false)
const fileSize = computed(() => file.value ? `${(file.value.size / 1024 / 1024).toFixed(1)} MB` : '')

function chooseFile(candidate) {
  if (!candidate) return
  if (!candidate.type.startsWith('image/')) {
    emit('upload-error', 'Choose an image file to continue.')
    return
  }
  if (candidate.size > 25 * 1024 * 1024) {
    emit('upload-error', 'Image must be smaller than 25 MB.')
    return
  }
  if (preview.value) URL.revokeObjectURL(preview.value)
  file.value = candidate
  preview.value = URL.createObjectURL(candidate)
  emit('upload-error', '')
}

function onInput(event) {
  chooseFile(event.target.files?.[0])
  event.target.value = ''
}

function removeFile() {
  if (preview.value) URL.revokeObjectURL(preview.value)
  preview.value = ''
  file.value = null
  emit('upload-error', '')
}

onBeforeUnmount(() => {
  if (preview.value) URL.revokeObjectURL(preview.value)
})
</script>

<template>
  <section class="upload-view">
    <section class="intro">
      <div class="eyebrow"><span></span> GEOLOGICAL CORE WORKSPACE</div>
      <h1>From core box<br /><em>to core log.</em></h1>
      <p class="lede">Upload a photograph of your core box to detect and review each extracted core.</p>
    </section>
    <section class="workspace" aria-label="Core photo upload">
      <div class="section-heading">
        <div><div class="step-label">STEP 01 <span>—</span> IMAGE</div><h2>Upload core photo</h2></div>
        <span class="format-note">JPG, PNG, TIFF <b>·</b> Up to 25 MB</span>
      </div>
      <label v-if="!preview" class="dropzone" :class="{ 'is-over': dragOver }"
        @dragover.prevent="dragOver = true" @dragleave.prevent="dragOver = false"
        @drop.prevent="dragOver = false; chooseFile($event.dataTransfer.files?.[0])">
        <input type="file" accept="image/jpeg,image/png,image/tiff,.tif,.tiff" @change="onInput" />
        <span class="upload-icon"><svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5M4 15v4a1 1 0 001 1h14a1 1 0 001-1v-4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg></span>
        <strong>Drop your core box photo here</strong>
        <span class="drop-hint">or <u>browse files</u> on your device</span>
        <span class="drop-foot"><span>◎</span> For best results, photograph the full box from directly above</span>
      </label>
      <div v-else class="preview-card">
        <img :src="preview" alt="Selected core box photograph" />
        <div class="preview-meta"><div><strong>{{ file.name }}</strong><span>{{ fileSize }} · Ready to analyze</span></div><button class="text-button" @click="removeFile">Remove image</button></div>
      </div>
      <p v-if="error" class="error-message" role="alert">{{ error }}</p>
      <div class="actions">
        <button class="primary-button" :disabled="!file || uploading" @click="emit('upload', file)"><span v-if="uploading" class="spinner"></span>{{ uploading ? 'Uploading…' : 'Extract core slices' }}<span v-if="!uploading">↗</span></button>
        <span class="secure-note"><span>⌑</span> Your images stay in your workspace</span>
      </div>
    </section>
  </section>
</template>
