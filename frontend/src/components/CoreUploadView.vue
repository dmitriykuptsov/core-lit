<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { localizeMessage, tr } from '../i18n/index.js'

const props = defineProps({ uploading: Boolean, error: { type: String, default: '' } })
const emit = defineEmits(['upload', 'upload-error'])
const file = ref(null)
const preview = ref('')
const dragOver = ref(false)
const fileSize = computed(() => file.value ? `${(file.value.size / 1024 / 1024).toFixed(1)} МБ` : '')
const canPreview = computed(() => preview.value && !/\.tiff?$/i.test(file.value?.name || ''))

function chooseFile(candidate) {
  if (!candidate) return
  const validImage = candidate.type.startsWith('image/') || /\.(jpe?g|png|tiff?)$/i.test(candidate.name)
  if (!validImage) {
    emit('upload-error', 'Выберите изображение в формате JPG, PNG или TIFF.')
    return
  }
  if (candidate.size > 25 * 1024 * 1024) {
    emit('upload-error', 'Размер изображения не должен превышать 25 МБ.')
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

function submit() {
  if (file.value && !props.uploading) emit('upload', file.value)
}

onBeforeUnmount(() => {
  if (preview.value) URL.revokeObjectURL(preview.value)
})
</script>

<template>
  <section class="upload-page">
    <div class="upload-intro">
      <div class="eyebrow"><span></span> {{ tr('АНАЛИЗ ИЗОБРАЖЕНИЯ КЕРНА', 'KERN TASVIRINI TAHLIL QILISH') }}</div>
      <h1>{{ tr('Что скрывает', 'Kern qutisining') }}<br /><em>{{ tr('ящик керна.', 'ichida nima bor?') }}</em></h1>
      <p>{{ tr('Загрузите снимок ящика. CoreLit выделит ящик и участки керна. Для каждого участка укажите начальную и конечную глубину вручную.', 'Kern qutisining rasmini yuklang. CoreLit quti va kern bo‘laklarini ajratadi. Har bir bo‘lak uchun boshlang‘ich va yakuniy chuqurlikni qo‘lda kiriting.') }}</p>
      <div class="capability-list" :aria-label="tr('Возможности распознавания', 'Aniqlash imkoniyatlari')">
        <span><b>01</b> {{ tr('Маски ящика и керна', 'Quti va kern maskalari') }}</span>
        <span><b>02</b> {{ tr('Оценка длины', 'Uzunlikni baholash') }}</span>
        <span><b>03</b> {{ tr('Ввод глубины', 'Chuqurlikni kiritish') }}</span>
      </div>
    </div>

    <section class="upload-panel" :aria-label="tr('Загрузка снимка ящика керна', 'Kern qutisi rasmini yuklash')">
      <div class="upload-panel-head">
        <div><span class="section-kicker">{{ tr('НОВЫЙ АНАЛИЗ', 'YANGI TAHLIL') }}</span><h2>{{ tr('Загрузите снимок ящика', 'Quti rasmini yuklang') }}</h2></div>
        <span class="format-pill">JPG · PNG · TIFF <i>{{ tr('до 25 МБ', '25 MB gacha') }}</i></span>
      </div>

      <label v-if="!file" class="upload-drop" :class="{ 'is-dragging': dragOver }"
        @dragenter.prevent="dragOver = true" @dragover.prevent="dragOver = true"
        @dragleave.prevent="dragOver = false"
        @drop.prevent="dragOver = false; chooseFile($event.dataTransfer.files?.[0])">
        <input type="file" accept="image/jpeg,image/png,image/tiff,.tif,.tiff" @change="onInput" />
        <div class="drop-art" aria-hidden="true">
          <div class="tray-art">
            <span class="tray-rail"></span>
            <span class="core-stick stick-one"></span><span class="core-stick stick-two"></span>
            <span class="core-stick stick-three"></span><span class="core-stick stick-four"></span>
            <span class="tray-rail rail-bottom"></span>
          </div>
          <span class="drop-plus">＋</span>
        </div>
        <strong>{{ tr('Перетащите сюда снимок ящика керна', 'Kern qutisi rasmini shu yerga tashlang') }}</strong>
        <span class="drop-secondary">{{ tr('или', 'yoki') }} <u>{{ tr('выберите файл', 'faylni tanlang') }}</u></span>
        <span class="drop-tip"><span class="tip-icon">↗</span> {{ tr('Для точного выделения снимите ящик целиком и прямо спереди.', 'Aniq ajratish uchun qutini to‘liq va ro‘parasidan suratga oling.') }}</span>
      </label>

      <div v-else class="selected-image">
        <div class="selected-image-stage">
          <img v-if="canPreview" :src="preview" :alt="tr('Предпросмотр выбранного ящика керна', 'Tanlangan kern qutisi rasmini ko‘rish')" />
          <div v-else class="file-preview-placeholder"><span>TIFF</span><strong>{{ tr('Изображение готово к загрузке', 'Rasm yuklashga tayyor') }}</strong></div>
          <span class="image-ready"><i></i> {{ tr('ГОТОВО', 'TAYYOR') }}</span>
        </div>
        <div class="selected-image-meta">
          <div class="selected-file-icon">▧</div>
          <div class="selected-file-copy"><strong>{{ file.name }}</strong><span>{{ fileSize }} <b>·</b> {{ tr('Готово к распознаванию', 'Aniqlashga tayyor') }}</span></div>
          <button class="remove-image" type="button" :disabled="uploading" @click="removeFile">{{ tr('Удалить', 'O‘chirish') }}</button>
        </div>
      </div>

      <p v-if="error" class="upload-error" role="alert"><span>!</span>{{ localizeMessage(error) }}</p>

      <div class="upload-actions">
        <button class="run-button" :disabled="!file || uploading" @click="submit">
          <span v-if="uploading" class="spinner"></span>
          <span>{{ uploading ? tr('Загрузка изображения…', 'Rasm yuklanmoqda…') : tr('Распознать керн', 'Kernni aniqlash') }}</span>
          <span v-if="!uploading" class="button-arrow">↗</span>
        </button>
        <div class="privacy-note"><span>◈</span><span><b>{{ tr('Личное рабочее пространство', 'Shaxsiy ish maydoni') }}</b><small>{{ tr('Изображения сохраняются вместе с анализом.', 'Rasmlar tahlil bilan birga saqlanadi.') }}</small></span></div>
      </div>
      <div class="upload-footnote"><span>◎</span> {{ tr('Поддерживаются файлы JPEG, PNG и TIFF', 'JPEG, PNG va TIFF fayllari qo‘llab-quvvatlanadi') }}</div>
    </section>

    <div class="upload-workflow">
      <div class="workflow-title"><span class="live-indicator"></span> {{ tr('ЭТАПЫ АНАЛИЗА', 'TAHLIL BOSQICHLARI') }}</div>
      <div class="workflow-items">
        <div class="workflow-item"><span class="workflow-number">01</span><span><b>{{ tr('Загрузка', 'Yuklash') }}</b><small>{{ tr('Снимок ящика целиком', 'Qutining to‘liq surati') }}</small></span></div>
        <span class="workflow-arrow">→</span>
        <div class="workflow-item"><span class="workflow-number">02</span><span><b>{{ tr('Распознавание', 'Aniqlash') }}</b><small>{{ tr('Маски ящика и участков керна', 'Quti va kern bo‘laklari maskalari') }}</small></span></div>
        <span class="workflow-arrow">→</span>
        <div class="workflow-item"><span class="workflow-number">03</span><span><b>{{ tr('Измерения', 'O‘lchovlar') }}</b><small>{{ tr('Укажите глубину и длину', 'Chuqurlik va uzunlikni kiriting') }}</small></span></div>
      </div>
    </div>
  </section>
</template>
