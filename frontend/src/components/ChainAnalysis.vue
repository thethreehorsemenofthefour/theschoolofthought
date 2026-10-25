<template>
  <section class="analysis" aria-label="Chain analysis">
    <!-- Decision movement: mean stance per round and how many agents changed position -->
    <div class="panel">
      <div class="panel-head">
        <h3>Decision movement</h3>
        <span v-if="movement" class="meta">{{ movement.rows.length }} rounds · {{ movement.changed }} position changes · {{ movement.refused }} refused actions</span>
      </div>
      <svg v-if="movement" class="move" :viewBox="`0 0 ${W} 150`" role="img" aria-label="Mean stance per round; numbers are agents who changed position">
        <line x1="0" :x2="W" y1="66" y2="66" class="zero" />
        <g v-for="(r, i) in movement.rows" :key="r.round">
          <title>R{{ r.round }} · mean {{ fmt(r.mean) }} · {{ r.n }} decisions · {{ r.moved }} changed position</title>
          <rect :x="moveX(i) - moveW / 2" :y="r.mean >= 0 ? 66 - r.mean * 56 : 66" :width="moveW" :height="Math.max(1.5, Math.abs(r.mean) * 56)" :fill="stanceFill(r.mean)" rx="2" />
          <text v-if="r.moved" :x="moveX(i)" y="134" text-anchor="middle" class="moved-n">{{ r.moved }}</text>
          <text :x="moveX(i)" y="147" text-anchor="middle" class="rlabel">R{{ r.round }}</text>
        </g>
      </svg>
      <p v-else-if="loaded" class="empty">No annotated decisions yet.</p>
      <div v-else class="skeleton" style="height: 120px"></div>
    </div>
    <!-- Propagation: BFS over who reacted to which decision -->
    <div class="panel">
      <div class="panel-head">
        <h3>Propagation</h3>
        <span v-if="path" class="meta">depth {{ path.levels.length - 1 }} · reach {{ path.count - 1 }}</span>
      </div>
      <div v-if="roots.length" class="chips" role="tablist" aria-label="Root decisions">
        <button v-for="r in roots" :key="r.id" type="button" role="tab" class="chip" :class="{ on: rootId === r.id }"
                :aria-selected="rootId === r.id" @click="rootId = r.id">
          {{ agentName(r.id) }}<span class="chip-n">{{ r.reach }}</span>
        </button>
      </div>
      <svg v-if="path" class="flow" :viewBox="`0 0 ${W} ${flow.h}`" role="img" :aria-label="`Propagation from ${agentName(rootId)}`">
        <path v-for="(e, i) in flow.edges" :key="i" :d="e.d" class="flow-edge" />
        <g v-for="n in flow.nodes" :key="n.id" class="flow-node" :class="{ root: n.depth === 0 }">
          <title>{{ nodeTitle(n.id) }}</title>
          <circle :cx="n.x" :cy="n.y" :r="n.depth === 0 ? 15 : 12" :fill="stanceFill(decision(n.id)?.annotation?.stance)" />
          <text :x="n.x" :y="n.y + 4" text-anchor="middle">{{ initials(agentName(n.id)) }}</text>
        </g>
        <text v-for="(lv, d) in path.levels" :key="`l${d}`" :x="flow.colX(d)" :y="flow.h - 6" text-anchor="middle" class="depth-label">{{ d === 0 ? 'root' : `hop ${d}` }}</text>
      </svg>
      <p v-else-if="loaded" class="empty">No reactions on this run yet.</p>
      <div v-else class="skeleton" style="height: 180px"></div>
    </div>

    <!-- QuickSearch: instant lookup over graph nodes and facts -->
    <div class="panel">
      <div class="panel-head">
        <h3>QuickSearch</h3>
        <span v-if="graph" class="meta">{{ graph.nodes.length }} nodes · {{ graph.edges.length }} facts</span>
      </div>
      <label class="search">
        <PhMagnifyingGlass :size="16" />
        <input v-model="query" type="search" placeholder="Search entities and facts" aria-label="Search entities and facts" />
      </label>
      <ul v-if="query.trim() && hits.length" class="hits">
        <li v-for="h in hits" :key="h.key" class="hit" :class="h.kind">
          <span class="hit-kind">{{ h.kind === 'node' ? h.label : h.type }}</span>
          <span class="hit-main">
            <span class="hit-title" v-html="mark(h.title)"></span>
            <span v-if="h.text" class="hit-text" v-html="mark(h.text)"></span>
          </span>
        </li>
      </ul>
      <p v-else-if="query.trim()" class="empty">No match.</p>
    </div>

    <!-- Graph neural network: 2-layer graph convolution over the influence graph -->
    <div class="panel">
      <div class="panel-head">
        <h3>Graph neural network</h3>
        <span class="meta">2-layer GCN · PageRank</span>
      </div>
      <div v-if="gnn" class="gnn">
        <svg class="net" :viewBox="`0 0 ${NET} ${NET}`" role="img" aria-label="Agents coloured by neighbourhood stance, sized by influence">
          <line v-for="(e, i) in gnn.edges" :key="i" :x1="e.x1" :y1="e.y1" :x2="e.x2" :y2="e.y2" :style="{ opacity: e.o }" class="net-edge" />
          <g v-for="n in gnn.nodes" :key="n.id" class="net-node" @mouseenter="hover = n.id" @mouseleave="hover = null">
            <title>{{ n.name }} · own {{ fmt(n.own) }} · neighbourhood {{ fmt(n.h2) }} · rank {{ n.rank }}</title>
            <circle :cx="n.x" :cy="n.y" :r="n.r" :fill="stanceFill(n.h2)" :class="{ hot: hover === n.id }" />
            <text :x="n.x" :y="n.y + n.r + 12" text-anchor="middle">{{ short(n.name) }}</text>
          </g>
        </svg>
        <table class="gnn-table">
          <thead><tr><th>Agent</th><th>Own</th><th>Neighbours</th><th>Rank</th></tr></thead>
          <tbody>
            <tr v-for="n in gnn.ranked" :key="n.id" :class="{ hot: hover === n.id }" @mouseenter="hover = n.id" @mouseleave="hover = null">
              <td class="t-name">{{ n.name }}</td>
              <td><span class="sw" :style="{ background: stanceFill(n.own) }"></span>{{ fmt(n.own) }}</td>
              <td><span class="sw" :style="{ background: stanceFill(n.h2) }"></span>{{ fmt(n.h2) }}</td>
              <td class="t-rank">{{ n.rank }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else-if="loaded" class="empty">Not enough interactions yet.</p>
      <div v-else class="skeleton" style="height: 260px"></div>
    </div>
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { PhMagnifyingGlass } from '@phosphor-icons/vue'
import { peekDecisions } from '../api/audit'
import { getSimulation } from '../api/simulation'
import { getGraphData } from '../api/graph'

const props = defineProps({ simulationId: { type: String, default: '' } })
const W = 760
const NET = 420

const data = ref(null)
const graph = ref(null)
const loaded = ref(false)
const rootId = ref(null)
const query = ref('')
const hover = ref(null)

async function load () {
  if (!props.simulationId) return
  loaded.value = false
  try {
    const d = await peekDecisions(props.simulationId)
    data.value = d?.data || d || null
  } catch (e) { data.value = null }
  try {
    const sim = (await getSimulation(props.simulationId)).data
    if (sim?.graph_id) graph.value = (await getGraphData(sim.graph_id)).data
  } catch (e) { graph.value = null }
  loaded.value = true
}
watch(() => props.simulationId, load, { immediate: true })

// ---- shared helpers
const decisions = computed(() => data.value?.decisions || [])
const byId = computed(() => Object.fromEntries(decisions.value.map(d => [d.event_id, d])))
const decision = id => byId.value[id]
const agentName = id => decision(id)?.agent || 'agent'
const initials = name => {
  const w = String(name).split(/\s+/).filter(x => /^[A-Za-z0-9]/.test(x))
  return (w.length > 1 ? w[0][0] + w[1][0] : (w[0] || '?').slice(0, 2)).toUpperCase()
}
const short = s => (String(s).length > 14 ? `${String(s).slice(0, 13)}…` : s)
const fmt = v => (typeof v === 'number' ? (v > 0 ? '+' : '') + v.toFixed(2) : '-')
function stanceFill (s) {
  if (typeof s !== 'number' || Number.isNaN(s)) return '#D7D7D7'
  const t = Math.min(1, Math.abs(s))
  const [r, g, b] = s >= 0 ? [47, 125, 79] : [180, 35, 24]
  const mix = (c, base) => Math.round(base + (c - base) * (0.25 + 0.75 * t))
  return `rgb(${mix(r, 215)}, ${mix(g, 215)}, ${mix(b, 215)})`
}
function nodeTitle (id) {
  const d = decision(id)
  if (!d) return id
  const text = d.content || d.decision_summary || ''
  return `${d.agent} · ${String(d.action || '').toLowerCase().replace(/_/g, ' ')} · R${d.round}${text ? `\n${text.slice(0, 160)}` : ''}`
}

// ---- propagation: breadth-first over reactions
const reactions = computed(() => {
  const r = data.value?.influence?.reactions || {}
  return new Map(Array.isArray(r) ? r : Object.entries(r))
})
function bfs (start) {
  const seen = new Set([start])
  const levels = [[start]]
  const parent = new Map()
  while (levels.at(-1).length) {
    const next = []
    for (const id of levels.at(-1)) {
      for (const kid of reactions.value.get(id) || []) {
        if (!seen.has(kid)) { seen.add(kid); parent.set(kid, id); next.push(kid) }
      }
    }
    if (!next.length) break
    levels.push(next)
  }
  return { levels, parent, count: seen.size }
}
const roots = computed(() => {
  const children = new Set([...reactions.value.values()].flat())
  return [...reactions.value.keys()].filter(id => !children.has(id))
    .map(id => ({ id, reach: bfs(id).count - 1 })).sort((a, b) => b.reach - a.reach).slice(0, 5)
})
watch(roots, r => { if (r.length && !r.some(x => x.id === rootId.value)) rootId.value = r[0].id }, { immediate: true })
const path = computed(() => (rootId.value ? bfs(rootId.value) : null))
const flow = computed(() => {
  const p = path.value
  if (!p) return { nodes: [], edges: [], h: 0, colX: () => 0 }
  const MAX = 14 // per column
  const cols = p.levels.length
  const colX = d => (cols === 1 ? W / 2 : 40 + d * ((W - 80) / (cols - 1)))
  const tallest = Math.min(MAX, Math.max(...p.levels.map(l => l.length)))
  const h = Math.max(120, tallest * 34 + 40)
  const pos = new Map()
  const nodes = []
  p.levels.forEach((lv, d) => {
    const shown = lv.slice(0, MAX)
    shown.forEach((id, i) => {
      const y = 20 + (i + 0.5) * ((h - 40) / shown.length)
      pos.set(id, { x: colX(d), y })
      nodes.push({ id, depth: d, x: colX(d), y })
    })
  })
  const edges = []
  for (const [kid, par] of p.parent) {
    const a = pos.get(par)
    const b = pos.get(kid)
    if (!a || !b) continue
    const mx = (a.x + b.x) / 2
    edges.push({ d: `M${a.x},${a.y} C${mx},${a.y} ${mx},${b.y} ${b.x},${b.y}` })
  }
  return { nodes, edges, h, colX }
})

// ---- decision movement: stance per round, agents who moved, refused actions
const movement = computed(() => {
  const rounds = new Map()
  for (const d of decisions.value) {
    const s = d.annotation?.stance
    if (typeof s !== 'number' || d.round == null) continue
    const r = rounds.get(d.round) || { round: d.round, sum: 0, n: 0, agents: new Map() }
    r.sum += s
    r.n += 1
    const a = r.agents.get(d.agent_id) || { sum: 0, n: 0 }
    a.sum += s
    a.n += 1
    r.agents.set(d.agent_id, a)
    rounds.set(d.round, r)
  }
  const list = [...rounds.values()].sort((a, b) => a.round - b.round)
  if (!list.length) return null
  const prev = new Map()
  let changed = 0
  const rows = list.map(r => {
    let moved = 0
    for (const [id, a] of r.agents) {
      const m = a.sum / a.n
      const p = prev.get(id)
      if (p != null && Math.abs(m - p) >= 0.3) moved += 1
      prev.set(id, m)
    }
    changed += moved
    return { round: r.round, mean: r.sum / r.n, n: r.n, moved }
  })
  const refused = decisions.value.filter(d => d.outcome && d.outcome.success === false && d.outcome.error).length
  return { rows, changed, refused }
})
const moveW = computed(() => Math.min(26, ((W - 40) / Math.max(1, movement.value?.rows.length || 1)) * 0.6))
const moveX = i => 20 + (i + 0.5) * ((W - 40) / Math.max(1, movement.value?.rows.length || 1))

// ---- QuickSearch over graph nodes and facts
const index = computed(() => {
  const g = graph.value
  if (!g) return []
  const label = labels => {
    try { return (Array.isArray(labels) ? labels : JSON.parse(String(labels).replace(/'/g, '"'))).find(l => l !== 'Entity') || 'Entity' } catch (e) { return 'Entity' }
  }
  return [
    ...(g.nodes || []).map(n => ({ key: `n${n.uuid}`, kind: 'node', label: label(n.labels), title: n.name || '', text: n.summary || '' })),
    ...(g.edges || []).filter(e => e.fact).map(e => ({
      key: `e${e.uuid}`, kind: 'fact', type: e.fact_type || e.name || 'fact',
      title: `${e.source_node_name || ''} to ${e.target_node_name || ''}`, text: e.fact
    }))
  ].map(item => ({ ...item, hay: `${item.title} ${item.text} ${item.label || item.type || ''}`.toLowerCase() }))
})
const hits = computed(() => {
  const terms = query.value.toLowerCase().split(/\s+/).filter(Boolean)
  if (!terms.length) return []
  return index.value
    .map(item => ({ item, score: terms.every(t => item.hay.includes(t)) ? terms.reduce((s, t) => s + (item.title.toLowerCase().includes(t) ? 3 : 1), 0) : 0 }))
    .filter(x => x.score > 0).sort((a, b) => b.score - a.score).slice(0, 12).map(x => x.item)
})
const escape = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
function mark (text) {
  let out = escape(text.length > 220 ? `${text.slice(0, 220)}…` : text)
  for (const t of query.value.toLowerCase().split(/\s+/).filter(Boolean)) {
    out = out.replace(new RegExp(`(${t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})`, 'gi'), '<mark>$1</mark>')
  }
  return out
}

// ---- graph neural network: two graph-convolution layers over who reacted to whom, plus PageRank
const gnn = computed(() => {
  const edges = data.value?.influence?.edges || []
  if (!edges.length) return null
  const names = new Map(decisions.value.map(d => [String(d.agent_id), d.agent]))
  const ids = [...new Set([...names.keys(), ...edges.flatMap(e => [String(e.source), String(e.target)])])]
  const idx = new Map(ids.map((id, i) => [id, i]))
  const n = ids.length
  // features: each agent's mean annotated stance
  const sums = new Array(n).fill(0)
  const counts = new Array(n).fill(0)
  for (const d of decisions.value) {
    const s = d.annotation?.stance
    if (typeof s === 'number') { const i = idx.get(String(d.agent_id)); sums[i] += s; counts[i] += 1 }
  }
  const x = sums.map((s, i) => (counts[i] ? s / counts[i] : 0))
  // undirected weighted adjacency with self-loops, symmetric normalisation D^-1/2 (A+I) D^-1/2
  const A = Array.from({ length: n }, (_, i) => Array.from({ length: n }, (_, j) => (i === j ? 1 : 0)))
  for (const e of edges) {
    const a = idx.get(String(e.source))
    const b = idx.get(String(e.target))
    if (a == null || b == null || a === b) continue
    A[a][b] += e.weight || 1
    A[b][a] += e.weight || 1
  }
  const deg = A.map(row => row.reduce((s, v) => s + v, 0))
  const conv = h => h.map((_, i) => A[i].reduce((s, v, j) => s + (v / Math.sqrt(deg[i] * deg[j])) * h[j], 0))
  const h2 = conv(conv(x))
  // PageRank on the directed graph: an agent ranks high when others react to it
  const out = new Array(n).fill(0)
  const into = Array.from({ length: n }, () => [])
  for (const e of edges) {
    const a = idx.get(String(e.source))
    const b = idx.get(String(e.target))
    if (a == null || b == null || a === b) continue
    out[b] += e.weight || 1 // the reacting agent passes rank to the author it reacted to
    into[a].push([b, e.weight || 1])
  }
  let pr = new Array(n).fill(1 / n)
  for (let it = 0; it < 40; it++) {
    const next = new Array(n).fill(0.15 / n)
    for (let i = 0; i < n; i++) for (const [j, w] of into[i]) next[i] += 0.85 * pr[j] * (w / out[j])
    const dangling = pr.reduce((s, v, j) => s + (out[j] ? 0 : v), 0)
    pr = next.map(v => v + 0.85 * dangling / n)
  }
  const order = [...ids.keys()].sort((a, b) => pr[b] - pr[a])
  const rank = new Map(order.map((i, r) => [i, r + 1]))
  const maxPr = Math.max(...pr)
  const C = NET / 2
  const R = NET / 2 - 50
  const nodes = ids.map((id, i) => {
    const angle = (2 * Math.PI * i) / n - Math.PI / 2
    return { id, name: names.get(id) || `agent ${id}`, own: counts[i] ? x[i] : null, h2: h2[i], rank: rank.get(i),
             x: C + R * Math.cos(angle), y: C + R * Math.sin(angle), r: 6 + 12 * Math.sqrt(pr[i] / maxPr) }
  })
  const maxW = Math.max(...edges.map(e => e.weight || 1))
  const lines = edges.map(e => {
    const a = nodes[idx.get(String(e.source))]
    const b = nodes[idx.get(String(e.target))]
    return a && b && a !== b ? { x1: a.x, y1: a.y, x2: b.x, y2: b.y, o: 0.12 + 0.6 * ((e.weight || 1) / maxW) } : null
  }).filter(Boolean)
  return { nodes, edges: lines, ranked: [...nodes].sort((a, b) => a.rank - b.rank).slice(0, 8) }
})
</script>

<style scoped>
.analysis { display: grid; gap: 18px; margin-top: 40px; padding-top: 28px; border-top: 1px solid #E8E8E8; font-family: 'Space Grotesk', system-ui, sans-serif; color: #161616; }
.panel { border: 1px solid #E8E8E8; border-radius: 14px; background: #FFF; padding: 18px; }
.panel-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 12px; }
.panel-head h3 { font: 600 16px/1.2 'Space Grotesk', sans-serif; margin: 0; }
.meta { font: 500 11.5px 'JetBrains Mono', monospace; color: #6B6B6B; }
.empty { font-size: 13.5px; color: #6B6B6B; margin: 0; }
.skeleton { border-radius: 10px; background: linear-gradient(90deg, #EDEDED 0%, #F6F6F6 50%, #EDEDED 100%); background-size: 200% 100%; animation: shimmer 1.4s linear infinite; }

.move { width: 100%; height: auto; display: block; }
.zero { stroke: #D7D7D7; stroke-width: 1; }
.moved-n { font: 600 10.5px 'JetBrains Mono', monospace; fill: #161616; }
.rlabel { font: 500 9.5px 'JetBrains Mono', monospace; fill: #A3A3A3; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
.chip { display: inline-flex; align-items: center; gap: 6px; border: 1px solid #D7D7D7; background: #FFF; border-radius: 999px; padding: 5px 10px; cursor: pointer; font: 500 12.5px 'Space Grotesk', sans-serif; color: #3D3D3D; }
.chip:hover { border-color: #161616; }
.chip.on { background: #161616; border-color: #161616; color: #FAFAFA; }
.chip-n { font: 600 11px 'JetBrains Mono', monospace; opacity: 0.7; }
.flow { width: 100%; height: auto; display: block; }
.flow-edge { fill: none; stroke: #C9C9C9; stroke-width: 1.2; }
.flow-node circle { stroke: #FFF; stroke-width: 2; }
.flow-node.root circle { stroke: #161616; stroke-width: 2; }
.flow-node text { font: 600 9.5px 'JetBrains Mono', monospace; fill: #161616; pointer-events: none; }
.depth-label { font: 500 10px 'JetBrains Mono', monospace; fill: #A3A3A3; }

.search { display: flex; align-items: center; gap: 8px; border: 1px solid #D7D7D7; border-radius: 10px; padding: 0 12px; color: #6B6B6B; }
.search:focus-within { border-color: #161616; }
.search input { flex: 1; border: 0; outline: none; padding: 10px 0; font: 400 14.5px 'Space Grotesk', sans-serif; color: #161616; background: transparent; }
.hits { list-style: none; margin: 10px 0 0; padding: 0; display: grid; gap: 2px; max-height: 360px; overflow-y: auto; }
.hit { display: grid; grid-template-columns: 110px minmax(0, 1fr); gap: 10px; padding: 8px 4px; border-bottom: 1px solid #F0F0F0; }
.hit-kind { font: 500 10.5px 'JetBrains Mono', monospace; color: #6B6B6B; text-transform: uppercase; letter-spacing: 0.04em; padding-top: 2px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.hit.fact .hit-kind { color: #2B59C3; }
.hit-main { display: grid; gap: 2px; min-width: 0; }
.hit-title { font-size: 14px; font-weight: 500; }
.hit-text { font-size: 13px; line-height: 1.5; color: #3D3D3D; }
.hit :deep(mark) { background: #FBEEE7; color: inherit; border-radius: 3px; padding: 0 1px; }

.gnn { display: grid; grid-template-columns: minmax(0, 1fr) 280px; gap: 16px; align-items: center; }
.net { width: 100%; height: auto; display: block; }
.net-edge { stroke: #161616; stroke-width: 1; }
.net-node circle { stroke: #FFF; stroke-width: 2; transition: stroke 0.2s; cursor: default; }
.net-node circle.hot { stroke: #161616; }
.net-node text { font: 500 9.5px 'JetBrains Mono', monospace; fill: #3D3D3D; pointer-events: none; }
.gnn-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.gnn-table th { text-align: left; font: 500 10px 'JetBrains Mono', monospace; text-transform: uppercase; letter-spacing: 0.05em; color: #A3A3A3; padding: 0 6px 6px 0; }
.gnn-table td { padding: 6px 6px 6px 0; border-top: 1px solid #F0F0F0; font-family: 'JetBrains Mono', monospace; font-size: 11.5px; white-space: nowrap; }
.gnn-table td.t-name { font-family: 'Space Grotesk', sans-serif; font-size: 12.5px; max-width: 110px; overflow: hidden; text-overflow: ellipsis; }
.gnn-table tr.hot td { background: #F6F6F6; }
.t-rank { color: #6B6B6B; }
.sw { display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 5px; vertical-align: 0; }
@keyframes shimmer { from { background-position: 200% 0; } to { background-position: -200% 0; } }
@media (max-width: 760px) { .gnn { grid-template-columns: minmax(0, 1fr); } }
@media (prefers-reduced-motion: reduce) { .skeleton { animation: none; } }
</style>
