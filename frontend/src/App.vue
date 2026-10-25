<template>
  <router-view />
  <!-- Solana audit inspector, docked on the right; it follows whatever is focused -->
  <Inspector />
</template>

<script setup>
// Pages are managed by Vue Router
import { watch } from 'vue'
import { useRoute } from 'vue-router'
import Inspector from './components/chain/Inspector.vue'
import { closeInspector, inspector } from './composables/auditTrail'

const route = useRoute()

// Dock the inspector: the page beside it narrows instead of being covered, and the
// graph re-measures itself after the panel slides in or out.
watch(() => [inspector.open, inspector.wide], ([open, wide]) => {
  document.body.classList.toggle('inspector-docked', open)
  document.body.style.setProperty('--inspector-width', wide ? '760px' : '460px')
  setTimeout(() => window.dispatchEvent(new Event('resize')), 260)
}, { immediate: true })

// A different page means a different context.
watch(() => route.path, () => closeInspector())
</script>

<style>
/* Global style reset */
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

#app {
  font-family: 'JetBrains Mono', 'Space Grotesk', monospace;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  color: #000000;
  background-color: #ffffff;
}

/* Docked inspector: everything under the header makes room for it */
.main-view > :not(.app-header) { transition: margin-right .2s ease; }
body.inspector-docked .main-view > :not(.app-header) { margin-right: var(--inspector-width, 460px); }
@media (max-width: 900px) { body.inspector-docked .main-view > :not(.app-header) { margin-right: 0; } }
@media (prefers-reduced-motion: reduce) { .main-view > :not(.app-header) { transition: none; } }

/* Scrollbar style */
::-webkit-scrollbar {
  width: 8px;
  height: 8px;
}

::-webkit-scrollbar-track {
  background: #f1f1f1;
}

::-webkit-scrollbar-thumb {
  background: #000000;
}

::-webkit-scrollbar-thumb:hover {
  background: #333333;
}

/* Global button style */
button {
  font-family: inherit;
}
</style>
