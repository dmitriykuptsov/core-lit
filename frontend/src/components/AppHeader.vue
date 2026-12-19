<script setup>
defineProps({ activeView: { type: String, required: true } })
const emit = defineEmits(['navigate', 'new-analysis'])
</script>

<template>
  <header class="topbar">
    <a class="brand" href="#" aria-label="CoreLit home"><span class="brand-mark">C</span> corelit</a>
    <nav class="top-nav" aria-label="Main navigation">
      <button :class="{ selected: activeView === 'library' }" @click="emit('navigate', 'library')">Classified cores</button>
      <button :class="{ selected: activeView === 'new' }" @click="emit('new-analysis')">New analysis <span>＋</span></button>
    </nav>
    <div class="topbar-right"><span class="status-dot"></span> Workspace <span class="avatar">G</span></div>
  </header>
</template>
