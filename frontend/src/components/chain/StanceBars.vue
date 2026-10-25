<template>
  <div class="stance-bars">
    <svg class="plot" :viewBox="`0 0 ${W} ${H}`" preserveAspectRatio="none" role="img" aria-label="Average stance per round">
      <line x1="0" :x2="W" :y1="H / 2" :y2="H / 2" class="zero" />
      <g v-for="(r, i) in rounds" :key="r.round" class="bar" @click="$emit('pick', r.round)">
        <rect :x="i * bw" :width="bw" y="0" :height="H" class="hit" />
        <rect :x="i * bw + gap" :width="Math.max(2, bw - gap * 2)" :y="r.value >= 0 ? H / 2 - r.value * (H / 2 - 3) : H / 2"
              :height="Math.max(1.5, Math.abs(r.value) * (H / 2 - 3))" :class="r.value >= 0.05 ? 'for' : r.value <= -0.05 ? 'against' : 'neutral'" />
        <title>Round {{ r.round }}: {{ r.value > 0 ? '+' : '' }}{{ r.value.toFixed(2) }} · {{ r.n }} decisions · click to focus</title>
      </g>
    </svg>
    <div class="axis">
      <span>R{{ rounds[0]?.round }}</span>
      <span class="key"><i class="sw for"></i>for<i class="sw against"></i>against</span>
      <span>R{{ rounds[rounds.length - 1]?.round }}</span>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

// Average observer stance per round; clicking a bar focuses that round.
const props = defineProps({ rounds: { type: Array, required: true } })
defineEmits(['pick'])
const W = 320
const H = 56
const bw = computed(() => W / Math.max(props.rounds.length, 1))
const gap = computed(() => Math.min(4, bw.value * 0.18))
</script>

<style scoped>
.plot { width: 100%; height: 56px; display: block; }
.zero { stroke: #D7D7D7; stroke-dasharray: 2 3; }
.hit { fill: transparent; cursor: pointer; }
.bar:hover .hit { fill: #F4F4F4; }
.for { fill: #43A047; } .against { fill: #E53935; } .neutral { fill: #A3A3A3; }
.bar rect:not(.hit) { pointer-events: none; }
.axis { display: flex; justify-content: space-between; align-items: center; font-family: 'JetBrains Mono', monospace; font-size: 10px; color: #6B6B6B; margin-top: 4px; }
.key { display: inline-flex; align-items: center; gap: 4px; }
.sw { width: 8px; height: 8px; display: inline-block; }
.sw + .sw { margin-left: 8px; } /* text between the swatches does not count as a sibling */
.sw.for { background: #43A047; }
.sw.against { background: #E53935; }
</style>
