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
// graph re-measures itself after the panel slides in or out. The panel's width is
// dragged in Inspector.vue, which keeps --inspector-width on <body> up to date.
watch(() => inspector.open, open => {
  document.body.classList.toggle('inspector-docked', open)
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
/* while its edge is dragged the page follows the pointer directly */
body.inspector-resizing .main-view > :not(.app-header) { transition: none; }
body.inspector-resizing, body.inspector-resizing * { cursor: col-resize !important; user-select: none; }
@media (max-width: 900px) { body.inspector-docked .main-view > :not(.app-header) { margin-right: 0; } }
@media (prefers-reduced-motion: reduce) { .main-view > :not(.app-header) { transition: none; } }

/* Draggable divider between the graph and the workbench (composables/splitPane.js) */
.split-handle {
  position: absolute; top: 0; bottom: 0; width: 14px; transform: translateX(-50%); z-index: 30;
  cursor: col-resize; display: flex; align-items: center; justify-content: center; touch-action: none;
}
.split-handle::before { content: ''; position: absolute; top: 0; bottom: 0; left: 50%; width: 1px; background: transparent; transition: background 0.2s; }
.split-handle .grip { position: relative; width: 6px; height: 44px; border-radius: 4px; background: #FFFFFF; border: 1px solid #D7D7D7; box-shadow: 0 2px 6px rgba(22, 22, 22, 0.08); transition: border-color 0.2s, background 0.2s; }
.split-handle:hover::before, .split-handle:focus-visible::before, .content-area.dragging .split-handle::before { background: #D4531F; }
.split-handle:hover .grip, .split-handle:focus-visible .grip, .content-area.dragging .split-handle .grip { border-color: #D4531F; background: #FBEEE7; }
.split-handle:focus-visible { outline: none; }
.content-area.dragging, .content-area.dragging * { user-select: none; cursor: col-resize; }
.content-area.dragging .panel-wrapper { transition: none !important; }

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
