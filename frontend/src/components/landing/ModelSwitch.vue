<template>
  <div
    v-if="models"
    ref="root"
    class="switch"
    :class="[look, { switching }]"
    role="radiogroup"
    aria-label="Models"
    @keydown="onKey"
  >
    <span v-if="look === 'pill'" class="ink" :style="inkStyle" aria-hidden="true"></span>
    <button
      v-for="p in models.profiles"
      :key="p.id"
      :ref="el => { if (el) buttons[p.id] = el }"
      type="button"
      role="radio"
      class="opt"
      :class="{ on: current === p.id, pending: pending === p.id }"
      :aria-checked="current === p.id"
      :tabindex="current === p.id ? 0 : -1"
      :disabled="!p.available"
      :title="p.available ? p.description : `${p.label} are not configured on this server`"
      @click="choose(p.id)"
    >{{ p.label }}</button>
  </div>
  <span v-else class="ghost" :class="look" aria-hidden="true"></span>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps({ models: Object, switching: Boolean, look: { type: String, default: 'pill' } })
const emit = defineEmits(['choose'])

const root = ref(null)
const buttons = {}
const pending = ref('') // the option just clicked, shown as chosen while the server answers
const inkStyle = ref({ opacity: 0 })
const current = computed(() => pending.value || props.models?.active)

function place () {
  const btn = buttons[current.value]
  if (!btn || !root.value) {
    inkStyle.value = { opacity: 0 }
    return
  }
  inkStyle.value = { opacity: 1, width: `${btn.offsetWidth}px`, transform: `translateX(${btn.offsetLeft - 3}px)` }
}
function choose (id) {
  if (props.switching || props.models?.active === id) return
  pending.value = id
  emit('choose', id)
}
function onKey (e) {
  if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key)) return
  const open = (props.models?.profiles || []).filter(p => p.available)
  if (open.length < 2) return
  const i = open.findIndex(p => p.id === current.value)
  const next = open[(i + (e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 1) + open.length) % open.length]
  e.preventDefault()
  buttons[next.id]?.focus()
  choose(next.id)
}

watch(() => props.models?.active, () => { pending.value = '' })
watch(() => props.switching, v => { if (!v) pending.value = '' })
watch([current, () => props.models], () => nextTick(place), { deep: true })
onMounted(() => {
  nextTick(place)
  if (document.fonts?.ready) document.fonts.ready.then(place)
  window.addEventListener('resize', place)
})
onBeforeUnmount(() => window.removeEventListener('resize', place))
</script>

<style scoped>
.switch { display: inline-flex; align-items: center; }
.opt {
  border: 0; background: none; cursor: pointer;
  font: 500 13px/1 var(--sans); color: var(--muted); white-space: nowrap;
  transition: color 0.2s, transform 0.15s var(--ease);
}
.opt:hover:not(:disabled):not(.on) { color: var(--ink-2); }
.opt:active:not(:disabled) { transform: scale(0.96); }
.opt:disabled:not(.on) { cursor: not-allowed; opacity: 0.45; }

/* pill: a segmented control; the white ink slides under the chosen option */
.pill { position: relative; padding: 3px; gap: 2px; background: var(--wash); border-radius: 10px; }
.ink {
  position: absolute; top: 3px; bottom: 3px; left: 3px; border-radius: 7px;
  background: var(--surface); box-shadow: 0 1px 2px rgba(22, 22, 22, 0.12), 0 0 0 1px rgba(22, 22, 22, 0.04);
  transition: transform 0.45s var(--ease), width 0.45s var(--ease), opacity 0.2s;
}
.pill.switching .ink { animation: ink-wait 0.9s ease-in-out infinite; }
@keyframes ink-wait { 50% { opacity: 0.55; } }
.pill .opt { position: relative; z-index: 1; padding: 7px 12px; border-radius: 7px; }
.pill .opt:hover:not(:disabled):not(.on) { background: rgba(22, 22, 22, 0.04); }
.pill .opt.on { color: var(--ink); }
.pill .opt.pending { color: var(--ink-2); }

/* text: words, the active one underlined */
.text { gap: 18px; }
.text .opt { padding: 0; font-size: 15px; }
.text .opt.on { color: var(--ink); text-decoration: underline; text-decoration-thickness: 1.5px; text-underline-offset: 6px; }

/* line: mono words, a dot marks the active one */
.line { gap: 16px; }
.line .opt { padding: 0; font: 500 12px/1 var(--mono); letter-spacing: 0.05em; text-transform: uppercase; display: inline-flex; align-items: center; gap: 7px; }
.line .opt::before { content: ''; width: 6px; height: 6px; border-radius: 50%; border: 1px solid var(--line-2); transition: background 0.2s, border-color 0.2s; }
.line .opt.on { color: var(--ink); }
.line .opt.on::before { background: var(--accent); border-color: var(--accent); }

.ghost { display: inline-block; width: 176px; height: 32px; border-radius: 10px; background: var(--wash); }
.ghost.text, .ghost.line { height: 16px; border-radius: 4px; }
</style>
