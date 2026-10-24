<template>
  <div class="graph-wrap">
    <div v-if="!graph.nodes.length" class="empty">No decisions recorded yet.</div>
    <div v-else class="graph-scroll">
      <svg :width="width" :height="height" role="img" aria-label="Thought graph: one lane per agent, one column per round">
        <defs>
          <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 0 L 10 5 L 0 10 z" fill="#000" />
          </marker>
        </defs>
        <!-- round columns -->
        <g v-for="(round, i) in rounds" :key="`r${round}`">
          <rect :x="columnX(i) - columnWidth / 2" :y="0" :width="columnWidth" :height="height"
                :class="i % 2 ? 'col odd' : 'col'" />
          <text class="col-label" :x="columnX(i)" y="16" text-anchor="middle">R{{ round }}</text>
        </g>
        <!-- agent lanes -->
        <g v-for="(agent, i) in agents" :key="`a${agent.id}`">
          <line class="lane" :x1="laneLabelWidth" :x2="width - 10" :y1="laneY(i)" :y2="laneY(i)" />
          <text class="lane-label" :x="laneLabelWidth - 10" :y="laneY(i) + 4" text-anchor="end">{{ agent.name }}</text>
        </g>
        <!-- edges -->
        <path v-for="edge in drawnEdges" :key="edge.key" :d="edge.d" :class="['edge', edge.type === 'previous' ? 'prev' : 'react']"
              :marker-end="edge.type === 'previous' ? null : 'url(#arrow)'" />
        <!-- nodes -->
        <g v-for="node in placed" :key="node.id" class="node" :class="{ selected: node.id === selectedId }"
           @click="$emit('select', node.id)">
          <circle :cx="node.x" :cy="node.y" r="8" :fill="stanceColor(node.stance)" />
          <title>{{ node.agent }} · R{{ node.round }} · {{ node.action }}&#10;{{ node.summary }}&#10;stance {{ node.stance ?? 'n/a' }}{{ node.assumptions.length ? ' · ' + node.assumptions.join(', ') : '' }}</title>
        </g>
      </svg>
    </div>
    <div class="legend">
      <span><i class="sw" style="background:#F44336"></i>against entering</span>
      <span><i class="sw" style="background:#BDBDBD"></i>neutral / untagged</span>
      <span><i class="sw" style="background:#4CAF50"></i>for entering</span>
      <span><i class="ln dashed"></i>same agent's previous decision</span>
      <span><i class="ln"></i>reacted to (reply, quote, like, repost)</span>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  graph: { type: Object, required: true },
  selectedId: { type: String, default: null }
})
defineEmits(['select'])

const laneLabelWidth = 190
const laneHeight = 42
const columnWidth = 120

const agents = computed(() => {
  const seen = new Map()
  for (const node of props.graph.nodes) {
    if (!seen.has(node.agent_id)) seen.set(node.agent_id, { id: node.agent_id, name: node.agent })
  }
  return [...seen.values()].sort((a, b) => (a.id ?? 0) - (b.id ?? 0))
})
const rounds = computed(() => [...new Set(props.graph.nodes.map(n => n.round))].sort((a, b) => a - b))
const width = computed(() => laneLabelWidth + rounds.value.length * columnWidth + 30)
const height = computed(() => 30 + agents.value.length * laneHeight + 10)
const columnX = i => laneLabelWidth + columnWidth / 2 + i * columnWidth
const laneY = i => 30 + laneHeight / 2 + i * laneHeight

const placed = computed(() => {
  const laneIndex = new Map(agents.value.map((a, i) => [a.id, i]))
  const roundIndex = new Map(rounds.value.map((r, i) => [r, i]))
  const slots = new Map()
  return props.graph.nodes.map(node => {
    const key = `${node.agent_id}:${node.round}`
    const slot = slots.get(key) || 0
    slots.set(key, slot + 1)
    return { ...node, x: columnX(roundIndex.get(node.round)) - 30 + slot * 22, y: laneY(laneIndex.get(node.agent_id)) }
  })
})

const drawnEdges = computed(() => {
  const at = new Map(placed.value.map(n => [n.id, n]))
  return props.graph.edges.map((edge, i) => {
    const a = at.get(edge.source)
    const b = at.get(edge.target)
    if (!a || !b) return null
    const mid = (a.x + b.x) / 2
    return { key: `${i}-${edge.source}`, type: edge.type, d: `M ${a.x} ${a.y} C ${mid} ${a.y}, ${mid} ${b.y}, ${b.x - 9} ${b.y}` }
  }).filter(Boolean)
})

function stanceColor (stance) {
  if (stance === null || stance === undefined) return '#BDBDBD'
  const t = Math.min(1, Math.abs(stance))
  const mix = (from, to) => Math.round(from + (to - from) * t)
  const [r, g, b] = stance < 0 ? [244, 67, 54] : [76, 175, 80]
  return `rgb(${mix(189, r)}, ${mix(189, g)}, ${mix(189, b)})`
}
</script>

<style scoped>
.graph-scroll { overflow: auto; border: 1px solid #E0E0E0; background: #FFF; max-height: 560px; }
svg { display: block; font-family: 'JetBrains Mono', monospace; }
.col { fill: #FFF; }
.col.odd { fill: #FAFAFA; }
.col-label { font-size: 11px; fill: #999; }
.lane { stroke: #EEE; }
.lane-label { font-size: 11px; fill: #333; }
.edge { fill: none; }
.edge.prev { stroke: #BDBDBD; stroke-dasharray: 3 3; }
.edge.react { stroke: #000; stroke-width: 1.2; opacity: 0.55; }
.node { cursor: pointer; }
.node circle { stroke: #000; stroke-width: 1.2; }
.node:hover circle { stroke-width: 2.5; }
.node.selected circle { stroke: #FF5722; stroke-width: 3.5; }
.empty { padding: 40px; text-align: center; color: #999; border: 1px dashed #CCC; }
.legend { display: flex; flex-wrap: wrap; gap: 16px; margin-top: 10px; font-size: 11px; color: #666; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.sw { width: 10px; height: 10px; border-radius: 50%; border: 1px solid #000; display: inline-block; }
.ln { width: 22px; border-top: 1.5px solid #000; display: inline-block; opacity: .6; }
.ln.dashed { border-top: 1.5px dashed #BDBDBD; opacity: 1; }
</style>
