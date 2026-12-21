<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { localizeMessage, tr } from '../i18n/index.js'

const apiUrl = import.meta.env.VITE_API_URL ?? 'http://localhost:5000'
const datasets = ref([])
const jobs = ref([])
const models = ref([])
const modelType = ref('core_segmentation')
const modelNameInput = ref(tr('Модель сегментации керна', 'Kern segmentatsiyasi modeli'))
const epochs = ref(25)
const batchSize = ref(1)
const loading = ref(false)
const refreshing = ref(false)
const scheduling = ref(false)
const uploading = ref(false)
const archiveName = ref('')
const uploadProgress = ref(0)
const uploadStage = ref('')
const error = ref('')
const notice = ref('')
const loadErrors = reactive({ jobs: '', models: '', datasets: '' })
const refreshWarning = computed(() => loadErrors.jobs || loadErrors.datasets || loadErrors.models)
const submittedJobId = ref(null)
const archiveInput = ref(null)
const modelActionId = ref(null)
const deleteTarget = ref(null)
let pollTimer
let polling = false
let revision = 0

const supportedDatasets = computed(() => datasets.value.filter((item) => item.model_type === modelType.value))
const selectedDataset = computed(() => supportedDatasets.value[0] || null)
const activeJob = computed(() => jobs.value.find((item) => ['queued', 'running'].includes(item.status)) || null)
const latestJob = computed(() => jobs.value.find(job => job.model_type === modelType.value) || null)
const progressPercent = computed(() => Math.max(0, Math.min(100, Number(activeJob.value?.progress?.percent || 0))))
const epochText = computed(() => {
  const progress = activeJob.value?.progress || {}
  return progress.epochs
    ? `${progress.epoch || 0} / ${progress.epochs}`
    : '—'
})
const maxEpochs = computed(() => modelType.value === 'core_segmentation' ? 200 : 100)
const maxBatchSize = computed(() => modelType.value === 'core_segmentation' ? 2 : 16)

function datasetReason(item) {
  const reason = item?.reason || ''
  const messages = {
    'Dataset YAML not found.': tr('Не найден core_data.yaml в training_data/core_data/.', 'training_data/core_data/ ichida core_data.yaml topilmadi.'),
    'DCID-512-35 folder not found.': tr('Не найдена папка training_data/DCID-512-35/.', 'training_data/DCID-512-35/ papkasi topilmadi.'),
    'Classes must be ordered exactly as tray, core_run.': tr('В core_data.yaml должны быть классы tray, core_run именно в таком порядке.', 'core_data.yaml ichida tray, core_run sinflari shu tartibda bo‘lishi kerak.'),
    'core_data.yaml must contain a mapping of dataset settings.': tr('Проверьте формат параметров в core_data.yaml.', 'core_data.yaml ichidagi sozlamalar formatini tekshiring.'),
    'Add at least two class folders with labeled images.': tr('Добавьте папки классов с размеченными изображениями.', 'Belgili rasmlar bilan sinf papkalarini qo‘shing.'),
    'Each class needs at least two training images for a validation split.': tr('Для каждого класса нужно минимум два обучающих изображения.', 'Har bir sinf uchun kamida ikkita o‘quv rasmi kerak.'),
    'Train and test folders must contain the same class folders.': tr('Папки train и test должны содержать одинаковые классы.', 'train va test papkalarida bir xil sinflar bo‘lishi kerak.'),
    'Ready to train.': tr('Данные готовы к обучению.', 'Ma’lumotlar o‘qitishga tayyor.'),
  }
  if (messages[reason]) return messages[reason]
  if (reason.includes('images/train') || reason.includes('train image folder')) return tr('Проверьте пути к изображениям train и val в core_data.yaml.', 'core_data.yaml ichidagi train va val rasm yo‘llarini tekshiring.')
  if (reason.includes('labels')) return tr('Добавьте соответствующие YOLO polygon-разметки в labels/train и labels/val.', 'labels/train va labels/val papkalariga mos YOLO polygon belgilarini qo‘shing.')
  if (reason.includes('path')) return tr('Путь набора данных должен находиться внутри training_data/.', 'Ma’lumotlar to‘plami yo‘li training_data/ ichida bo‘lishi kerak.')
  if (reason.includes('image')) return tr('Добавьте размеченные изображения в набор данных.', 'Ma’lumotlar to‘plamiga belgilangan rasmlarni qo‘shing.')
  if (reason.includes('core_data.yaml')) return tr('Проверьте корректность core_data.yaml.', 'core_data.yaml faylining to‘g‘riligini tekshiring.')
  if (reason.includes('class folders')) return tr('Проверьте структуру папок классов DCID.', 'DCID sinf papkalari tuzilishini tekshiring.')
  return tr('Набор данных ещё не готов.', 'Ma’lumotlar to‘plami hali tayyor emas.')
}

function messageForStatus(status) {
  const labels = {
    queued: tr('В очереди', 'Navbatda'),
    running: tr('Обучение', 'O‘qitilmoqda'),
    succeeded: tr('Завершено', 'Tugallandi'),
    failed: tr('Ошибка', 'Xatolik'),
  }
  return labels[status] || status
}

function modelName(type) {
  return type === 'lithology'
    ? tr('Литология · DCID', 'Litologiya · DCID')
    : tr('Сегментация керна · YOLO', 'Kern segmentatsiyasi · YOLO')
}

function stageName(stage) {
  const labels = {
    starting: tr('Подготовка', 'Tayyorlanmoqda'),
    training: tr('Обучение', 'O‘qitilmoqda'),
    validating: tr('Проверка эпохи', 'Epoch tekshirilmoqda'),
    complete: tr('Публикация модели', 'Model joylandi'),
  }
  return labels[stage] || tr('Ожидание воркера', 'Worker kutilmoqda')
}

async function requestJson(path, fallback, options) {
  let response
  try {
    response = await fetch(`${apiUrl}${path}`, options)
  } catch {
    throw new Error(fallback)
  }
  // The proxy can return an empty body or HTML during an API restart.
  const data = await response.json().catch(() => null)
  if (!response.ok || !data || typeof data !== 'object' || Array.isArray(data)) {
    if (typeof data?.error === 'string' && data.error) throw new Error(localizeMessage(data.error))
    throw new Error(response.ok ? fallback : `${fallback} (HTTP ${response.status})`)
  }
  return data
}

async function refresh({ quiet = false, statusOnly = false } = {}) {
  if (uploading.value) return
  if (statusOnly && (polling || refreshing.value || scheduling.value || modelActionId.value)) return
  if (statusOnly) polling = true
  else refreshing.value = true
  if (!quiet) error.value = ''
  const current = ++revision
  // Keep the last valid data for each list if another endpoint is unavailable.
  async function update(key, target, path, fallback) {
    try {
      const data = await requestJson(path, fallback)
      if (!Array.isArray(data.items)) throw new Error(fallback)
      if (current !== revision) return
      target.value = data.items
      loadErrors[key] = ''
    } catch (err) {
      if (current === revision) loadErrors[key] = err.message
    }
  }
  try {
    await Promise.all([
      update('jobs', jobs, '/api/training/jobs?limit=20', tr('Статус обучения недоступен. Повторим проверку автоматически.', 'O‘qitish holatini olib bo‘lmadi. Avtomatik qayta tekshiramiz.')),
      update('models', models, '/api/models', tr('Не удалось загрузить библиотеку моделей.', 'Modellar kutubxonasini yuklab bo‘lmadi.')),
      !statusOnly && update('datasets', datasets, '/api/training/datasets', tr('Не удалось проверить обучающие данные.', 'O‘quv ma’lumotlarini tekshirib bo‘lmadi.')),
    ])
  } finally {
    if (statusOnly) polling = false
    else refreshing.value = false
  }
}

async function scheduleTraining() {
  if (!selectedDataset.value?.ready || activeJob.value || scheduling.value) return
  scheduling.value = true
  error.value = ''
  notice.value = ''
  try {
    const fallback = tr('Не удалось подтвердить запуск. Проверьте историю обучения.', 'Ishga tushirishni tasdiqlab bo‘lmadi. O‘qitish tarixini tekshiring.')
    const data = await requestJson('/api/training/jobs', fallback, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        model_type: modelType.value,
        dataset_id: selectedDataset.value.id,
        model_name: modelNameInput.value,
        epochs: Number(epochs.value),
        batch_size: Number(batchSize.value),
      }),
    })
    if (!data.id || !data.status) throw new Error(fallback)
    // A poll started before this POST could otherwise erase the new job.
    revision++
    jobs.value = [data, ...jobs.value.filter(job => job.id !== data.id)]
    submittedJobId.value = data.id
    loadErrors.jobs = ''
  } catch (err) {
    error.value = err.message
  } finally {
    scheduling.value = false
  }
}

async function activateModel(model) {
  if (modelActionId.value) return
  modelActionId.value = model.id
  error.value = ''
  try {
    await requestJson(`/api/models/${model.id}/activate`, tr('Не удалось активировать модель.', 'Modelni faollashtirib bo‘lmadi.'), { method: 'POST' })
    notice.value = tr(`Активна модель «${model.name}».`, `«${model.name}» modeli faollashtirildi.`)
    await refresh({ quiet: true })
  } catch (err) {
    error.value = err.message
  } finally {
    modelActionId.value = null
  }
}

async function deleteModel() {
  const model = deleteTarget.value
  if (!model || modelActionId.value) return
  modelActionId.value = model.id
  error.value = ''
  try {
    const data = await requestJson(`/api/models/${model.id}`, tr('Не удалось удалить модель.', 'Modelni o‘chirib bo‘lmadi.'), { method: 'DELETE' })
    notice.value = data.active_model
      ? tr(`Модель удалена. Активирована «${data.active_model}».`, `Model o‘chirildi. «${data.active_model}» faollashtirildi.`)
      : tr('Модель удалена из библиотеки.', 'Model kutubxonadan o‘chirildi.')
    deleteTarget.value = null
    await refresh({ quiet: true })
  } catch (err) {
    error.value = err.message
  } finally {
    modelActionId.value = null
  }
}

function selectModelType(type) {
  if (uploading.value || activeJob.value) return
  modelType.value = type
  if (type === 'core_segmentation') {
    modelNameInput.value = tr('Модель сегментации керна', 'Kern segmentatsiyasi modeli')
    epochs.value = 25
    batchSize.value = 1
  } else {
    modelNameInput.value = tr('Модель литологии DCID', 'DCID litologiya modeli')
    epochs.value = 10
    batchSize.value = 8
  }
}

function formatModelData(model) {
  const info = model.dataset_info || {}
  const details = []
  if (model.dataset_id === 'core_runs') details.push(tr('Сегментация керна', 'Kern segmentatsiyasi'))
  else if (model.dataset_id === 'dcid_lithology') details.push('DCID-512-35')
  else details.push(tr('Импортированный checkpoint', 'Import qilingan checkpoint'))
  if (info.image_count != null) details.push(`${Number(info.image_count).toLocaleString()} ${tr('изображений', 'rasm')}`)
  if (info.class_count != null) details.push(`${info.class_count} ${tr('классов', 'sinf')}`)
  return details.join(' · ') || tr('Данные не указаны', 'Ma’lumot ko‘rsatilmagan')
}

function modelMetrics(model) {
  const accuracy = model.metrics?.validation_accuracy
  if (accuracy == null) return ''
  return `${tr('Проверка', 'Tekshiruv')} ${(Number(accuracy) * 100).toFixed(1)}%`
}

function chooseArchive() {
  if (uploading.value || activeJob.value) return
  archiveInput.value?.click()
}

function uploadErrorMessage(message, archiveName) {
  const value = String(message || '')
  const unsupported = 'Unsupported file type in dataset ZIP: '
  if (value.startsWith(unsupported)) {
    const member = value.slice(unsupported.length)
    const hint = modelType.value === 'core_segmentation'
      ? tr('Выберите обучающий ZIP с core_data.yaml и папками images и labels.', 'core_data.yaml fayli hamda images va labels papkalari bor o‘quv ZIP arxivini tanlang.')
      : tr('Выберите ZIP с изображениями в папках классов.', 'Rasmlari sinf papkalariga ajratilgan ZIP arxivini tanlang.')
    return tr(
      `Архив «${archiveName}» содержит неподдерживаемый файл «${member}». ${hint}`,
      `«${archiveName}» arxividagi «${member}» fayli qo‘llab-quvvatlanmaydi. ${hint}`,
    )
  }
  if (value.includes('Дождитесь завершения обучения перед загрузкой')) return tr('Дождитесь завершения текущего обучения перед загрузкой ZIP.', 'ZIP yuklashdan oldin joriy o‘qitish tugashini kuting.')
  if (value.includes('ZIP превышает допустимый размер загрузки')) return tr('ZIP превышает допустимый размер загрузки.', 'ZIP ruxsat etilgan yuklash hajmidan katta.')
  if (value.includes('not a valid ZIP')) return tr('Файл не является корректным ZIP-архивом.', 'Fayl to‘g‘ri ZIP arxivi emas.')
  if (value.includes('Choose a .zip')) return tr('Выберите ZIP-архив.', 'ZIP arxivini tanlang.')
  if (value.includes('not enough free disk')) return tr('На сервере недостаточно свободного места для распаковки этого набора.', 'Serverda bu to‘plamni ochish uchun bo‘sh joy yetarli emas.')
  if (value.includes('matching YOLO label')) return tr('Для каждого изображения керна нужен одноимённый .txt-файл разметки в labels/train или labels/val.', 'Har bir kern rasmi uchun labels/train yoki labels/val ichida bir xil nomli .txt belgi fayli kerak.')
  if (value.includes('not ready:')) return tr('Архив распакован, но структура или разметка набора не прошла проверку. Проверьте подсказку у набора данных.', 'Arxiv ochildi, ammo to‘plam tuzilishi yoki belgilari tekshiruvdan o‘tmadi. Ma’lumotlar to‘plami ko‘rsatmasini tekshiring.')
  if (value.includes('Another dataset import')) return tr('Другой архив уже устанавливается. Дождитесь его завершения.', 'Boshqa arxiv o‘rnatilmoqda. Tugashini kuting.')
  if (value.includes('damaged or uses an unsupported')) return tr('ZIP-архив повреждён или использует неподдерживаемое сжатие.', 'ZIP arxivi buzilgan yoki qo‘llab-quvvatlanmaydigan siqish turidan foydalanadi.')
  if (value.includes('larger than the') || value.includes('exceeds the') || value.includes('expands beyond')) return tr('Архив превышает установленный лимит размера.', 'Arxiv belgilangan hajm chegarasidan katta.')
  if (value.includes('Training started during') || value.includes('Wait for training to finish')) return tr('Во время загрузки запустилось обучение. Дождитесь его завершения и повторите загрузку.', 'Yuklash vaqtida o‘qitish boshlandi. Tugashini kutib, yuklashni qayta bajaring.')
  if (value.includes('path that escapes') || value.includes('invalid file path')) return tr('В архиве есть небезопасный путь к файлу.', 'Arxivda xavfsiz bo‘lmagan fayl yo‘li bor.')
  if (value.includes('Encrypted ZIP') || value.includes('symbolic link') || value.includes('non-regular file')) return tr('Зашифрованные архивы и ссылки не поддерживаются.', 'Shifrlangan arxivlar va havolalar qo‘llab-quvvatlanmaydi.')
  if (value.includes('Unsupported file type')) return tr('В архиве есть неподдерживаемый тип файла. Оставьте только изображения, разметку и конфигурацию.', 'Arxivda qo‘llab-quvvatlanmaydigan fayl turi bor. Faqat rasm, belgi va sozlama fayllarini qoldiring.')
  if (value.includes('duplicate paths') || value.includes('duplicate')) return tr('В ZIP есть повторяющиеся пути файлов.', 'ZIP ichida takrorlangan fayl yo‘llari bor.')
  if (value.includes('entry') || value.includes('per-file limit')) return tr('В архиве слишком много файлов или один из них превышает допустимый размер.', 'Arxivda fayllar juda ko‘p yoki ulardan biri ruxsat etilgan hajmdan katta.')
  if (value.includes('empty') || value.includes('needs core_data.yaml')) return tr('Архив пустой или в нём нет нужной структуры набора.', 'Arxiv bo‘sh yoki kerakli ma’lumotlar tuzilishi yo‘q.')
  return tr('Не удалось установить ZIP. Проверьте структуру набора и свободное место на сервере.', 'ZIP o‘rnatilmadi. To‘plam tuzilishi va serverdagi bo‘sh joyni tekshiring.')
}

function uploadArchive(file) {
  if (!file || uploading.value || activeJob.value) return
  // Ignore any status requests that started before this transfer.
  revision++
  error.value = ''
  notice.value = ''
  archiveName.value = file.name
  uploading.value = true
  uploadProgress.value = 0
  uploadStage.value = 'uploading'
  const form = new FormData()
  form.append('archive', file)
  const xhr = new XMLHttpRequest()
  xhr.open('POST', `${apiUrl}/api/training/datasets/${modelType.value}/upload`)
  xhr.upload.addEventListener('progress', (event) => {
    if (!event.lengthComputable) return
    uploadProgress.value = Math.round((event.loaded / event.total) * 100)
    if (event.loaded >= event.total) uploadStage.value = 'processing'
  })
  xhr.upload.addEventListener('load', () => {
    uploadProgress.value = 100
    uploadStage.value = 'processing'
  })
  let receivedDatasets = false
  xhr.addEventListener('load', () => {
    let data
    try { data = JSON.parse(xhr.responseText) } catch { data = null }
    if ([502, 503, 504].includes(xhr.status)) {
      error.value = tr(
        `Сервер не подтвердил загрузку ZIP (HTTP ${xhr.status}). Проверьте количество изображений перед повторной загрузкой.`,
        `Server ZIP yuklanganini tasdiqlamadi (HTTP ${xhr.status}). Qayta yuklashdan oldin rasmlar sonini tekshiring.`,
      )
      return
    }
    if (xhr.status < 200 || xhr.status >= 300) {
      error.value = uploadErrorMessage(data?.error || '', file.name)
      return
    }
    if (data?.image_count == null || data.class_count == null) {
      error.value = tr('Не удалось подтвердить загрузку. Обновите данные.', 'Yuklashni tasdiqlab bo‘lmadi. Ma’lumotlarni yangilang.')
      return
    }
    const count = Number(data.image_count || 0).toLocaleString()
    notice.value = tr(
      `Набор установлен и проверен: ${count} изображений, ${data.class_count} классов.`,
      `To‘plam o‘rnatildi va tekshirildi: ${count} ta rasm, ${data.class_count} ta sinf.`,
    )
    // The upload response already includes the installed dataset. A later
    // failed status check must not leave the old image count on screen.
    if (Array.isArray(data.items)) {
      datasets.value = data.items
      loadErrors.datasets = ''
      receivedDatasets = true
    }
  })
  xhr.addEventListener('error', () => {
    error.value = tr('Загрузка прервалась. Проверьте подключение и попробуйте ещё раз.', 'Yuklash uzildi. Ulanishni tekshirib, qayta urinib ko‘ring.')
  })
  xhr.addEventListener('loadend', () => {
    uploading.value = false
    uploadStage.value = ''
    if (archiveInput.value) archiveInput.value.value = ''
    refresh({ quiet: true, statusOnly: receivedDatasets })
  })
  xhr.send(form)
}

function onArchiveSelected(event) {
  uploadArchive(event.target.files?.[0])
}

onMounted(() => {
  loading.value = true
  refresh().finally(() => { loading.value = false })
  pollTimer = window.setInterval(() => refresh({ quiet: true, statusOnly: true }), 3000)
})
onBeforeUnmount(() => window.clearInterval(pollTimer))
</script>

<template>
  <section class="training-page">
    <div class="training-hero">
      <div>
        <span class="section-kicker">{{ tr('ЦЕНТР ОБУЧЕНИЯ МОДЕЛЕЙ', 'MODELLARNI O‘QITISH MARKAZI') }}</span>
        <h1>{{ tr('Новые данные.', 'Yangi ma’lumotlar.') }}<br><em>{{ tr('Более точный керн.', 'Aniqroq kern.') }}</em></h1>
        <p>{{ tr('Проверяйте наборы данных, запускайте повторное обучение и следите за результатом прямо в CoreLit.', 'Ma’lumotlarni tekshiring, qayta o‘qitishni boshlang va natijani CoreLit ichida kuzating.') }}</p>
      </div>
      <button class="training-refresh" :disabled="refreshing || uploading" @click="refresh()"><span>↻</span>{{ refreshing ? tr('Проверка…', 'Tekshirilmoqda…') : tr('Обновить данные', 'Ma’lumotlarni yangilash') }}</button>
    </div>

    <div v-if="error" class="training-alert error" role="alert">{{ error }}</div>
    <div v-else-if="activeJob?.status === 'queued' && activeJob.id === submittedJobId" class="training-alert success" role="status">
      {{ tr('Обучение добавлено в очередь. Статус будет обновляться автоматически.', 'O‘qitish navbatga qo‘shildi. Holat avtomatik yangilanadi.') }}
    </div>
    <div v-else-if="notice" class="training-alert success" role="status">{{ notice }}</div>
    <div v-if="!error && !uploading && refreshWarning" class="training-alert warning" role="status">{{ refreshWarning }}</div>

    <div class="training-layout">
      <section class="training-panel training-setup">
        <div class="training-panel-heading">
          <div><span class="training-step">01</span><div><span class="section-kicker">{{ tr('НОВЫЙ ЗАПУСК', 'YANGI ISHGA TUSHIRISH') }}</span><h2>{{ tr('Выберите модель', 'Modelni tanlang') }}</h2></div></div>
          <span class="training-queue-badge" :class="{ busy: activeJob }"><i></i>{{ activeJob ? tr('ОБУЧЕНИЕ ЗАНЯТО', 'O‘QITISH BAND') : tr('ОЧЕРЕДЬ СВОБОДНА', 'NAVBAT BO‘SH') }}</span>
        </div>

        <div class="training-model-options">
          <button :disabled="uploading || !!activeJob" :class="{ selected: modelType === 'core_segmentation' }" @click="selectModelType('core_segmentation')">
            <span class="training-option-icon">◫</span><span><b>{{ tr('Ящик и участки керна', 'Quti va kern bo‘laklari') }}</b><small>YOLO · Instance segmentation</small></span><i>{{ modelType === 'core_segmentation' ? '✓' : '' }}</i>
          </button>
          <button :disabled="uploading || !!activeJob" :class="{ selected: modelType === 'lithology' }" @click="selectModelType('lithology')">
            <span class="training-option-icon lithology">◈</span><span><b>{{ tr('Классы литологии', 'Litologiya sinflari') }}</b><small>DCID · ResNet-50</small></span><i>{{ modelType === 'lithology' ? '✓' : '' }}</i>
          </button>
        </div>

        <div v-if="loading" class="training-dataset-card loading-card"><span class="training-spinner"></span>{{ tr('Проверяем папки и разметку…', 'Papkalar va belgilar tekshirilmoqda…') }}</div>
        <div v-else-if="selectedDataset" class="training-dataset-card" :class="{ ready: selectedDataset.ready }">
          <div class="dataset-card-top"><span class="dataset-glyph">{{ selectedDataset.ready ? '✓' : '!' }}</span><div><b>{{ modelType === 'lithology' ? tr('Классификатор литологии DCID', 'DCID litologiya klassifikatori') : tr('Сегментация ящика и керна', 'Quti va kern segmentatsiyasi') }}</b><small>{{ tr('ЛОКАЛЬНЫЙ НАБОР ДАННЫХ', 'MAHALLIY MA’LUMOTLAR TO‘PLAMI') }}</small></div><span class="dataset-state">{{ selectedDataset.ready ? tr('ГОТОВ', 'TAYYOR') : tr('НУЖНЫ ДАННЫЕ', 'MA’LUMOT KERAK') }}</span></div>
          <p>{{ modelType === 'lithology' ? tr('Изображения сгруппированы по классам литологии.', 'Rasmlar litologiya sinflari bo‘yicha guruhlangan.') : tr('Разметка YOLO для классов tray и core_run.', 'tray va core_run sinflari uchun YOLO belgilari.') }}</p>
          <div v-if="selectedDataset.ready" class="dataset-stats"><span><b>{{ selectedDataset.image_count?.toLocaleString() || 0 }}</b>{{ tr('изображений', 'rasm') }}</span><span><b>{{ selectedDataset.class_count }}</b>{{ tr('классов', 'sinf') }}</span><span v-if="selectedDataset.annotation_count"><b>{{ selectedDataset.annotation_count.toLocaleString() }}</b>{{ tr('разметок', 'belgi') }}</span></div>
          <div v-else class="dataset-reason">{{ datasetReason(selectedDataset) }}</div>
        </div>

        <div class="dataset-zip-import">
          <input ref="archiveInput" type="file" accept=".zip,application/zip" @change="onArchiveSelected">
          <button class="dataset-zip-button" :disabled="uploading || !!activeJob" @click="chooseArchive"><span class="dataset-zip-icon">⇧</span><span><b>{{ tr('Загрузить ZIP-архив', 'ZIP arxivini yuklash') }}</b><small>{{ tr('Полный набор данных · ZIP до 8 ГБ', 'To‘liq ma’lumotlar to‘plami · 8 GB gacha ZIP') }}</small></span><i>{{ uploading ? `${uploadProgress}%` : '↗' }}</i></button>
          <p>{{ tr('Архив заменит выбранный набор целиком. Сначала сервер распакует его в отдельную папку и проверит структуру и разметку.', 'Arxiv tanlangan to‘plamni to‘liq almashtiradi. Avval server uni alohida papkaga ochib, tuzilishi va belgilarini tekshiradi.') }}</p>
          <div v-if="uploading" class="dataset-upload-progress"><div><span>{{ uploadStage === 'processing' ? tr('Проверяем и устанавливаем набор…', 'To‘plam tekshirilmoqda va o‘rnatilmoqda…') : tr('Загружаем архив…', 'Arxiv yuklanmoqda…') }}</span><b>{{ uploadStage === 'processing' ? tr('ОБРАБОТКА', 'QAYTA ISHLASH') : `${uploadProgress}%` }}</b></div><span class="dataset-upload-track"><i :style="{ width: `${uploadProgress}%` }"></i></span></div>
        </div>

        <div class="training-instructions">
          <span class="instructions-icon">i</span>
          <div v-if="modelType === 'core_segmentation'"><b>{{ tr('Структура ZIP для YOLO', 'YOLO ZIP tuzilishi') }}</b><p>{{ tr('В корне архива: core_data.yaml, images/train и images/val, labels/train и labels/val. Каждому изображению нужен одноимённый .txt с polygon-разметкой tray и core_run; для отрицательного примера положите пустой .txt.', 'Arxiv ildizida: core_data.yaml, images/train va images/val, labels/train va labels/val. Har bir rasm uchun tray va core_run polygon belgilari yozilgan bir xil nomli .txt kerak; manfiy misol uchun bo‘sh .txt qo‘ying.') }}</p></div>
          <div v-else><b>{{ tr('Структура ZIP для DCID', 'DCID ZIP tuzilishi') }}</b><p>{{ tr('В корне архива: папки классов или пары train/ClassName/ и test/ClassName/. Каждая литология должна иметь минимум два обучающих изображения для проверки.', 'Arxiv ildizida sinf papkalari yoki train/ClassName/ va test/ClassName/ juftligi bo‘lsin. Tekshiruv uchun har bir litologiyada kamida ikkita o‘quv rasmi kerak.') }}</p></div>
        </div>

        <label class="training-model-name"><span>{{ tr('НАЗВАНИЕ СОХРАНЯЕМОЙ МОДЕЛИ', 'SAQLANADIGAN MODEL NOMI') }}</span><input v-model.trim="modelNameInput" type="text" maxlength="160" :placeholder="tr('Например: Керн модель · проект 04', 'Masalan: Kern modeli · loyiha 04')"></label>

        <div class="training-params">
          <label><span>{{ tr('ЭПОХИ', 'EPOCHLAR') }}</span><input v-model.number="epochs" type="number" min="1" :max="maxEpochs"></label>
          <label><span>{{ tr('РАЗМЕР ПАКЕТА', 'BATCH HAJMI') }}</span><input v-model.number="batchSize" type="number" min="1" :max="maxBatchSize"></label>
          <div class="training-compute-note"><span>⌁</span>{{ tr('CPU · один процесс · безопасно для памяти', 'CPU · bitta jarayon · xotira uchun tejamkor') }}</div>
        </div>
        <button class="training-start" :disabled="!selectedDataset?.ready || activeJob || scheduling || uploading || loading || epochs < 1 || epochs > maxEpochs || batchSize < 1 || batchSize > maxBatchSize" @click="scheduleTraining">
          <span>{{ scheduling ? tr('Добавляем в очередь…', 'Navbatga qo‘shilmoqda…') : activeJob ? tr('Обучение уже выполняется', 'O‘qitish davom etmoqda') : tr('Запустить обучение', 'O‘qitishni boshlash') }}</span><i>{{ scheduling ? '…' : '↗' }}</i>
        </button>
      </section>

      <aside class="training-side">
        <section v-if="uploading" class="training-panel live-training-panel">
          <div class="training-panel-heading compact">
            <div><span class="section-kicker">{{ modelName(modelType) }}</span><h2>{{ tr('Загрузка набора', 'To‘plamni yuklash') }}</h2></div>
            <span class="training-live-indicator active"><i></i>{{ uploadProgress }}%</span>
          </div>
          <div class="training-idle">
            <b>{{ archiveName }}</b>
            <p v-if="uploadStage === 'processing'">{{ tr('Архив передан. Ждём подтверждения установки от сервера.', 'Arxiv yuborildi. Server o‘rnatishni tasdiqlashini kutyapmiz.') }}</p>
            <p v-else>{{ tr('Оставьте вкладку открытой. Количество изображений обновится после проверки архива.', 'Varaqni ochiq qoldiring. Arxiv tekshirilgach, rasmlar soni yangilanadi.') }}</p>
          </div>
        </section>
        <section v-else class="training-panel live-training-panel">
          <div class="training-panel-heading compact">
            <div>
              <span class="section-kicker">{{ tr('СОСТОЯНИЕ', 'HOLATI') }}</span>
              <h2>{{ !activeJob && latestJob ? tr('Последний запуск', 'Oxirgi ishga tushirish') : tr('Текущий запуск', 'Joriy ishga tushirish') }}</h2>
            </div>
            <span class="training-live-indicator" :class="{ active: activeJob }"><i></i>{{ activeJob ? tr('LIVE', 'JONLI') : tr('ОЖИДАНИЕ', 'KUTISH') }}</span>
          </div>
          <div v-if="activeJob" class="live-job">
            <div class="live-job-title"><span class="live-model-icon">{{ activeJob.model_type === 'lithology' ? '◈' : '◫' }}</span><div><b>{{ modelName(activeJob.model_type) }}</b><small>{{ activeJob.id.slice(0, 8) }} · {{ messageForStatus(activeJob.status) }}</small></div></div>
            <div class="training-progress-meta"><span>{{ stageName(activeJob.progress?.stage) }}</span><b>{{ progressPercent.toFixed(0) }}%</b></div>
            <div class="training-progress-track"><span :style="{ width: `${progressPercent}%` }"></span></div>
            <div class="training-progress-foot"><span>{{ tr('Эпоха', 'Epoch') }} {{ epochText }}</span><span>{{ activeJob.progress?.batch && activeJob.progress?.batches ? `${tr('Пакет', 'Batch')} ${activeJob.progress.batch}/${activeJob.progress.batches}` : '' }}</span></div>
            <div v-if="activeJob.progress?.validation_accuracy != null" class="training-metric">{{ tr('Точность проверки', 'Tekshiruv aniqligi') }} <b>{{ (activeJob.progress.validation_accuracy * 100).toFixed(1) }}%</b></div>
            <div v-if="activeJob.error" class="training-job-error">{{ localizeMessage(activeJob.error) }}</div>
            <details v-if="activeJob.log_tail" class="training-log"><summary>{{ tr('Журнал запуска', 'Ishga tushirish jurnali') }}</summary><pre>{{ activeJob.log_tail }}</pre></details>
          </div>
          <div v-else class="training-idle"><span class="idle-orbit" :class="{ success: latestJob?.status === 'succeeded', failed: latestJob?.status === 'failed' }">{{ latestJob?.status === 'succeeded' ? '✓' : latestJob?.status === 'failed' ? '!' : '◌' }}</span><b>{{ latestJob?.status === 'succeeded' ? tr('Модель успешно обновлена', 'Model muvaffaqiyatli yangilandi') : latestJob?.status === 'failed' ? tr('Обучение завершилось с ошибкой', 'O‘qitish xato bilan tugadi') : tr('Очередь свободна', 'Navbat bo‘sh') }}</b><p v-if="latestJob?.status === 'succeeded'">{{ tr('Активный checkpoint:', 'Faol checkpoint:') }} {{ latestJob.checkpoint || '—' }}<template v-if="latestJob.progress?.validation_accuracy != null"> · {{ tr('точность', 'aniqlik') }} {{ (latestJob.progress.validation_accuracy * 100).toFixed(1) }}%</template></p><p v-else-if="latestJob?.status === 'failed'">{{ localizeMessage(latestJob.error) }}</p><p v-else>{{ tr('Выберите готовый набор данных слева, чтобы создать запуск.', 'Ishga tushirish uchun chap tomondan tayyor ma’lumotlar to‘plamini tanlang.') }}</p></div>
          <div class="training-pipeline-line"><span :class="{ active: activeJob?.status === 'queued' || activeJob?.status === 'running' }">01</span><i></i><span :class="{ active: activeJob?.status === 'running' }">02</span><i></i><span :class="{ active: !activeJob && latestJob?.status === 'succeeded' }">03</span><small>{{ tr('ОЧЕРЕДЬ', 'NAVBAT') }}</small><small>{{ tr('ОБУЧЕНИЕ', 'O‘QITISH') }}</small><small>{{ tr('МОДЕЛЬ', 'MODEL') }}</small></div>
        </section>

        <section class="training-panel training-history">
          <div class="training-panel-heading compact"><div><span class="section-kicker">{{ tr('ЖУРНАЛ', 'JURNAL') }}</span><h2>{{ tr('Недавние запуски', 'So‘nggi ishga tushirishlar') }}</h2></div><span class="history-count">{{ jobs.length }}</span></div>
          <div v-if="!jobs.length" class="history-empty">{{ tr('История запусков появится здесь.', 'Ishga tushirishlar tarixi shu yerda ko‘rinadi.') }}</div>
          <ul v-else class="training-history-list">
            <li v-for="job in jobs.slice(0, 6)" :key="job.id">
              <span class="history-status" :class="job.status">{{ job.status === 'succeeded' ? '✓' : job.status === 'failed' ? '!' : job.status === 'running' ? '↻' : '·' }}</span>
              <span class="history-copy"><b>{{ modelName(job.model_type) }}</b><small>{{ new Date(job.created_at).toLocaleString() }} · {{ job.config.epochs }} {{ tr('эпох', 'epoch') }}</small></span>
              <span class="history-label" :class="job.status">{{ messageForStatus(job.status) }}</span>
            </li>
          </ul>
        </section>

        <section class="training-panel model-library">
          <div class="training-panel-heading compact"><div><span class="section-kicker">{{ tr('ВЕРСИИ', 'VERSIYALAR') }}</span><h2>{{ tr('Библиотека моделей', 'Modellar kutubxonasi') }}</h2></div><span class="history-count">{{ models.length }}</span></div>
          <div v-if="!models.length" class="history-empty">{{ tr('Сохранённые модели появятся после обучения или при обнаружении готовых весов.', 'Saqlangan modellar o‘qitishdan keyin yoki tayyor og‘irliklar topilganda ko‘rinadi.') }}</div>
          <ul v-else class="model-version-list">
            <li v-for="model in models" :key="model.id" class="model-version-card" :class="{ active: model.active }">
              <div class="model-version-top"><span class="model-version-icon" :class="model.model_type">{{ model.model_type === 'lithology' ? '◈' : '◫' }}</span><span class="model-version-title"><b>{{ model.name }}</b><small>{{ modelName(model.model_type) }}</small></span><span v-if="model.active" class="model-active-pill"><i></i>{{ tr('АКТИВНА', 'FAOL') }}</span></div>
              <p class="model-data-summary">{{ formatModelData(model) }}</p>
              <div class="model-version-meta"><span>{{ model.training_config?.epochs ? `${model.training_config.epochs} ${tr('эпох', 'epoch')}` : tr('Весы импортированы', 'Og‘irliklar import qilingan') }}</span><span v-if="modelMetrics(model)">{{ modelMetrics(model) }}</span><time>{{ new Date(model.created_at).toLocaleDateString() }}</time></div>
              <div class="model-version-actions"><button v-if="!model.active" :disabled="modelActionId === model.id" @click="activateModel(model)">{{ modelActionId === model.id ? tr('АКТИВАЦИЯ…', 'FAOLLASHTIRILMOQDA…') : tr('Сделать активной', 'Faollashtirish') }}</button><span v-else class="model-current-label">{{ tr('Используется сейчас', 'Hozir ishlatilmoqda') }}</span><button class="model-delete-button" :disabled="modelActionId === model.id" @click="deleteTarget = model">{{ tr('Удалить', 'O‘chirish') }}</button></div>
            </li>
          </ul>
        </section>
      </aside>
    </div>

    <div v-if="deleteTarget" class="model-delete-backdrop" @click.self="deleteTarget = null">
      <section class="model-delete-dialog" role="dialog" aria-modal="true" :aria-label="tr('Удаление модели', 'Modelni o‘chirish')">
        <span class="model-delete-symbol">×</span><span class="section-kicker">{{ tr('УДАЛЕНИЕ ВЕРСИИ', 'VERSIYANI O‘CHIRISH') }}</span>
        <h2>{{ tr('Удалить эту модель?', 'Ushbu model o‘chirilsinmi?') }}</h2>
        <p><b>{{ deleteTarget.name }}</b><br>{{ deleteTarget.active ? tr('Это активная модель. Другая сохранённая версия станет активной, если она есть; иначе активной модели не останется.', 'Bu faol model. Boshqa saqlangan versiya bo‘lsa, u faollashadi; aks holda faol model qolmaydi.') : tr('Файл модели и запись библиотеки будут удалены.', 'Model fayli va kutubxonadagi yozuv o‘chiriladi.') }}</p>
        <div><button class="model-delete-cancel" :disabled="modelActionId === deleteTarget.id" @click="deleteTarget = null">{{ tr('Отмена', 'Bekor qilish') }}</button><button class="model-delete-confirm" :disabled="modelActionId === deleteTarget.id" @click="deleteModel">{{ modelActionId === deleteTarget.id ? tr('Удаление…', 'O‘chirilmoqda…') : tr('Удалить модель', 'Modelni o‘chirish') }}</button></div>
      </section>
    </div>
  </section>
</template>
