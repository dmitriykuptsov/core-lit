<script setup>
import { computed } from 'vue'
import { tr } from '../i18n/index.js'

const props = defineProps({
  page: { type: Number, required: true },
  total: { type: Number, required: true },
  pageSize: { type: Number, required: true },
  label: { type: String, required: true },
})
const emit = defineEmits(['change'])
const pages = computed(() => Math.ceil(props.total / props.pageSize))
const first = computed(() => (props.page - 1) * props.pageSize + 1)
const last = computed(() => Math.min(props.page * props.pageSize, props.total))
const numbers = computed(() => {
  const start = Math.max(1, Math.min(props.page - 2, pages.value - 4))
  return Array.from({ length: Math.min(5, pages.value) }, (_, i) => start + i)
})
function jump(event) {
  const page = Math.min(pages.value, Math.max(1, Math.trunc(event.target.valueAsNumber)))
  event.target.value = props.page
  if (page && page !== props.page) emit('change', page)
}
</script>

<template>
  <nav v-if="pages > 1" class="archive-pagination" :aria-label="label">
    <span class="archive-page-range" aria-live="polite">{{ first }}–{{ last }} {{ tr('из', ' / ') }} {{ total }}</span>
    <div class="archive-page-controls">
      <button type="button" :disabled="page <= 1" :aria-label="tr('Предыдущая страница', 'Oldingi sahifa')" @click="emit('change', page - 1)">‹</button>
      <button v-for="n in numbers" :key="n" type="button" :class="{ active: n === page }" :aria-current="n === page ? 'page' : undefined" @click="n !== page && emit('change', n)">{{ n }}</button>
      <button type="button" :disabled="page >= pages" :aria-label="tr('Следующая страница', 'Keyingi sahifa')" @click="emit('change', page + 1)">›</button>
    </div>
    <label class="jump">{{ tr('Страница', 'Sahifa') }}
      <input type="number" min="1" :max="pages" :value="page" @change="jump" @keydown.enter.prevent="$event.target.blur()" /> / {{ pages }}
    </label>
  </nav>
</template>

<style scoped>
.archive-pagination { flex-wrap: wrap; margin: 16px 0; gap: 12px; align-items: center }
.archive-page-range, .jump { color: #47657b; font-size: 12px }
.archive-page-controls button { font-size: 12px; padding: 0 5px }
.jump { display: flex; align-items: center; gap: 8px }
.jump input { color: var(--core-marine); border: 1px solid var(--core-line); border-radius: 8px; width: 68px; padding: 6px }
@media (max-width: 560px) {
  .archive-pagination { flex-direction: row; padding: 10px }
  .archive-page-controls { order: 1; width: 100%; justify-content: center; gap: 3px }
  .archive-page-controls button { min-width: 0; padding: 0 3px; flex: 1; max-width: 40px }
}
</style>
