<template>
  <svg ref="el" class="block-tree" :viewBox="`0 0 ${W} ${H}`" :height="H" role="img" :aria-label="`Merkle tree of ${leaves.length} records`">
    <!-- edges, highlighted where they lie on a path from a highlighted leaf to the root -->
    <g class="edges">
      <line v-for="e in edges" :key="e.key" :x1="e.x1" :y1="e.y1" :x2="e.x2" :y2="e.y2" :class="{ hot: e.hot }" />
    </g>
    <g class="inner">
      <circle v-for="n in inner" :key="n.key" :cx="n.x" :cy="n.y" :r="n.root ? 6 : 2" :class="{ hot: n.hot, root: n.root }" />
    </g>
    <g class="leaves">
      <g v-for="l in placed" :key="l.id" class="leaf" :class="[kindClass(l.kind), { hot: l.hot, dim: dimOthers && !l.hot && l.id !== selectedId }]"
         @click.stop="$emit('select', l.id)">
        <title>{{ leafTitle(l) }}</title>
        <!-- generous hit area: leaves can be a few pixels wide -->
        <rect class="hit" :x="l.left - gap / 2" :y="leafTop - 4" :width="leafSize + gap" :height="leafSize + 8" />
        <rect class="box" :x="l.left" :y="leafTop" :width="leafSize" :height="leafSize" />
      </g>
    </g>
    <!-- selection ring: its own element, drawn from the same coordinates as the leaf, so it is always centred -->
    <rect v-if="selected" class="ring" :x="selected.left - 3" :y="leafTop - 3" :width="leafSize + 6" :height="leafSize + 6" />
  </svg>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

// Compact Merkle tree for one block: leaves are records in leaf order, odd nodes are
// promoted (RFC 6962 shape), the root sits on top. The drawing uses the element's real
// width (1 unit = 1 px), so nothing is scaled and highlights land exactly on their node.
const props = defineProps({
  leaves: { type: Array, required: true },
  isHot: { type: Function, default: () => false },
  dimOthers: Boolean,
  agentName: { type: Function, default: id => `agent ${id}` },
  width: { type: Number, default: 400 }, // used until the element has been measured
  selectedId: { type: String, default: null }
})
defineEmits(['select'])

const el = ref(null)
const measured = ref(0)
let observer = null
onMounted(() => {
  if (!el.value) return
  measured.value = Math.round(el.value.getBoundingClientRect().width)
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(entries => {
      const w = Math.round(entries[0].contentRect.width)
      if (w > 0 && w !== measured.value) measured.value = w
    })
    observer.observe(el.value)
  }
})
onBeforeUnmount(() => observer?.disconnect())

const W = computed(() => Math.max(120, measured.value || props.width))
const levelGap = 14
const levelsCount = computed(() => {
  let n = props.leaves.length
  let levels = 0
  while (n > 1) { n = Math.ceil(n / 2); levels++ }
  return levels
})
// Whole pixels where the leaves fit (crisp leaves and rings); very full blocks squeeze in.
const layout = computed(() => {
  const n = Math.max(props.leaves.length, 1)
  const avail = W.value - 16
  const gap = n > 60 ? 2 : 3
  const size = Math.max(4, Math.min(11, Math.floor(avail / n) - gap))
  if ((size + gap) * n <= avail) return { size, gap, pitch: size + gap }
  const pitch = avail / n
  return { size: Math.max(2, Math.floor(pitch * 0.7)), gap: pitch - Math.max(2, Math.floor(pitch * 0.7)), pitch }
})
const leafSize = computed(() => layout.value.size)
const gap = computed(() => layout.value.gap)
const H = computed(() => Math.max(32, 14 + levelsCount.value * levelGap + leafSize.value + 6))
const leafTop = computed(() => H.value - leafSize.value - 4)
const leafY = computed(() => leafTop.value + leafSize.value / 2)

const placed = computed(() => {
  const n = props.leaves.length
  const { pitch, gap: g } = layout.value
  const start = Math.round((W.value - (n * pitch - g)) / 2)
  return props.leaves.map((l, i) => {
    const left = start + i * pitch
    return { ...l, left, x: left + leafSize.value / 2, hot: props.isHot(l) || l.id === props.selectedId }
  })
})
const selected = computed(() => (props.selectedId ? placed.value.find(l => l.id === props.selectedId) || null : null))

// Build levels bottom-up: each node = { x, y, hot }
const tree = computed(() => {
  const levels = [placed.value.map(l => ({ x: l.x, y: leafTop.value, hot: l.hot }))]
  let depth = 0
  while (levels[levels.length - 1].length > 1) {
    depth++
    const prev = levels[levels.length - 1]
    const next = []
    for (let i = 0; i < prev.length; i += 2) {
      const a = prev[i]
      const b = prev[i + 1]
      next.push({ x: b ? (a.x + b.x) / 2 : a.x, y: leafY.value - depth * levelGap - (depth === levelsCount.value ? 3 : 0), hot: a.hot || (b ? b.hot : false), kids: b ? [a, b] : [a] })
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
  round_manifest: 'k-manifest', command_manifest: 'k-manifest', capture_error: 'k-error', annotation_error: 'k-error'
}[k] || 'k-system')
function leafTitle (l) {
  const who = l.agent_id != null ? props.agentName(l.agent_id) : l.subject != null ? props.agentName(l.subject) : ''
  return [l.kind.replace('_', ' '), who, l.action, l.summary].filter(Boolean).join(' · ')
}
</script>

<style scoped>
.block-tree { width: 100%; display: block; overflow: visible; }
.edges line { stroke: #D7D7D7; stroke-width: 1; }
.edges line.hot { stroke: #D4531F; stroke-width: 1.5; }
.inner circle { fill: #C4C4C4; }
.inner circle.hot { fill: #D4531F; }
.inner circle.root { fill: #161616; stroke: #FFF; stroke-width: 2; }
.inner circle.root.hot { fill: #D4531F; }
.leaf { cursor: pointer; }
.leaf .hit { fill: transparent; }
.leaf .box { stroke: transparent; stroke-width: 1.5; }
.leaf:hover .box { stroke: #161616; }
.leaf.dim .box { opacity: .18; }
.leaf.hot .box { stroke: #161616; }
.ring { fill: none; stroke: #D4531F; stroke-width: 2; pointer-events: none; }
/* leaf kinds (the legend in FullChain uses the same colours) */
.k-decision .box { fill: #161616; }
.k-outcome .box { fill: #C4C4C4; }
.k-annotation .box { fill: #8B6FCB; }
.k-manifest .box { fill: #3D6FB6; }
.k-error .box { fill: #B42318; }
.k-system .box { fill: #9BB3CC; }
.leaf.hot.k-decision .box { fill: #D4531F; stroke: #D4531F; }
</style>
