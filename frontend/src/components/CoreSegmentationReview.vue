<script setup>
import { computed, ref, watch } from 'vue'
import ProjectBoreholeManager from './ProjectBoreholeManager.vue'
import PageNav from './PageNav.vue'
import DetectionEditor from './DetectionEditor.vue'
import { localizeMessage, tr } from '../i18n/index.js'
import { translateLithology } from '../i18n/ru.js'

const props = defineProps({
  job: { type: Object, required: true },
  apiUrl: { type: String, required: true },
  page: { type: Number, default: 1 },
  pageSize: { type: Number, default: 12 },
  selectedRun: Number,
  segmenting: Boolean,
  reviewBusy: Boolean,
  dirtyIntervals: Boolean,
  savingSegmentId: { type: [Number, String], default: null },
  savingMetadataSegmentId: { type: [Number, String], default: null },
  projects: { type: Array, default: () => [] },
  catalogSaving: Boolean,
  catalogError: { type: String, default: '' },
  error: { type: String, default: '' },
})
const emit = defineEmits([
  'page-change', 'retry-segmentation', 'navigate', 'save-measurements', 'save-core-metadata', 'detections-saved',
  'create-project', 'rename-project', 'delete-project',
  'create-borehole', 'rename-borehole', 'delete-borehole',
])
const showMasks = ref(true)
const editing = ref(false)
const showCatalog = ref(false)
const measurementDrafts = ref({})
const metadataDrafts = ref({})
const coreRuns = computed(() => props.job.core_segments || [])
const offset = computed(() => (props.page - 1) * props.pageSize)
const visibleRuns = computed(() => coreRuns.value.slice(offset.value, offset.value + props.pageSize))
const depthCount = computed(() => coreRuns.value.filter((run) => run.depth_from != null && run.depth_to != null).length)
const lengthsAvailable = computed(() => coreRuns.value.filter((run) => run.length_mm != null).length)
const statusText = computed(() => ({
  ready_for_detection: tr('Готово к распознаванию', 'Aniqlashga tayyor'),
  segment_queued: tr('В очереди на анализ', 'Tahlil navbatida'),
  processing_image: tr('Поиск ящика и керна', 'Quti va kern qidirilmoqda'),
  awaiting_segmentation_model: tr('Модель не установлена', 'Model o‘rnatilmagan'),
  segmentation_complete: tr('Распознавание завершено', 'Aniqlash tugallandi'),
  classification_queued: tr('Классификация в очереди', 'Tasniflash navbatda'),
  classifying_lithology: tr('Классификация литологии', 'Litologiya tasniflanmoqda'),
  awaiting_lithology_model: tr('Модель литологии не установлена', 'Litologiya modeli o‘rnatilmagan'),
  complete: tr('Проверьте прогнозы', 'Bashoratlarni tekshiring'),
  failed: tr('Требуется проверка', 'Tekshirish kerak'),
}[props.job.status] || tr('Обработка', 'Qayta ishlanmoqda')))
const isProcessing = computed(() => ['segment_queued', 'processing_image'].includes(props.job.status))
const hasRuns = computed(() => coreRuns.value.length > 0)
const canEdit = computed(() => !isProcessing.value && !['queued', 'classification_queued', 'classifying_lithology'].includes(props.job.status))
const pendingDrafts = computed(() => props.dirtyIntervals || coreRuns.value.some(run =>
  metadataChanged(run) || ['depth_from', 'depth_to', 'length_mm'].some(key => measurements(run)[key] !== (run[key] ?? ''))
))
function detectionsSaved(data) {
  editing.value = false
  emit('detections-saved', data)
}
const maskMethod = computed(() => ({
  tray_rows_colour: tr('Яркость и цвет · ряды керна', 'Yorqinlik va rang · kern qatorlari'),
  yolo11_tray_rows: tr('YOLO · ряды и текстура', 'YOLO · qatorlar va tekstura'),
  yolo11_merged_runs: tr('YOLO · проверка масок', 'YOLO · niqoblarni tekshirish'),
  yolo11_instance_segmentation: 'YOLO',
  manual_review: tr('Ручная разметка', 'Qo‘lda belgilash'),
}[props.job.core_detection_method]))

watch(coreRuns, (runs, previousRuns = []) => {
  // Saving one run refreshes the whole analysis. Keep edits on the other runs.
  const previous = new Map(previousRuns.map((run) => [run.id, run]))
  measurementDrafts.value = Object.fromEntries(runs.map((run) => {
    const saved = previous.get(run.id)
    if (saved && saved.depth_from === run.depth_from && saved.depth_to === run.depth_to && saved.length_mm === run.length_mm) {
      return [run.id, measurementDrafts.value[run.id]]
    }
    return [run.id, {
      depth_from: run.depth_from ?? '',
      depth_to: run.depth_to ?? '',
      length_mm: run.length_mm ?? '',
    }]
  }))
}, { immediate: true })

watch(() => JSON.stringify(coreRuns.value.map((run) => ({
  id: run.id,
  project_id: run.project_id,
  borehole_id: run.borehole_id,
}))), (serializedRuns) => {
  const runs = JSON.parse(serializedRuns)
  metadataDrafts.value = Object.fromEntries(runs.map((run) => [run.id, {
    project_id: run.project_id ?? '',
    borehole_id: run.borehole_id ?? '',
  }]))
}, { immediate: true })

function displayDepth(run) {
  if (run.depth_from == null) return tr('Глубина не указана', 'Chuqurlik ko‘rsatilmagan')
  if (run.depth_to == null) return `${tr('От', 'Dan')} ${Number(run.depth_from).toFixed(2)} ${tr('м', 'm')}`
  return `${Number(run.depth_from).toFixed(2)} — ${Number(run.depth_to).toFixed(2)} ${tr('м', 'm')}`
}

function displayLength(run) {
  if (run.length_mm != null) return `${Number(run.length_mm).toFixed(1)} ${tr('мм', 'mm')}`
  if (run.pixel_length != null) return `${Math.round(run.pixel_length)} ${tr('пикс.', 'piksel')}`
  return tr('Не измерена', 'O‘lchanmagan')
}

function lithologyPrediction(run) {
  const match = props.job.lithology_predictions?.find(item => item.core_segment_id != null
    ? item.core_segment_id === run.id : item.sort_order === run.sort_order)
  return match?.predictions || []
}

function measurements(run) {
  return measurementDrafts.value[run.id] || { depth_from: '', depth_to: '', length_mm: '' }
}

function metadata(run) {
  return metadataDrafts.value[run.id] || { project_id: run.project_id ?? '', borehole_id: run.borehole_id ?? '' }
}

function projectForRun(run) {
  const projectId = metadata(run).project_id
  return props.projects.find((project) => project.id === Number(projectId)) || null
}

function changeProject(run, event) {
  metadataDrafts.value[run.id] = {
    project_id: event.target.value === '' ? '' : Number(event.target.value),
    borehole_id: '',
  }
}

function changeBorehole(run, event) {
  metadataDrafts.value[run.id] = {
    ...metadata(run),
    borehole_id: event.target.value === '' ? '' : Number(event.target.value),
  }
}

function metadataChanged(run) {
  const draft = metadata(run)
  const projectId = draft.project_id === '' ? null : Number(draft.project_id)
  const boreholeId = draft.borehole_id === '' ? null : Number(draft.borehole_id)
  return projectId !== (run.project_id ?? null) || boreholeId !== (run.borehole_id ?? null)
}

function saveMetadata(run) {
  const draft = metadata(run)
  emit('save-core-metadata', {
    id: run.id,
    project_id: draft.project_id === '' ? null : Number(draft.project_id),
    borehole_id: draft.borehole_id === '' ? null : Number(draft.borehole_id),
  })
}

function saveMeasurements(run) {
  const draft = measurements(run)
  emit('save-measurements', {
    id: run.id,
    depth_from: draft.depth_from === '' ? null : Number(draft.depth_from),
    depth_to: draft.depth_to === '' ? null : Number(draft.depth_to),
    length_mm: draft.length_mm === '' ? null : Number(draft.length_mm),
  })
}
</script>

<template>
  <section class="detection-page" :aria-label="tr('Результаты распознавания керна', 'Kernni aniqlash natijalari')">
    <div class="review-toolbar">
      <button class="back-link" @click="emit('navigate', 'library')"><span>←</span> {{ tr('Все анализы', 'Barcha tahlillar') }}</button>
      <div class="review-file"><span class="file-glyph">▧</span><span>{{ job.filename }}</span></div>
      <span class="status-pill" :class="{ 'status-working': isProcessing || ['classification_queued', 'classifying_lithology'].includes(job.status), 'status-ready': ['segmentation_complete', 'complete'].includes(job.status) }"><i></i>{{ statusText }}</span>
    </div>

    <div class="detection-heading">
      <div>
        <div class="eyebrow"><span></span> {{ tr('СЕГМЕНТАЦИЯ ЯЩИКА', 'QUTI SEGMENTATSIYASI') }} <b> / </b> {{ tr('УЧАСТКИ КЕРНА', 'KERN BO‘LAKLARI') }}</div>
        <h1>{{ tr('Распознавание', 'Kernni') }} <em>{{ tr('керна', 'aniqlash') }}</em></h1>
        <p>{{ tr('Проверьте найденные участки, укажите измеренную длину и диапазон глубин с ящика, затем отредактируйте или добавьте интервалы литологии.', 'Topilgan bo‘laklarni tekshiring, qutidagi o‘lchangan uzunlik va chuqurlik oralig‘ini kiriting, so‘ng litologiya intervallarini tahrirlang yoki qo‘shing.') }}</p>
      </div>
      <button v-if="['ready_for_detection', 'awaiting_segmentation_model'].includes(job.status) || (job.status === 'failed' && !hasRuns)" class="secondary-action" :disabled="segmenting" @click="emit('retry-segmentation')">
        <span>{{ segmenting ? tr('Добавление в очередь…', 'Navbatga qo‘shilmoqda…') : tr('Запустить распознавание снова', 'Qayta aniqlash') }}</span><b>↻</b>
      </button>
    </div>

    <div v-if="isProcessing" class="processing-card" aria-live="polite">
      <div class="processing-orbit"><span></span><i></i><b></b></div>
      <div class="processing-copy">
        <span class="section-kicker">{{ tr('АНАЛИЗ ИЗОБРАЖЕНИЯ', 'RASM TAHLILI') }}</span>
        <h2>{{ job.status === 'processing_image' ? tr('Выделяем участки керна', 'Kern bo‘laklarini ajratmoqdamiz') : tr('Изображение в очереди', 'Rasm navbatda') }}</h2>
        <p>{{ tr('После обработки укажите начальную и конечную глубину каждого участка.', 'Rasmga ishlov berilgach, har bir bo‘lakning boshlang‘ich va yakuniy chuqurligini kiriting.') }}</p>
        <div class="progress-track"><span></span></div>
        <div class="processing-steps">
          <span class="step-done"><i>✓</i> {{ tr('Изображение получено', 'Rasm qabul qilindi') }}</span>
          <span class="step-current"><i></i> {{ tr('Поиск ящика и керна', 'Quti va kern qidirilmoqda') }}</span>
          <span><i></i> {{ tr('Оценка длины', 'Uzunlikni baholash') }}</span>
        </div>
      </div>
      <div class="processing-preview"><img :src="`${apiUrl}${job.image_url}`" :alt="`${tr('Загруженный ящик керна', 'Yuklangan kern qutisi')}: ${job.filename}`" /></div>
    </div>

    <div v-else-if="job.status === 'ready_for_detection'" class="notice-card">
      <div class="notice-icon">↻</div>
      <div>
        <h2>{{ tr('Результаты очищены', 'Natijalar tozalandi') }}</h2>
        <p>{{ tr('Исходный снимок сохранён. Запустите распознавание снова или нарисуйте рамки вручную.', 'Asl rasm saqlandi. Aniqlashni qayta boshlang yoki ramkalarni qo‘lda chizing.') }}</p>
      </div>
      <div class="notice-preview"><img :src="apiUrl + job.image_url" :alt="job.filename" /></div>
    </div>

    <div v-else-if="job.status === 'awaiting_segmentation_model'" class="notice-card model-notice">
      <div class="notice-icon">✳</div><div><span class="section-kicker">{{ tr('ИЗОБРАЖЕНИЕ СОХРАНЕНО', 'RASM SAQLANDI') }}</span><h2>{{ tr('Модель сегментации ещё не установлена', 'Segmentatsiya modeli hali o‘rnatilmagan') }}</h2><p>{{ tr('Снимок сохранён в архиве анализов. Когда обученная модель будет доступна, нажмите «Запустить распознавание снова», чтобы выделить ящик и керн.', 'Rasm tahlillar arxivida saqlandi. O‘rgatilgan model tayyor bo‘lgach, quti va kernni ajratish uchun «Qayta aniqlash» tugmasini bosing.') }}</p></div>
      <div class="notice-preview"><img :src="`${apiUrl}${job.image_url}`" :alt="`${tr('Загруженный ящик керна', 'Yuklangan kern qutisi')}: ${job.filename}`" /></div>
    </div>

    <div v-else-if="job.status === 'failed' && !hasRuns" class="notice-card failed-notice">
      <div class="notice-icon">!</div><div><span class="section-kicker">{{ tr('ТРЕБУЕТСЯ ПРОВЕРКА АНАЛИЗА', 'TAHLILNI TEKSHIRISH KERAK') }}</span><h2>{{ tr('Участки керна не найдены', 'Kern bo‘laklari topilmadi') }}</h2><p>{{ localizeMessage(job.error || tr('Модель не выделила участки керна на этом снимке.', 'Model bu rasmda kern bo‘laklarini ajratmadi.')) }} {{ tr('Убедитесь, что ящик целиком попал в кадр и изображение находится в фокусе, затем повторите попытку.', 'Quti to‘liq kadrga tushgani va rasm tiniq ekanini tekshirib, qayta urinib ko‘ring.') }}</p></div>
      <div class="notice-preview"><img :src="`${apiUrl}${job.image_url}`" :alt="`${tr('Загруженный ящик керна', 'Yuklangan kern qutisi')}: ${job.filename}`" /></div>
    </div>

    <div v-if="canEdit" class="edit-launch">
      <div>
        <strong>{{ tr('Границы ящика и керна', 'Quti va kern chegaralari') }}</strong>
        <p v-if="pendingDrafts">{{ tr('Сначала сохраните изменения измерений, метаданных и интервалов.', 'Avval o‘lchovlar, ma’lumotlar va intervallardagi o‘zgarishlarni saqlang.') }}</p>
        <p v-else>{{ tr('Измените размер рамки, удалите лишнюю или нарисуйте пропущенный участок.', 'Ramka o‘lchamini o‘zgartiring, ortiqchasini o‘chiring yoki topilmagan bo‘lakni chizing.') }}</p>
      </div>
      <button type="button" class="secondary-action" :disabled="pendingDrafts || reviewBusy || segmenting || savingSegmentId != null || savingMetadataSegmentId != null" @click="editing = true">
        ✎ {{ tr('Редактировать рамки', 'Ramkalarni tahrirlash') }}
      </button>
    </div>
    <DetectionEditor v-if="editing" :job="job" :api-url="apiUrl" @close="editing = false" @saved="detectionsSaved" />

    <template v-if="hasRuns">
      <div class="metric-grid">
        <article class="metric-card metric-primary"><span class="metric-icon">⌗</span><div><span class="metric-label">{{ tr('УЧАСТКИ КЕРНА', 'KERN BO‘LAKLARI') }}</span><strong>{{ coreRuns.length.toString().padStart(2, '0') }}</strong><small>{{ tr('Найденные сегменты', 'Aniqlangan segmentlar') }}</small></div></article>
        <article class="metric-card"><span class="metric-icon tray-icon">▤</span><div><span class="metric-label">{{ tr('ЯЩИК', 'QUTI') }}</span><strong>{{ job.tray_box ? tr('Найден', 'Topildi') : '—' }}</strong><small>{{ job.tray_box ? tr('Область ящика выделена', 'Quti sohasi ajratildi') : tr('Маска ящика недоступна', 'Quti maskasi mavjud emas') }}</small></div></article>
        <article class="metric-card">
          <span class="metric-icon depth-icon">↕</span>
          <div>
            <span class="metric-label">{{ tr('ГЛУБИНА', 'CHUQURLIK') }}</span>
            <strong>{{ depthCount }} / {{ coreRuns.length }}</strong>
            <small>{{ tr('Участки с диапазоном глубин', 'Chuqurlik oralig‘i kiritilgan bo‘laklar') }}</small>
          </div>
        </article>
        <article class="metric-card"><span class="metric-icon length-icon">↔</span><div><span class="metric-label">{{ tr('ШКАЛА ДЛИНЫ', 'UZUNLIK SHKALASI') }}</span><strong>{{ lengthsAvailable ? tr('Измерена', 'O‘lchandi') : tr('Пиксели', 'Piksellar') }}</strong><small>{{ lengthsAvailable ? tr(`Длина ${lengthsAvailable} участков в мм`, `${lengthsAvailable} ta bo‘lak uzunligi mm da`) : tr('Добавьте калибровку мм на пиксель', 'Piksel uchun mm kalibrovkasini kiriting') }}</small></div></article>
      </div>

      <section class="image-review-card">
        <div class="image-review-head"><div><span class="section-kicker">01 / {{ tr('ПРЕДПРОСМОТР МАСОК', 'MASKALARNI KO‘RISH') }}</span><h2>{{ tr('Распознанные области', 'Aniqlangan hududlar') }}</h2></div><div class="image-tools"><span class="legend-key"><i class="legend-tray"></i> {{ tr('Ящик', 'Quti') }}</span><span class="legend-key"><i class="legend-core"></i> {{ tr('Участок керна', 'Kern bo‘lagi') }}</span><button class="mask-toggle" :class="{ enabled: showMasks }" :aria-pressed="showMasks" @click="showMasks = !showMasks"><span class="toggle-dot"></span>{{ showMasks ? tr('Маски включены', 'Maskalar yoqilgan') : tr('Маски выключены', 'Maskalar o‘chirilgan') }}</button></div></div>
        <div class="analysis-canvas">
          <div class="analysis-frame">
            <img class="source-image" :src="`${apiUrl}${job.image_url}`" :alt="`${tr('Изображение ящика керна', 'Kern qutisi rasmi')} ${job.filename}`" />
            <img v-if="showMasks && maskMethod && job.segmentation_overlay_url" class="mask-image" :src="`${apiUrl}${job.segmentation_overlay_url}?run=${job.detection_revision || coreRuns[0].id}`" :alt="tr('Наложение масок сегментации', 'Segmentatsiya maskalari qoplamasi')" />
            <span v-if="job.tray_box" class="tray-boundary" :style="{ left: `${job.tray_box.x * 100}%`, top: `${job.tray_box.y * 100}%`, width: `${job.tray_box.width * 100}%`, height: `${job.tray_box.height * 100}%` }"><b>{{ tr('ЯЩИК', 'QUTI') }}</b></span>
            <span v-for="(run, index) in coreRuns" :key="run.id" class="run-boundary" :style="{ left: `${run.x * 100}%`, top: `${run.y * 100}%`, width: `${run.width * 100}%`, height: `${run.height * 100}%` }"><b>{{ String(index + 1).padStart(2, '0') }}</b></span>
          </div>
          <div class="canvas-label"><i></i> {{ maskMethod || tr('РЕЗУЛЬТАТ', 'NATIJA') }}</div>
        </div>
        <div class="image-review-caption"><span><b>{{ job.filename }}</b> <i>·</i> {{ tr(`${coreRuns.length} масок участков`, `${coreRuns.length} ta bo‘lak maskasi`) }}</span><span>{{ tr('Зелёным контуром отмечены найденные объекты', 'Aniqlangan obyektlar yashil kontur bilan belgilangan') }}</span></div>
      </section>

      <section class="runs-section">
        <div class="runs-heading"><div><span class="section-kicker">02 / {{ tr('ВЫДЕЛЕННЫЕ УЧАСТКИ', 'AJRATILGAN BO‘LAKLAR') }}</span><h2>{{ tr('Керн', 'Kern') }} <em>{{ tr('в этом ящике', 'ushbu qutida') }}</em></h2></div><div class="run-heading-actions"><span class="runs-count">{{ tr(`${coreRuns.length} РЕЗУЛЬТАТОВ`, `${coreRuns.length} ta natija`) }}</span><button class="catalog-launch-button" type="button" @click="showCatalog = true"><span>⌂</span>{{ tr('Проекты и скважины', 'Loyihalar va quduqlar') }}</button></div></div>
        <PageNav :page="page" :page-size="pageSize" :total="coreRuns.length" :label="tr('Участки керна', 'Kern bo‘laklari')" @change="emit('page-change', $event)" />
        <div class="run-grid">
          <article v-for="(run, index) in visibleRuns" :key="run.id" :id="'run-' + run.id" class="run-card" :class="{ 'picked-run': run.id === selectedRun }">
            <div class="run-card-image"><img loading="lazy" :src="`${apiUrl}${run.image_url}`" :alt="`${tr('Выделенный участок керна', 'Ajratilgan kern bo‘lagi')} ${offset + index + 1}`" /><span class="run-number">{{ tr('УЧАСТОК', 'BO‘LAK') }} {{ String(offset + index + 1).padStart(2, '0') }}</span></div>
            <div class="run-card-content"><div class="run-data"><span>{{ tr('ГЛУБИНА', 'CHUQURLIK') }}</span><strong>{{ displayDepth(run) }}</strong></div><div class="run-data"><span>{{ tr('ДЛИНА КЕРНА', 'KERN UZUNLIGI') }}</span><strong>{{ displayLength(run) }}</strong></div><div v-if="lithologyPrediction(run).length" class="run-data lithology-prediction"><span>{{ tr('ПРОГНОЗ DCID', 'DCID BASHORATI') }}</span><strong>{{ translateLithology(lithologyPrediction(run)[0].lithology) }} · {{ (lithologyPrediction(run)[0].confidence * 100).toFixed(1) }}%</strong><small v-if="lithologyPrediction(run).length > 1">{{ tr('Другие варианты:', 'Boshqa variantlar:') }} {{ lithologyPrediction(run).slice(1).map(item => translateLithology(item.lithology)).join(', ') }}</small></div>
              <div class="measurement-editor"><div class="measurement-editor-title"><b>{{ tr('Измерения участка', 'Bo‘lak o‘lchovlari') }}</b><span>{{ tr('Введите значения, указанные на ящике керна', 'Kern qutisida ko‘rsatilgan qiymatlarni kiriting') }}</span></div><div class="measurement-fields"><label>{{ tr('НАЧАЛО ГЛУБИНЫ', 'BOSHLANG‘ICH CHUQURLIK') }} <small>{{ tr('м', 'm') }}</small><input type="number" min="0" step="0.01" :placeholder="tr('например, 124,50', 'masalan, 124.50')" v-model="measurementDrafts[run.id].depth_from" /></label><label>{{ tr('КОНЕЦ ГЛУБИНЫ', 'YAKUNIY CHUQURLIK') }} <small>{{ tr('м', 'm') }}</small><input type="number" min="0" step="0.01" :placeholder="tr('например, 125,50', 'masalan, 125.50')" v-model="measurementDrafts[run.id].depth_to" /></label><label>{{ tr('ДЛИНА КЕРНА', 'KERN UZUNLIGI') }} <small>{{ tr('мм', 'mm') }}</small><input type="number" min="0.1" step="0.1" :placeholder="tr('например, 1000', 'masalan, 1000')" v-model="measurementDrafts[run.id].length_mm" /></label></div><button class="measurement-save" :disabled="savingSegmentId === run.id" @click="saveMeasurements(run)">{{ savingSegmentId === run.id ? tr('Сохранение…', 'Saqlanmoqda…') : tr('Сохранить измерения', 'O‘lchovlarni saqlash') }}<span>↗</span></button></div>
              <section class="run-metadata-editor">
                <div class="run-metadata-heading"><span class="run-metadata-icon">⌖</span><div><b>{{ tr('Местоположение керна', 'Kern joylashuvi') }}</b><small>{{ tr('Назначается этому изображению отдельно', 'Faqat shu rasmga biriktiriladi') }}</small></div></div>
                <div class="run-metadata-fields">
                  <label>{{ tr('ПРОЕКТ', 'LOYIHA') }}<select :value="metadata(run).project_id" @change="changeProject(run, $event)"><option value="">{{ tr('Выберите проект', 'Loyihani tanlang') }}</option><option v-for="project in projects" :key="project.id" :value="project.id">{{ project.name }}</option></select></label>
                  <label>{{ tr('СКВАЖИНА', 'QUDUQ') }}<select :value="metadata(run).borehole_id" :disabled="!projectForRun(run)" @change="changeBorehole(run, $event)"><option value="">{{ tr('Не указана', 'Ko‘rsatilmagan') }}</option><option v-for="borehole in projectForRun(run)?.boreholes || []" :key="borehole.id" :value="borehole.id">{{ borehole.identifier }}</option></select></label>
                </div>
                <div class="run-metadata-footer"><span v-if="!projects.length">{{ tr('Добавьте проект, чтобы присвоить метаданные.', 'Ma’lumot biriktirish uchun loyiha qo‘shing.') }}</span><span v-else>{{ tr('Метаданные можно изменить в любой момент.', 'Bu ma’lumotlarni istalgan vaqtda o‘zgartirish mumkin.') }}</span><button type="button" :disabled="!metadataChanged(run) || savingMetadataSegmentId === run.id" @click="saveMetadata(run)">{{ savingMetadataSegmentId === run.id ? tr('Сохранение…', 'Saqlanmoqda…') : metadataChanged(run) ? tr('Сохранить', 'Saqlash') : run.project_id ? tr('Сохранено', 'Saqlandi') : tr('Сохранить', 'Saqlash') }}</button></div>
              </section>
            </div>
          </article>
        </div>
        <PageNav :page="page" :page-size="pageSize" :total="coreRuns.length" :label="tr('Участки керна', 'Kern bo‘laklari')" @change="emit('page-change', $event)" />
      </section>
    </template>

    <p v-if="error" class="review-error" role="alert">{{ localizeMessage(error) }}</p>
    <ProjectBoreholeManager
      :open="showCatalog"
      :projects="projects"
      :saving="catalogSaving"
      :error="catalogError"
      @close="showCatalog = false"
      @create-project="emit('create-project', $event)"
      @rename-project="emit('rename-project', $event)"
      @delete-project="emit('delete-project', $event)"
      @create-borehole="emit('create-borehole', $event)"
      @rename-borehole="emit('rename-borehole', $event)"
      @delete-borehole="emit('delete-borehole', $event)"
    />
  </section>
</template>

<style scoped>
.edit-launch { display:flex; gap:12px; flex-wrap:wrap; align-items:center; justify-content:space-between; margin:12px 0 18px; padding:14px 18px; background:#fff; border:1px solid #d8e4ea; border-radius:16px; color:#123b55; font-size:14px }
.edit-launch p { margin:4px 0 0; color:#516d7f; font-size:12px }
.edit-launch button { font-size:12px; white-space:nowrap }
</style>
