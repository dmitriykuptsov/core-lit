<script setup>
import { computed, onMounted, ref } from 'vue'
import { tr } from '../i18n/index.js'
import { displayDescription, translateLithology } from '../i18n/ru.js'
import { hasDepths, regionLabel } from '../intervals.js'

const props = defineProps({
  group: { type: Object, required: true },
  region: { type: Object, required: true },
})
const emit = defineEmits(['close', 'edit'])
const dialog = ref(null)
const row = computed(() => props.region.row)
const modelClass = computed(() => row.value?.predicted_lithology || (row.value?.id == null ? row.value?.lithology : null))
const description = computed(() => displayDescription(row.value?.description ?? row.value?.predicted_description,
  modelClass.value || row.value?.lithology))
const needsDepth = computed(() => !hasDepths(props.group) && props.group.intervals.length > 0)

onMounted(() => dialog.value.showModal())
</script>

<template>
  <dialog ref="dialog" class="core-region-dialog" aria-labelledby="region-title"
    @close="emit('close')" @click.self="dialog.close()">
    <article>
      <header>
        <span>{{ group.label }} · {{ regionLabel(group, region, tr('м', 'm')) }}</span>
        <button type="button" class="dismiss" :aria-label="tr('Закрыть', 'Yopish')" autofocus @click="dialog.close()">×</button>
      </header>
      <h2 id="region-title">{{ translateLithology(row?.lithology) || tr('Без классификации', 'Tasniflanmagan') }}</h2>
      <div v-if="modelClass" class="model">
        {{ tr('Прогноз модели', 'Model bashorati') }} · {{ translateLithology(modelClass) }}
        <b v-if="row.confidence != null">{{ (row.confidence * 100).toFixed(1) }}%</b>
      </div>
      <h3>{{ tr('Описание литологии', 'Litologiya tavsifi') }}</h3>
      <p v-if="description">{{ description }}</p>
      <p v-else-if="needsDepth">{{ tr('Укажите глубины керна, чтобы сопоставить интервалы с изображением.', 'Intervallarni tasvir bilan bog‘lash uchun kern chuqurliklarini kiriting.') }}</p>
      <p v-else-if="!row">{{ tr('Для этого участка нет интервала литологии.', 'Bu qism uchun litologiya intervali yo‘q.') }}</p>
      <p v-else>{{ tr('Описание пока не добавлено.', 'Tavsif hali kiritilmagan.') }}</p>
      <button v-if="row?.id != null" type="button" class="primary-button" @click="emit('edit')">
        {{ tr('Редактировать интервал', 'Intervalni tahrirlash') }} <span>↗</span>
      </button>
    </article>
  </dialog>
</template>

<style scoped>
dialog { width: min(440px, 92vw); max-height: 85vh; padding: 0; border: 0; border-radius: 18px; color: var(--core-marine); box-shadow: 0 16px 80px #082a4250; }
dialog::backdrop { background: #09223566; }
article { padding: 20px 24px 24px; overflow-wrap: anywhere; }
header, .model { display: flex; align-items: center; gap: 10px; }
header { justify-content: space-between; color: #506d80; font: 12px 'DM Mono', monospace; }
.dismiss { flex: none; width: 32px; height: 32px; border-radius: 50%; font-size: 21px; border: none; background: var(--core-marine-soft); color: var(--core-marine); cursor: pointer; }
h2 { font-size: 23px; margin: 14px 0; }
h3 { font-size: 13px; margin: 20px 0 6px; }
.model { font-size: 12px; padding: 10px 12px; border-radius: 9px; background: var(--core-marine-soft); }
.model b { margin-left: auto; }
p { font-size: 14px; line-height: 1.55; color: #405f72; margin: 0; white-space: pre-wrap; }
.primary-button { margin-top: 20px; }
</style>
