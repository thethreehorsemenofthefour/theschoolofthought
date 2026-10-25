<template>
  <div class="attach" :class="look">
    <input ref="input" type="file" multiple accept=".pdf,.md,.txt" hidden @change="onChange" />
    <button
      type="button"
      class="pick"
      :class="{ has: files.length }"
      :aria-label="files.length ? `${files.length} files attached, add more` : 'Attach files'"
      title="Attach PDF, Markdown or text files"
      @click="input?.click()"
    >
      <PhPaperclip :size="16" />
      <span v-if="label" class="pick-label">{{ label }}</span>
      <span v-if="files.length" class="n">{{ files.length }}</span>
    </button>
    <ul v-if="files.length" class="chips">
      <li v-for="(f, i) in files" :key="f.name + f.size" class="chip">
        <span class="name">{{ f.name }}</span>
        <button type="button" class="x" :aria-label="`Remove ${f.name}`" @click="$emit('remove', i)"><PhX :size="12" /></button>
      </li>
    </ul>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { PhPaperclip, PhX } from '@phosphor-icons/vue'

defineProps({ files: { type: Array, default: () => [] }, label: String, look: { type: String, default: 'icon' } })
const emit = defineEmits(['add', 'remove'])
const input = ref(null)
function onChange (e) {
  emit('add', e.target.files)
  e.target.value = ''
}
</script>

<style scoped>
/* contents: the clip sits in the parent's row, the chips drop to a row of their own */
.attach { display: contents; }
.pick {
  display: inline-flex; align-items: center; gap: 6px;
  height: 32px; padding: 0 8px; border: 0; border-radius: 8px; background: none; cursor: pointer;
  font: 500 13px/1 var(--sans); color: var(--muted);
  transition: color 0.2s, background 0.2s;
}
.pick:hover, .pick.has { color: var(--ink); }
.icon .pick:hover { background: var(--wash); }
.n { font: 500 11px/1 var(--mono); color: var(--bg); background: var(--ink); border-radius: 999px; padding: 3px 6px; }
.chips { list-style: none; display: flex; flex-wrap: wrap; gap: 6px; flex-basis: 100%; order: 9; }
.chip {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 3px 4px 3px 10px; border: 1px solid var(--line-2); border-radius: 999px; background: var(--surface);
  font: 400 12px/1.2 var(--mono); color: var(--ink-2); max-width: 260px;
}
.name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.x { display: inline-flex; border: 0; background: none; padding: 3px; border-radius: 50%; cursor: pointer; color: var(--muted); }
.x:hover { color: var(--ink); background: var(--wash); }

/* text: a plain word with the clip, no button box */
.text .pick { padding: 0; height: auto; font-size: 15px; }
.text .pick:hover { text-decoration: underline; text-underline-offset: 6px; text-decoration-thickness: 1.5px; }

/* line: mono, matches the model switch */
.line .pick { padding: 0; height: auto; font: 500 12px/1 var(--mono); letter-spacing: 0.05em; text-transform: uppercase; }
.line .chip { border-radius: 4px; }
</style>
