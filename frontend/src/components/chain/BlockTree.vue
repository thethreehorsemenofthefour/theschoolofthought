<template>
  <svg class="block-tree" :viewBox="`0 0 ${W} ${H}`" :height="H" preserveAspectRatio="xMidYMid meet" role="img"
       :aria-label="`Merkle tree of ${leaves.length} records`">
    <!-- edges, highlighted where they lie on a path from a highlighted leaf to the root -->
    <g class="edges">
      <line v-for="e in edges" :key="e.key" :x1="e.x1" :y1="e.y1" :x2="e.x2" :y2="e.y2" :class="{ hot: e.hot }" />
    </g>
    <g class="inner">
      <circle v-for="n in inner" :key="n.key" :cx="n.x" :cy="n.y" :r="n.root ? 7 : 2.5" :class="{ hot: n.hot, root: n.root }" />
    </g>
    <g class="leaves">
      <rect v-for="(l, i) in placed" :key="l.id" :x="l.x - leafSize / 2" :y="leafY - leafSize / 2" :width="leafSize" :height="leafSize"
            :class="[kindClass(l.kind), { hot: l.hot, dim: dimOthers && !l.hot && l.id !== selectedId, sel: l.id === selectedId }]" @click.stop="$emit('select', l.id)">
        <title>{{ leafTitle(l) }}</title>
      </rect>
    </g>
  </svg>
</template>

<script setup>
import { computed } from 'vue'

// Compact Merkle tree for one block: leaves are records in leaf order, odd nodes are
// promoted (RFC 6962 shape), the root sits on top.
const props = defineProps({
  leaves: { type: Array, required: true },
  isHot: { type: Function, default: () => false },
  dimOthers: Boolean,
  agentName: { type: Function, default: id => `agent ${id}` },
  width: { type: Number, default: 640 },
  selectedId: { type: String, default: null }
})
defineEmits(['select'])

const W = computed(() => props.width)
const levelGap = 15
const levelsCount = computed(() => {
  let n = props.leaves.length
  let levels = 0
  while (n > 1) { n = Math.ceil(n / 2); levels++ }
  return levels
})
const H = computed(() => Math.max(36, 16 + levelsCount.value * levelGap + 12))
const leafSize = computed(() => Math.max(5, Math.min(12, (W.value - 20) / Math.max(props.leaves.length, 1) - 2)))
const leafY = computed(() => H.value - leafSize.value / 2 - 2)

const placed = computed(() => {
  const n = props.leaves.length
  const span = Math.min(W.value - 20, n * (leafSize.value + 4))
  const start = (W.value - span) / 2 + (leafSize.value + 4) / 2
  return props.leaves.map((l, i) => ({ ...l, x: start + i * (leafSize.value + 4), hot: props.isHot(l) }))
})

// Build levels bottom-up: each node = { x, y, hot }
const tree = computed(() => {
  const levels = [placed.value.map(l => ({ x: l.x, y: leafY.value, hot: l.hot }))]
  let depth = 0
  while (levels[levels.length - 1].length > 1) {
    depth++
    const prev = levels[levels.length - 1]
    const next = []
    for (let i = 0; i < prev.length; i += 2) {
      const a = prev[i]
      const b = prev[i + 1]
      next.push({ x: b ? (a.x + b.x) / 2 : a.x, y: leafY.value - depth * levelGap - (depth === levelsCount.value ? 4 : 0), hot: a.hot || (b ? b.hot : false), kids: b ? [a, b] : [a] })
    }
    levels.push(next)
  }
  return levels
})
const edges = computed(() => {
  const out = []
  tree.value.forEach((level, li) => {
    if (li === 0) return
    level.forEach((node, ni) => node.kids.forEach((kid, ki) => out.push({
      key: `${li}-${ni}-${ki}`, x1: node.x, y1: node.y, x2: kid.x, y2: kid.y, hot: kid.hot
    })))
  })
  return out
})
const inner = computed(() => {
  const out = []
  tree.value.forEach((level, li) => {
    if (li === 0) return
    level.forEach((node, ni) => out.push({ key: `${li}-${ni}`, x: node.x, y: node.y, hot: node.hot, root: li === tree.value.length - 1 }))
  })
  return out
})

const kindClass = k => ({
  decision: 'k-decision', outcome: 'k-outcome', outcome_unknown: 'k-outcome', annotation: 'k-annotation',
  round_manifest: 'k-manifest', capture_error: 'k-error', annotation_error: 'k-error'
}[k] || 'k-system')
function leafTitle (l) {
  const who = l.agent_id != null ? props.agentName(l.agent_id) : l.subject != null ? props.agentName(l.subject) : ''
  return [l.kind.replace('_', ' '), who, l.action, l.summary].filter(Boolean).join(' · ')
}
</script>

<style scoped>
.block-tree { width: 100%; display: block; }
.edges line { stroke: #CFCFCF; stroke-width: 1; }
.edges line.hot { stroke: #FF5722; stroke-width: 2; }
.inner circle { fill: #BDBDBD; }
.inner circle.hot { fill: #FF5722; }
.inner circle.root { fill: #000; stroke: #FFF; stroke-width: 2; }
.inner circle.root.hot { fill: #FF5722; stroke: #000; }
.leaves rect { cursor: pointer; stroke: #FFF; stroke-width: 1; transition: transform .1s ease; transform-box: fill-box; transform-origin: center; }
.leaves rect:hover { transform: scale(1.5); stroke: #000; }
.leaves rect.dim { opacity: .18; }
.leaves rect.hot { stroke: #000; stroke-width: 2; }
.leaves rect.sel { stroke: #FF5722; stroke-width: 3; transform: scale(1.6); }
.k-decision { fill: #000; }
.k-outcome { fill: #9E9E9E; }
.k-annotation { fill: #FF5722; }
.k-manifest { fill: #43A047; }
.k-error { fill: #E53935; }
.k-system { fill: #1E88E5; }
.leaves rect.hot.k-decision { fill: #FF5722; }
@media (prefers-reduced-motion: reduce) { .leaves rect { transition: none; } }
</style>
