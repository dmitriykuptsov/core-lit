import { ref } from 'vue'

const allowedLocales = new Set(['ru', 'uz'])
const storedLocale = typeof localStorage === 'undefined' ? 'ru' : localStorage.getItem('corelit-locale')
export const locale = ref(allowedLocales.has(storedLocale) ? storedLocale : 'ru')

export function setLocale(nextLocale) {
  if (!allowedLocales.has(nextLocale)) return
  locale.value = nextLocale
  if (typeof localStorage !== 'undefined') localStorage.setItem('corelit-locale', nextLocale)
}

// Pass both strings directly in templates so Vue tracks the reactive locale.
export function tr(russian, uzbek) {
  return locale.value === 'uz' ? uzbek : russian
}

const messagesUz = {
  'Проверьте границы на снимке.': 'Rasmdagi chegaralarni tekshiring.',
  'Не удалось сохранить разметку.': 'Belgilashni saqlab bo‘lmadi.',
  'Не удалось удалить снимок.': 'Rasmni o‘chirib bo‘lmadi.',
  'Не удалось удалить результаты.': 'Natijalarni o‘chirib bo‘lmadi.',
  'Исходный снимок не найден.': 'Asl rasm topilmadi.',
  'Подтвердите изменение участков с интервалами.': 'Intervalli bo‘laklarni o‘zgartirishni tasdiqlang.',
  'Дождитесь завершения обработки снимка.': 'Rasmga ishlov berish tugashini kuting.',
  'Разметка изменилась. Откройте анализ заново.': 'Belgilash o‘zgardi. Tahlilni qayta oching.',
  'Слишком большая суммарная площадь рамок.': 'Ramkalarning umumiy maydoni juda katta.',
  'Выберите файл изображения.': 'Rasm faylini tanlang.',
  'Поддерживаемые форматы: JPG, PNG и TIFF.': 'Qo‘llab-quvvatlanadigan formatlar: JPG, PNG va TIFF.',
  'Размер изображения не должен превышать 25 МБ.': 'Rasm hajmi 25 MB dan oshmasligi kerak.',
  'Анализ не найден.': 'Tahlil topilmadi.',
  'Участок керна не найден.': 'Kern bo‘lagi topilmadi.',
  'Интервалы одного участка керна не должны пересекаться.': 'Bitta kern bo‘lagidagi intervallar bir-birini qoplamasligi kerak.',
  'Интервал не найден.': 'Interval topilmadi.',
  'Добавьте хотя бы один распознанный участок керна.': 'Kamida bitta aniqlangan kern bo‘lagini kiriting.',
  'Нельзя заменять участки керна после классификации интервалов литологии.': 'Litologiya intervallari tasniflangach, kern bo‘laklarini almashtirib bo‘lmaydi.',
  'Не удалось прочитать загруженное изображение.': 'Yuklangan rasmni o‘qib bo‘lmadi.',
  'Модель не обнаружила участки керна.': 'Model kern bo‘laklarini aniqlamadi.',
  'Не удалось сохранить измерения участка.': 'Bo‘lak o‘lchovlarini saqlab bo‘lmadi.',
  'Измерения участка сохранены.': 'Bo‘lak o‘lchovlari saqlandi.',
  'Исправления сохранены вместе с исходными прогнозами модели.': 'Tuzatishlar modelning dastlabki bashoratlari bilan birga saqlandi.',
  'Не удалось сохранить исправления.': 'Tuzatishlarni saqlab bo‘lmadi.',
  'Не удалось загрузить изображения керна.': 'Kern rasmlarini yuklab bo‘lmadi.',
  'Проверьте параметры поиска и номер страницы.': 'Qidiruv parametrlarini va sahifa raqamini tekshiring.',
  'Глубина поиска должна быть неотрицательным числом.': 'Qidiruv chuqurligi manfiy bo‘lmagan son bo‘lishi kerak.',
  'Начальная глубина поиска должна быть меньше конечной.': 'Boshlang‘ich qidiruv chuqurligi yakuniy chuqurlikdan kichik bo‘lishi kerak.',
  'Не удалось подключиться к сервису анализа.': 'Tahlil xizmatiga ulanib bo‘lmadi.',
  'Не удалось загрузить классы литологии.': 'Litologiya sinflarini yuklab bo‘lmadi.',
  'Не удалось открыть это изображение керна.': 'Bu kern rasmini ochib bo‘lmadi.',
  'Не удалось загрузить изображение.': 'Rasmni yuklab bo‘lmadi.',
  'Не удалось обновить статус анализа.': 'Tahlil holatini yangilab bo‘lmadi.',
  'Не удалось добавить классификацию литологии в очередь.': 'Litologiya tasnifini navbatga qo‘shib bo‘lmadi.',
  'Не удалось добавить распознавание керна в очередь.': 'Kernni aniqlashni navbatga qo‘shib bo‘lmadi.',
  'Глубина и длина керна должны быть числами.': 'Chuqurlik va kern uzunligi son bo‘lishi kerak.',
  'Начальная глубина не может быть отрицательной.': 'Boshlang‘ich chuqurlik manfiy bo‘lishi mumkin emas.',
  'Конечная глубина должна быть больше неотрицательной начальной глубины.': 'Yakuniy chuqurlik noldan kichik bo‘lmagan boshlang‘ich chuqurlikdan katta bo‘lishi kerak.',
  'Длина керна должна быть больше нуля.': 'Kern uzunligi noldan katta bo‘lishi kerak.',
  'Для участка с интервалами литологии необходимо указать начальную и конечную глубину.': 'Litologiya intervallari bor bo‘lak uchun boshlang‘ich va yakuniy chuqurlikni kiriting.',
  'Новый диапазон глубины должен включать сохранённые интервалы литологии.': 'Yangi chuqurlik oralig‘i saqlangan litologiya intervallarini qamrab olishi kerak.',
  'Введите числовые значения начальной и конечной глубины интервала.': 'Intervalning boshlang‘ich va yakuniy chuqurligini son bilan kiriting.',
  'Конечная глубина интервала должна быть больше неотрицательной начальной глубины.': 'Intervalning yakuniy chuqurligi noldan kichik bo‘lmagan boshlang‘ich chuqurlikdan katta bo‘lishi kerak.',
  'Интервал начинается раньше диапазона глубины этого участка керна.': 'Interval ushbu kern bo‘lagining chuqurlik oralig‘idan oldin boshlanadi.',
  'Интервал заканчивается позже диапазона глубины этого участка керна.': 'Interval ushbu kern bo‘lagining chuqurlik oralig‘idan keyin tugaydi.',
  'Название литологии должно содержать от 1 до 120 символов.': 'Litologiya nomi 1 dan 120 tagacha belgidan iborat bo‘lishi kerak.',
  'Описание должно быть текстом.': 'Tavsif matn bo‘lishi kerak.',
  'Перед классификацией литологии необходимо распознать участки керна.': 'Litologiyani tasniflashdan oldin kern bo‘laklarini aniqlash kerak.',
  'Эти участки керна уже классифицированы. Измените прогнозы на панели проверки.': 'Bu kern bo‘laklari allaqachon tasniflangan. Bashoratlarni tekshiruv panelida tahrirlang.',
  'Убедитесь, что изображение полностью помещается в границы модели.': 'Rasm model chegaralariga to‘liq sig‘ishini tekshiring.',
  'Сначала сохраните изменения интервалов литологии, затем меняйте измерения участка керна.': 'Kern bo‘lagi o‘lchovlarini o‘zgartirishdan oldin litologiya intervallaridagi o‘zgarishlarni saqlang.',
  'Для каждого интервала укажите корректную начальную глубину и большую конечную глубину.': 'Har bir interval uchun to‘g‘ri boshlang‘ich va undan katta yakuniy chuqurlikni kiriting.',
  'Перед сохранением укажите класс литологии для каждого интервала.': 'Saqlashdan oldin har bir interval uchun litologiya sinfini tanlang.',
  'Не удалось сохранить изменения интервала.': 'Intervaldagi o‘zgarishlarni saqlab bo‘lmadi.',
  'Не удалось экспортировать описание литологии.': 'Litologiya tavsifini eksport qilib bo‘lmadi.',
  'Нет интервалов литологии для экспорта.': 'Eksport qilish uchun litologiya intervallari topilmadi.',
  'Не удалось загрузить проекты и скважины.': 'Loyiha va quduqlarni yuklab bo‘lmadi.',
  'Не удалось обновить каталог проектов и скважин.': 'Loyiha va quduqlar katalogini yangilab bo‘lmadi.',
  'Не удалось сохранить проект и скважину.': 'Loyiha va quduqni saqlab bo‘lmadi.',
  'Проект и скважина сохранены.': 'Loyiha va quduq saqlandi.',
  'Название проекта должно содержать от 1 до 160 символов.': 'Loyiha nomi 1 dan 160 tagacha belgidan iborat bo‘lishi kerak.',
  'Проект с таким названием уже существует.': 'Bunday nomdagi loyiha allaqachon mavjud.',
  'Проект не найден.': 'Loyiha topilmadi.',
  'Идентификатор скважины должен содержать от 1 до 120 символов.': 'Quduq identifikatori 1 dan 120 tagacha belgidan iborat bo‘lishi kerak.',
  'Такая скважина уже есть в этом проекте.': 'Bu loyiha ichida bunday quduq allaqachon mavjud.',
  'Скважина не найдена.': 'Quduq topilmadi.',
  'Выберите корректный проект и идентификатор скважины.': 'To‘g‘ri loyiha va quduq identifikatorini tanlang.',
  'Выбранная скважина относится к другому проекту.': 'Tanlangan quduq boshqa loyihaga tegishli.',
  'Не удалось сегментировать керн:': 'Kernni segmentlab bo‘lmadi:',
  'Не удалось классифицировать литологию:': 'Litologiyani tasniflab bo‘lmadi:',
  'Не найдены веса сегментации керна:': 'Kern segmentatsiyasi modeli og‘irliklari topilmadi:',
  'Не найдены веса классификатора литологии:': 'Litologiya tasniflagichi og‘irliklari topilmadi:',
  'Не удалось сегментировать керн.': 'Kernni segmentlab bo‘lmadi.',
  'Не удалось классифицировать литологию.': 'Litologiyani tasniflab bo‘lmadi.',
  'Не удалось проверить обучающие данные.': 'O‘quv ma’lumotlarini tekshirib bo‘lmadi.',
  'Не удалось загрузить историю обучения.': 'O‘qitish tarixini yuklab bo‘lmadi.',
  'Не удалось поставить обучение в очередь.': 'O‘qitishni navbatga qo‘shib bo‘lmadi.',
  'Выберите поддерживаемый тип модели.': 'Qo‘llab-quvvatlanadigan model turini tanlang.',
  'Количество эпох и размер пакета должны быть целыми числами.': 'Epochlar va batch hajmi butun son bo‘lishi kerak.',
  'Выберите поддерживаемый набор данных для этой модели.': 'Ushbu model uchun mos ma’lumotlar to‘plamini tanlang.',
  'Набор данных не готов к обучению. Обновите проверку и проверьте подсказки на экране.': 'Ma’lumotlar to‘plami o‘qitishga tayyor emas. Tekshiruvni yangilang va ekrandagi ko‘rsatmalarni bajaring.',
  'Файлы выбранного набора данных не найдены в training_data.': 'Tanlangan ma’lumotlar to‘plami fayllari training_data ichida topilmadi.',
  'Дождитесь завершения текущего обучения перед постановкой следующего.': 'Keyingi o‘qitishni navbatga qo‘shishdan oldin joriy o‘qitish tugashini kuting.',
  'Не удалось отправить задачу обучения. Проверьте Redis и training-worker.': 'O‘qitish vazifasini yuborib bo‘lmadi. Redis va training-worker holatini tekshiring.',
  'Воркер не отправлял обновления обучения более 30 минут. Проверьте его состояние и запустите обучение повторно.': 'Worker 30 daqiqadan ko‘proq vaqt davomida o‘qitish yangilanishlarini yubormadi. Uning holatini tekshiring va o‘qitishni qayta boshlang.',
}

export function localizeMessage(message) {
  if (message === "No module named 'vision'") {
    return tr(
      'Воркер не смог загрузить модуль vision. Проверьте команду запуска Celery на сервере.',
      'Worker vision modulini yuklay olmadi. Serverda Celery ishga tushirish buyrug‘ini tekshiring.',
    )
  }
  if (!message || locale.value !== 'uz') return message || ''
  const value = String(message)
  if (value.startsWith('Набор данных не готов к обучению:')) return 'Ma’lumotlar to‘plami o‘qitishga tayyor emas. Papkalar va belgilarni tekshiring.'
  if (value.startsWith('Для этой модели эпохи должны быть от')) return 'Ushbu model uchun epoch va batch qiymatlari ruxsat etilgan chegaradan tashqarida.'
  if (value.startsWith('Не удалось сегментировать керн:')) return 'Kernni segmentlashda xatolik yuz berdi. Rasm va model sozlamalarini tekshirib, qayta urinib ko‘ring.'
  if (value.startsWith('Не удалось классифицировать литологию:')) return 'Litologiyani tasniflashda xatolik yuz berdi. Model va tasvirni tekshiring.'
  let modelMatch = value.match(/^Не найдены веса сегментации керна: (.+?)\. Обучите модель командой (.+?) и поместите туда файл best\.pt\.$/)
  if (modelMatch) return `Kern segmentatsiyasi modeli og‘irliklari topilmadi: ${modelMatch[1]}. ${modelMatch[2]} buyrug‘i bilan modelni o‘rgating va best.pt faylini shu yerga joylang.`
  modelMatch = value.match(/^Не найдены веса классификатора литологии: (.+?)\. Сначала обучите классификатор DCID\.$/)
  if (modelMatch) return `Litologiya tasniflagichi og‘irliklari topilmadi: ${modelMatch[1]}. Avval DCID tasniflagichini o‘rgating.`
  let match = value.match(/^У участка (\d+) указаны неверные координаты или глубина\.$/)
  if (match) return `${match[1]}-bo‘lak uchun koordinatalar yoki chuqurlik noto‘g‘ri.`
  match = value.match(/^Участок (\d+) должен находиться в пределах изображения\.$/)
  if (match) return `${match[1]}-bo‘lak rasm chegaralari ichida bo‘lishi kerak.`
  match = value.match(/^Для участка (\d+) указан неверный диапазон глубины\.$/)
  if (match) return `${match[1]}-bo‘lak uchun chuqurlik oralig‘i noto‘g‘ri.`
  for (const [russian, uzbek] of Object.entries(messagesUz)) {
    if (value === russian) return uzbek
    if (value.startsWith(russian)) return `${uzbek}${value.slice(russian.length)}`
  }
  // Avoid showing raw server/library English errors in the Uzbek interface.
  return 'Tahlilni bajarishda xatolik yuz berdi. Rasm va model sozlamalarini tekshirib, qayta urinib ko‘ring.'
}
