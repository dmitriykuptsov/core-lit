<script setup>
import { locale, setLocale, tr } from '../i18n/index.js'

defineProps({ activeView: { type: String, required: true } })
const emit = defineEmits(['navigate', 'new-analysis'])
</script>

<template>
  <header class="app-header">
    <a class="brand" href="#" :aria-label="tr('Главная CoreLit', 'CoreLit bosh sahifasi')" @click.prevent="emit('navigate', 'library')">
      <span class="brand-mark"><svg viewBox="0 0 32 32" fill="none" aria-hidden="true"><path d="M8 23V9h3v11h13v3H8Z" fill="currentColor"/><path d="M11 9h13v3H11zM15 15h9v3h-9z" fill="currentColor" opacity=".72"/></svg></span>
      <span class="brand-name">corelit<span>{{ tr('ГЕОЛОГИЯ В КАЖДОМ СЛОЕ', 'HAR BIR QATLAMDA GEOLOGIYA') }}</span></span>
    </a>
    <nav class="main-nav" :aria-label="tr('Главная навигация', 'Asosiy menyu')">
      <button :class="{ active: activeView === 'library' }" @click="emit('navigate', 'library')">{{ tr('Анализы', 'Tahlillar') }}</button>
      <button :class="{ active: activeView === 'training' }" @click="emit('navigate', 'training')">{{ tr('Обучение AI', 'AI o‘qitish') }}</button>
      <button class="nav-new" :class="{ active: activeView === 'new' }" @click="emit('new-analysis')"><span>＋</span> {{ tr('Новый анализ', 'Yangi tahlil') }}</button>
    </nav>
    <div class="language-switch" :aria-label="tr('Выбор языка', 'Tilni tanlash')">
      <button :class="{ active: locale === 'ru' }" :aria-pressed="locale === 'ru'" @click="setLocale('ru')">RU</button>
      <button :class="{ active: locale === 'uz' }" :aria-pressed="locale === 'uz'" @click="setLocale('uz')">UZ</button>
    </div>
    <div class="workspace-status"><span class="workspace-status-dot"></span><span>{{ tr('ЛОКАЛЬНОЕ РАБОЧЕЕ ПРОСТРАНСТВО', 'MAHALLIY ISH MUHITI') }}</span></div>
  </header>
</template>
