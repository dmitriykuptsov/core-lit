<script setup>
const props = defineProps({ interval: { type: Object, required: true }, index: { type: Number, required: true } })
const emit = defineEmits(['update'])
const lithologyOptions = [
  'Sandstone', 'Siltstone', 'Mudstone', 'Shale', 'Claystone', 'Conglomerate', 'Breccia',
  'Limestone', 'Dolostone', 'Chert', 'Coal', 'Evaporite', 'Granite', 'Diorite', 'Gabbro',
  'Basalt', 'Andesite', 'Rhyolite', 'Tuff', 'Schist', 'Gneiss', 'Quartzite', 'Marble',
]

function update(field, event) {
  const value = event.target.type === 'number' ? Number(event.target.value) : event.target.value
  emit('update', { id: props.interval.id, field, value })
}

</script>

<template>
  <article class="interval-card">
    <div class="interval-title"><span class="interval-index">{{ String(index + 1).padStart(2, '0') }}</span>
      <span class="depth-range">{{ Number(interval.depth_from).toFixed(2) }} — {{ Number(interval.depth_to).toFixed(2) }} m</span>
      <span v-if="interval.corrected" class="edited-tag">EDITED</span>
      <span v-else-if="interval.confidence != null" class="confidence">{{ Math.round(interval.confidence * 100) }}%</span>
    </div>
    <div class="depth-inputs">
      <label>FROM (m)<input type="number" min="0" step="0.01" :value="interval.depth_from" @input="update('depth_from', $event)" /></label>
      <span>→</span>
      <label>TO (m)<input type="number" min="0" step="0.01" :value="interval.depth_to" @input="update('depth_to', $event)" /></label>
    </div>
    <label class="field-label">LITHOLOGY
      <select class="lithology-select" :value="interval.lithology" @change="update('lithology', $event)">
        <optgroup v-if="!lithologyOptions.includes(interval.lithology)" label="Detected model label"><option :value="interval.lithology">{{ interval.lithology }}</option></optgroup>
        <option v-for="option in lithologyOptions" :key="option" :value="option">{{ option }}</option>
      </select>
    </label>
    <label class="field-label">LITHOLOGICAL DESCRIPTION<textarea rows="3" :value="interval.description" placeholder="Describe grain size, colour, texture, structures…" @input="update('description', $event)"></textarea></label>
    <div v-if="interval.predicted_lithology || interval.predicted_description" class="model-output">
      <span>ORIGINAL MODEL PREDICTION</span>
      <p><b>{{ interval.predicted_lithology || 'Lithology not provided' }}</b><span v-if="interval.predicted_description"> · {{ interval.predicted_description }}</span></p>
    </div>
  </article>
</template>
