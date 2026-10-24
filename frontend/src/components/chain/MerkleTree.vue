<template>
  <div class="tree-scroll">
    <svg :width="width" :height="height" :viewBox="`0 0 ${width} ${height}`" role="img"
         aria-label="Merkle tree of the records in this block">
      <!-- edges -->
      <g class="edges">
        <line v-for="edge in edges" :key="edge.key" :x1="edge.x1" :y1="edge.y1" :x2="edge.x2" :y2="edge.y2"
              :class="{ onpath: edge.onPath }" />
      </g>
      <!-- inner nodes and root -->
      <g v-for="node in innerNodes" :key="node.key" class="inner"
         :class="{ onpath: node.onPath, sibling: node.sibling, root: node.isRoot }">
        <circle :cx="node.x" :cy="node.y" :r="node.isRoot ? 11 : 6" />
        <title>{{ node.hash }}</title>
      </g>
      <text v-if="rootNode" class="root-label" :x="rootNode.x" :y="rootNode.y - 18" text-anchor="middle">
        root {{ short(rootNode.hash) }}
      </text>
      <!-- leaves -->
      <g v-for="leaf in leaves" :key="leaf.key" class="leaf" :class="{ onpath: leaf.onPath, sibling: leaf.sibling }"
         @click="$emit('select', leaf.eventId)">
        <rect :x="leaf.x - leafSize / 2" :y="leaf.y - leafSize / 2" :width="leafSize" :height="leafSize"
              :fill="kindColor(leaf.kind)" />
        <title>{{ leaf.kind }} · {{ leaf.label }}&#10;{{ leaf.eventId }}</title>
      </g>
    </svg>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  tree: { type: Array, required: true }, // levels of hex hashes, leaves first, root last
  records: { type: Array, required: true }, // leaf records, in leaf order
  selectedId: { type: String, default: null }
})
defineEmits(['select'])

const leafSize = 12
const gap = 20
const rowHeight = 46
const pad = 28

const levelsCount = computed(() => props.tree.length)
const width = computed(() => Math.max(560, props.tree[0].length * gap + pad * 2))
const height = computed(() => (levelsCount.value - 1) * rowHeight + pad * 2 + 18)

// x for every node: leaves evenly spaced; a parent sits above its children.
const positions = computed(() => {
  const xs = [props.tree[0].map((_, i) => pad + i * gap + (width.value - pad * 2 - (props.tree[0].length - 1) * gap) / 2)]
  for (let level = 1; level < levelsCount.value; level++) {
    const below = xs[level - 1]
    xs.push(props.tree[level].map((_, i) => {
      const left = below[2 * i]
      const right = below[2 * i + 1]
      return right === undefined ? left : (left + right) / 2
    }))
  }
  return xs
})
const yFor = level => pad + 18 + (levelsCount.value - 1 - level) * rowHeight

const selectedIndex = computed(() => props.records.findIndex(r => r.event_id === props.selectedId))
const onPath = (level, index) => selectedIndex.value >= 0 && index === (selectedIndex.value >> level)
const isSibling = (level, index) => {
  if (selectedIndex.value < 0 || level === levelsCount.value - 1) return false
  return index === ((selectedIndex.value >> level) ^ 1)
}

const leaves = computed(() => props.tree[0].map((hash, i) => {
  const record = props.records[i] || {}
  return {
    key: hash, eventId: record.event_id, kind: record.kind, label: labelFor(record),
    x: positions.value[0][i], y: yFor(0), onPath: onPath(0, i), sibling: isSibling(0, i)
  }
}))

const innerNodes = computed(() => {
  const nodes = []
  for (let level = 1; level < levelsCount.value; level++) {
    props.tree[level].forEach((hash, i) => nodes.push({
      key: `${level}-${i}`, hash, x: positions.value[level][i], y: yFor(level),
      onPath: onPath(level, i), sibling: isSibling(level, i), isRoot: level === levelsCount.value - 1
    }))
  }
  return nodes
})
const rootNode = computed(() => innerNodes.value.find(n => n.isRoot) || null)

const edges = computed(() => {
  const list = []
  for (let level = 1; level < levelsCount.value; level++) {
    props.tree[level].forEach((_, i) => {
      for (const child of [2 * i, 2 * i + 1]) {
        if (child >= props.tree[level - 1].length) continue
        list.push({
          key: `${level}-${i}-${child}`,
          x1: positions.value[level][i], y1: yFor(level),
          x2: positions.value[level - 1][child], y2: yFor(level - 1),
          onPath: onPath(level, i) && onPath(level - 1, child)
        })
      }
    })
  }
  return list
})

function labelFor (record) {
  return record.decision_summary || record.text || (record.main_points || [])[0] || record.action || ''
}
const short = hash => (hash ? `${hash.slice(0, 6)}…${hash.slice(-4)}` : '')
function kindColor (kind) {
  return {
    decision: '#000000', outcome: '#9E9E9E', annotation: '#FF5722', round_manifest: '#4CAF50',
    command_manifest: '#4CAF50', run_manifest: '#4CAF50', capture_error: '#F44336', annotation_error: '#F44336'
  }[kind] || '#2196F3'
}
</script>

<style scoped>
.tree-scroll { overflow-x: auto; border: 1px solid #E0E0E0; background: #FAFAFA; }
svg { display: block; }
.edges line { stroke: #CFCFCF; stroke-width: 1.2; }
.edges line.onpath { stroke: #FF5722; stroke-width: 2.4; }
.inner circle { fill: #FFF; stroke: #000; stroke-width: 1.2; }
.inner.root circle { fill: #000; }
.inner.onpath circle { fill: #FF5722; stroke: #FF5722; }
.inner.sibling circle { stroke: #FF5722; stroke-dasharray: 2 2; stroke-width: 2; }
.root-label { font-family: 'JetBrains Mono', monospace; font-size: 11px; fill: #000; }
.leaf { cursor: pointer; }
.leaf rect { stroke: #FFF; stroke-width: 1; }
.leaf:hover rect { stroke: #000; stroke-width: 2; }
.leaf.onpath rect { stroke: #FF5722; stroke-width: 3; }
.leaf.sibling rect { stroke: #FF5722; stroke-width: 2; stroke-dasharray: 2 2; }
</style>
