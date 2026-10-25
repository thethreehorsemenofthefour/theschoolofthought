<template>
  <span class="stance" :class="[{ compact }, tone]" :title="`Stance ${fmt} (${word}) on the question, from the observer model`">
    <span class="track"><span class="mid"></span><span class="mark" :style="{ left: `${pos}%` }"></span></span>
    <span class="num">{{ fmt }}</span>
    <span v-if="!compact" class="word">{{ word }}</span>
  </span>
</template>

<script setup>
import { computed } from 'vue'
import { stanceLabel } from '../../composables/auditTrail'

// -1 (against the question) … +1 (for it), as tagged by the observer model.
const props = defineProps({ value: { type: Number, default: null }, compact: Boolean })
const v = computed(() => typeof props.value === 'number' ? Math.max(-1, Math.min(1, props.value)) : 0)
const pos = computed(() => (v.value + 1) * 50)
const fmt = computed(() => typeof props.value === 'number' ? `${v.value > 0 ? '+' : ''}${v.value.toFixed(1)}` : '—')
const word = computed(() => stanceLabel(props.value) || 'untagged')
const tone = computed(() => stanceLabel(props.value) || 'none')
</script>

<style scoped>
.stance { display: inline-flex; align-items: center; gap: 6px; font-family: 'JetBrains Mono', monospace; font-size: 11px; flex: none; }
.track { position: relative; width: 120px; height: 6px; background: linear-gradient(90deg, #E53935 0%, #EEE 50%, #43A047 100%); }
.compact .track { width: 44px; height: 4px; }
.mid { position: absolute; left: 50%; top: -2px; bottom: -2px; width: 1px; background: #A3A3A3; }
.mark { position: absolute; top: 50%; width: 10px; height: 10px; background: #161616; border: 2px solid #FFF; transform: translate(-50%, -50%); box-shadow: 0 0 0 1px #161616; }
.compact .mark { width: 7px; height: 7px; border-width: 1px; }
.num { font-weight: 700; min-width: 30px; color: #161616; }
.compact .num { min-width: 26px; font-size: 10px; }
.for .num { color: #2E7D32; }
.against .num { color: #C62828; }
.word { color: #6B6B6B; }
</style>
