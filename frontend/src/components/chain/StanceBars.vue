<template>
  <div class="stance-bars">
    <svg :viewBox="`0 0 ${W} ${H}`" preserveAspectRatio="none" role="img" aria-label="Average stance per round">
      <line x1="0" :x2="W" :y1="H / 2" :y2="H / 2" class="zero" />
      <g v-for="(r, i) in rounds" :key="r.round" class="bar" @click="$emit('pick', r.round)">
        <rect :x="i * bw" :width="bw" y="0" :height="H" class="hit" />
        <rect :x="i * bw + 3" :width="Math.max(2, bw - 6)" :y="r.value >= 0 ? H / 2 - r.value * (H / 2 - 4) : H / 2"
              :height="Math.max(1.5, Math.abs(r.value) * (H / 2 - 4))" :class="r.value >= 0.05 ? 'for' : r.value <= -0.05 ? 'against' : 'neutral'" />
        <title>Round {{ r.round }}: {{ r.value.toFixed(2) }} across {{ r.n }} decisions (click to focus)</title>
      </g>
    </svg>
    <div class="axis"><span>R{{ rounds[0]?.round }}</span><span>for ↑ · against ↓</span><span>R{{ rounds[rounds.length - 1]?.round }}</span></div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

// Average observer stance per round; clicking a bar focuses that round.
const props = defineProps({ rounds: { type: Array, required: true } })
defineEmits(['pick'])
const W = 320
const H = 70
const bw = computed(() => W / Math.max(props.rounds.length, 1))
</script>

<style scoped>
svg { width: 100%; height: 70px; display: block; }
.zero { stroke: #BBB; stroke-dasharray: 3 3; }
.hit { fill: transparent; cursor: pointer; }
.bar:hover .hit { fill: #FFF3EE; }
.for { fill: #43A047; } .against { fill: #E53935; } .neutral { fill: #9E9E9E; }
.bar rect:not(.hit) { pointer-events: none; }
.axis { display: flex; justify-content: space-between; font-family: 'JetBrains Mono', monospace; font-size: 10px; color: #999; margin-top: 3px; }
</style>
