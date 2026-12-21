<script setup>
import { onMounted, ref } from 'vue'
import { localizeMessage, tr } from '../i18n/index.js'

const props = defineProps({
  analysis: { type: Object, required: true },
  apiUrl: { type: String, required: true },
})
const emit = defineEmits(['close', 'removed'])
const dialog = ref(null)
const deleting = ref(false)
const removePhoto = ref(true)
const error = ref('')
onMounted(() => dialog.value.showModal())

async function remove() {
  if (deleting.value) return
  deleting.value = true
  error.value = ''
  const id = props.analysis.id
  try {
    const path = props.apiUrl + '/api/analyses/' + encodeURIComponent(id)
    const response = await fetch(removePhoto.value ? path : path + '/results', { method: 'DELETE' })
    if (!response.ok) {
      const data = await response.json()
      error.value = localizeMessage(data.error)
      return
    }
    emit('removed', id)
  } catch {
    error.value = tr('Не удалось удалить результаты.', 'Natijalarni o‘chirib bo‘lmadi.')
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <dialog ref="dialog" class="remove-analysis" aria-labelledby="removal-heading" @cancel.prevent="!deleting && emit('close')">
    <h2 id="removal-heading">{{ tr('Удаление данных ящика', 'Quti ma’lumotlarini o‘chirish') }}</h2>
    <div class="source"><img :src="apiUrl + analysis.image_url" alt="" /><strong>{{ analysis.filename }}</strong></div>
    <p>{{ tr('Будут удалены все участки этого ящика, их измерения, привязки к проектам и скважинам, классификации и исправленные интервалы. Отменить это действие нельзя.', 'Bu qutidagi barcha kern bo‘laklari, o‘lchovlar, loyiha va quduq bog‘lanishlari, tasniflar va tuzatilgan intervallar o‘chiriladi. Buni bekor qilib bo‘lmaydi.') }}</p>
    <label><input v-model="removePhoto" type="radio" name="removal" :value="false" :disabled="deleting" />{{ tr('Очистить результаты и оставить снимок', 'Natijalarni tozalash va rasmni saqlash') }}</label>
    <label><input v-model="removePhoto" type="radio" name="removal" :value="true" :disabled="deleting" />{{ tr('Удалить исходный снимок и результаты', 'Asl rasm va natijalarni o‘chirish') }}</label>
    <p v-if="error" role="alert">{{ error }}</p>
    <div class="actions">
      <button type="button" autofocus :disabled="deleting" @click="emit('close')">{{ tr('Отмена', 'Bekor qilish') }}</button>
      <button type="button" class="confirm" :disabled="deleting" @click="remove">
        {{ deleting ? tr('Удаление…', 'O‘chirilmoqda…') : removePhoto ? tr('Удалить снимок', 'Rasmni o‘chirish') : tr('Очистить результаты', 'Natijalarni tozalash') }}
      </button>
    </div>
  </dialog>
</template>

<style scoped>
.remove-analysis { margin: auto; padding: 24px; width: min(450px, 94vw); border: 1px solid var(--core-line); border-radius: 22px; color: var(--core-marine); box-shadow: 0 25px 86px #001e3350 }
.remove-analysis::backdrop { background: #0b263d99; backdrop-filter: blur(4px) }
h2 { margin: 0; font-size: 21px }
.source, label, .actions { display: flex; align-items: center; gap: 10px }
.source { margin: 16px 0; overflow-wrap: anywhere; font-size: 13px }
img { width: 94px; height: 62px; border-radius: 8px; object-fit: contain; background: #eaf1f3 }
p { margin: 14px 0; color: #546b7d; font-size: 14px; line-height: 1.55 }
label { padding: 11px; margin-bottom: 8px; border: 1px solid var(--core-line); border-radius: 12px; font-size: 13px; cursor: pointer }
label:has(:checked) { border-color: var(--core-wine); background: #fcf5f7 }
input { accent-color: var(--core-wine); margin: 0; flex: none }
.actions { margin-top: 20px; justify-content: flex-end; flex-wrap: wrap }
button { padding: 11px 15px; background: white; border: 1px solid var(--core-line); border-radius: 11px; color: inherit; cursor: pointer; font-size: 13px; font-weight: 600 }
.confirm { color: white; background: var(--core-wine) }
button:disabled { opacity: .55 }
[role=alert] { color: var(--core-wine) }
</style>
