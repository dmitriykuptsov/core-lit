<script setup>
import { computed, ref, watch } from 'vue'
import { localizeMessage, tr } from '../i18n/index.js'

const props = defineProps({
  open: Boolean,
  projects: { type: Array, default: () => [] },
  saving: Boolean,
  error: { type: String, default: '' },
})
const emit = defineEmits([
  'close', 'create-project', 'rename-project', 'delete-project',
  'create-borehole', 'rename-borehole', 'delete-borehole',
])

const activeProjectId = ref(null)
const newProjectName = ref('')
const newBoreholeIdentifier = ref('')
const editingProjectId = ref(null)
const editingProjectName = ref('')
const editingBoreholeId = ref(null)
const editingBoreholeIdentifier = ref('')
const pendingDelete = ref(null)
const currentProjectPage = ref(1)
const projectsPerPage = 6
const activeProject = computed(() => props.projects.find((project) => project.id === activeProjectId.value) || null)
const totalProjectPages = computed(() => Math.max(1, Math.ceil(props.projects.length / projectsPerPage)))
const firstVisibleProject = computed(() => props.projects.length ? (currentProjectPage.value - 1) * projectsPerPage + 1 : 0)
const lastVisibleProject = computed(() => Math.min(currentProjectPage.value * projectsPerPage, props.projects.length))
const visibleProjects = computed(() => {
  const start = (currentProjectPage.value - 1) * projectsPerPage
  return props.projects.slice(start, start + projectsPerPage)
})

watch(() => [props.open, props.projects], ([open]) => {
  if (!open) return
  if (!props.projects.some((project) => project.id === activeProjectId.value)) {
    activeProjectId.value = props.projects[0]?.id ?? null
  }
  const activeIndex = props.projects.findIndex((project) => project.id === activeProjectId.value)
  currentProjectPage.value = activeIndex < 0 ? 1 : Math.floor(activeIndex / projectsPerPage) + 1
  currentProjectPage.value = Math.min(currentProjectPage.value, totalProjectPages.value)
}, { immediate: true, deep: true })

function submitProject() {
  const name = newProjectName.value.trim()
  if (!name || props.saving) return
  emit('create-project', name)
  newProjectName.value = ''
}

function submitBorehole() {
  const identifier = newBoreholeIdentifier.value.trim()
  if (!identifier || !activeProject.value || props.saving) return
  emit('create-borehole', { project_id: activeProject.value.id, identifier })
  newBoreholeIdentifier.value = ''
}

function startProjectEdit(project) {
  editingProjectId.value = project.id
  editingProjectName.value = project.name
}

function submitProjectEdit() {
  const name = editingProjectName.value.trim()
  if (!name || props.saving || editingProjectId.value == null) return
  emit('rename-project', { id: editingProjectId.value, name })
  editingProjectId.value = null
}

function startBoreholeEdit(borehole) {
  editingBoreholeId.value = borehole.id
  editingBoreholeIdentifier.value = borehole.identifier
}

function submitBoreholeEdit() {
  const identifier = editingBoreholeIdentifier.value.trim()
  if (!identifier || props.saving || editingBoreholeId.value == null) return
  emit('rename-borehole', { id: editingBoreholeId.value, identifier })
  editingBoreholeId.value = null
}

function removeProject(project) {
  if (props.saving) return
  pendingDelete.value = { kind: 'project', id: project.id, name: project.name }
}

function removeBorehole(borehole) {
  if (props.saving) return
  pendingDelete.value = { kind: 'borehole', id: borehole.id, name: borehole.identifier }
}

function confirmDelete() {
  if (!pendingDelete.value || props.saving) return
  emit(pendingDelete.value.kind === 'project' ? 'delete-project' : 'delete-borehole', pendingDelete.value.id)
  pendingDelete.value = null
}

function handleEscape() {
  if (pendingDelete.value) pendingDelete.value = null
  else emit('close')
}
</script>

<template>
  <div v-if="open" class="catalog-modal-backdrop" role="presentation" @click.self="emit('close')" @keydown.esc.stop="handleEscape" tabindex="-1">
    <section class="catalog-modal" role="dialog" aria-modal="true" :aria-label="tr('Справочник проектов и скважин', 'Loyiha va quduqlar katalogi')">
      <header class="catalog-modal-header">
        <div><span class="section-kicker">{{ tr('СПРАВОЧНИК МЕСТОРОЖДЕНИЯ', 'KONLAR KATALOGI') }}</span><h2>{{ tr('Проекты и скважины', 'Loyihalar va quduqlar') }}</h2><p>{{ tr('Организуйте снимки керна по проектам и скважинам.', 'Kern rasmlarini loyiha va quduqlar bo‘yicha tartiblang.') }}</p></div>
        <button class="catalog-close" type="button" :aria-label="tr('Закрыть', 'Yopish')" @click="emit('close')">×</button>
      </header>

      <p v-if="error" class="catalog-error" role="alert">{{ localizeMessage(error) }}</p>

      <div class="catalog-columns">
        <section class="catalog-pane project-pane">
          <div class="catalog-pane-heading"><div><span class="catalog-step">01</span><h3>{{ tr('Проекты', 'Loyihalar') }}</h3></div><span>{{ projects.length }}</span></div>
          <form class="catalog-add-form" @submit.prevent="submitProject">
            <input v-model="newProjectName" maxlength="160" :placeholder="tr('Название нового проекта', 'Yangi loyiha nomi')" :aria-label="tr('Название нового проекта', 'Yangi loyiha nomi')" />
            <button type="submit" :disabled="saving || !newProjectName.trim()" :aria-label="tr('Добавить проект', 'Loyiha qo‘shish')">＋</button>
          </form>
          <div v-if="!projects.length" class="catalog-empty"><span>◇</span><b>{{ tr('Пока нет проектов', 'Hozircha loyiha yo‘q') }}</b><small>{{ tr('Добавьте первый проект.', 'Birinchi loyihani qo‘shing.') }}</small></div>
          <ul v-else class="catalog-list project-list">
            <li v-for="project in visibleProjects" :key="project.id" :class="{ selected: project.id === activeProjectId }">
              <form v-if="editingProjectId === project.id" class="catalog-inline-edit" @submit.prevent="submitProjectEdit"><input v-model="editingProjectName" maxlength="160" :aria-label="tr('Название проекта', 'Loyiha nomi')" /><button type="submit" :disabled="saving || !editingProjectName.trim()">{{ tr('Сохранить', 'Saqlash') }}</button><button type="button" @click="editingProjectId = null">{{ tr('Отмена', 'Bekor qilish') }}</button></form>
              <template v-else><button class="catalog-item-main" type="button" @click="activeProjectId = project.id"><span class="catalog-project-glyph">⌂</span><span class="catalog-item-copy"><b>{{ project.name }}</b><small>{{ project.boreholes.length }} {{ tr('скв.', 'quduq') }}</small></span><span class="catalog-chevron">›</span></button><div class="catalog-item-actions"><button type="button" :disabled="saving" :aria-label="tr('Переименовать проект', 'Loyiha nomini o‘zgartirish')" @click="startProjectEdit(project)">✎</button><button type="button" class="catalog-delete" :disabled="saving" :aria-label="tr('Удалить проект', 'Loyihani o‘chirish')" @click="removeProject(project)">×</button></div></template>
            </li>
          </ul>
          <nav v-if="totalProjectPages > 1" class="catalog-pagination" :aria-label="tr('Страницы проектов', 'Loyiha sahifalari')">
            <button type="button" :disabled="currentProjectPage <= 1" :aria-label="tr('Предыдущая страница', 'Oldingi sahifa')" @click="currentProjectPage--">‹</button>
            <span>{{ tr(`${firstVisibleProject}–${lastVisibleProject} из ${projects.length} · страница ${currentProjectPage}/${totalProjectPages}`, `${projects.length} tadan ${firstVisibleProject}–${lastVisibleProject} · ${currentProjectPage}/${totalProjectPages}-sahifa`) }}</span>
            <button type="button" :disabled="currentProjectPage >= totalProjectPages" :aria-label="tr('Следующая страница', 'Keyingi sahifa')" @click="currentProjectPage++">›</button>
          </nav>
        </section>

        <section class="catalog-pane borehole-pane">
          <div class="catalog-pane-heading"><div><span class="catalog-step">02</span><h3>{{ tr('Скважины', 'Quduqlar') }}</h3></div><span>{{ activeProject?.boreholes.length || 0 }}</span></div>
          <div v-if="!activeProject" class="catalog-empty borehole-empty"><span>⌖</span><b>{{ tr('Выберите проект', 'Loyihani tanlang') }}</b><small>{{ tr('Сначала добавьте или выберите проект.', 'Avval loyihani qo‘shing yoki tanlang.') }}</small></div>
          <template v-else>
            <div class="active-project-chip"><span>⌂</span><div><small>{{ tr('ТЕКУЩИЙ ПРОЕКТ', 'JORIY LOYIHA') }}</small><b>{{ activeProject.name }}</b></div></div>
            <form class="catalog-add-form" @submit.prevent="submitBorehole">
              <input v-model="newBoreholeIdentifier" maxlength="120" :placeholder="tr('Идентификатор новой скважины', 'Yangi quduq identifikatori')" :aria-label="tr('Идентификатор новой скважины', 'Yangi quduq identifikatori')" />
              <button type="submit" :disabled="saving || !newBoreholeIdentifier.trim()" :aria-label="tr('Добавить скважину', 'Quduq qo‘shish')">＋</button>
            </form>
            <div v-if="!activeProject.boreholes.length" class="catalog-empty borehole-empty"><span>⌖</span><b>{{ tr('Скважин пока нет', 'Hozircha quduqlar yo‘q') }}</b><small>{{ tr('Добавьте идентификатор скважины выше.', 'Yuqoriga quduq identifikatorini kiriting.') }}</small></div>
            <ul v-else class="catalog-list borehole-list">
              <li v-for="borehole in activeProject.boreholes" :key="borehole.id">
                <span class="borehole-glyph">⌖</span>
                <form v-if="editingBoreholeId === borehole.id" class="catalog-inline-edit" @submit.prevent="submitBoreholeEdit"><input v-model="editingBoreholeIdentifier" maxlength="120" :aria-label="tr('Идентификатор скважины', 'Quduq identifikatori')" /><button type="submit" :disabled="saving || !editingBoreholeIdentifier.trim()">{{ tr('Сохранить', 'Saqlash') }}</button><button type="button" @click="editingBoreholeId = null">{{ tr('Отмена', 'Bekor qilish') }}</button></form>
                <template v-else><b class="borehole-name">{{ borehole.identifier }}</b><div class="catalog-item-actions"><button type="button" :disabled="saving" :aria-label="tr('Переименовать скважину', 'Quduq nomini o‘zgartirish')" @click="startBoreholeEdit(borehole)">✎</button><button type="button" class="catalog-delete" :disabled="saving" :aria-label="tr('Удалить скважину', 'Quduqni o‘chirish')" @click="removeBorehole(borehole)">×</button></div></template>
              </li>
            </ul>
          </template>
        </section>
      </div>

      <footer class="catalog-modal-footer"><span>{{ tr('Изменения каталога применяются к назначениям на снимках.', 'Katalog o‘zgarishlari rasmlarga biriktirilgan ma’lumotlarga qo‘llanadi.') }}</span><button type="button" class="primary-button" @click="emit('close')">{{ tr('Готово', 'Tayyor') }}<span>✓</span></button></footer>
    </section>
    <div v-if="pendingDelete" class="catalog-confirm-backdrop" role="presentation" @click.self="pendingDelete = null">
      <section class="catalog-confirm-dialog" role="alertdialog" aria-modal="true" :aria-label="tr('Подтвердить удаление', 'O‘chirishni tasdiqlash')">
        <span class="catalog-confirm-icon">!</span>
        <span class="section-kicker">{{ tr('ИЗМЕНЕНИЕ СПРАВОЧНИКА', 'KATALOGNI O‘ZGARTIRISH') }}</span>
        <h3>{{ pendingDelete.kind === 'project' ? tr(`Удалить проект «${pendingDelete.name}»?`, `“${pendingDelete.name}” loyihasi o‘chirilsinmi?`) : tr(`Удалить скважину «${pendingDelete.name}»?`, `“${pendingDelete.name}” qudug‘i o‘chirilsinmi?`) }}</h3>
        <p>{{ pendingDelete.kind === 'project' ? tr('Проект и все его скважины будут удалены. Привязки этих снимков керна будут очищены.', 'Loyiha va uning barcha quduqlari o‘chiriladi. Shu kern rasmlaridagi biriktirmalar ham olib tashlanadi.') : tr('Скважина будет удалена. Привязанные снимки сохранят проект.', 'Quduq o‘chiriladi. Biriktirilgan rasmlardagi loyiha saqlanadi.') }}</p>
        <div class="catalog-confirm-actions"><button type="button" class="catalog-cancel-button" @click="pendingDelete = null">{{ tr('Отмена', 'Bekor qilish') }}</button><button type="button" class="catalog-confirm-delete" :disabled="saving" @click="confirmDelete">{{ tr('Удалить', 'O‘chirish') }}</button></div>
      </section>
    </div>
  </div>
</template>
