<template>
  <div class="graph-panel">
    <div class="panel-header">
      <!-- Which links to show (darker means stronger, weak links fade out), edge labels, counts -->
      <div v-if="graphData" class="link-controls">
        <div class="seg" role="group" aria-label="Which links to show">
          <button v-for="l in LINK_LEVELS" :key="l.id" type="button" :class="{ on: linkLevel === l.id }"
                  :title="`${l.name}: ${l.hint}`" :aria-label="l.name" :aria-pressed="linkLevel === l.id"
                  @click="linkLevel = l.id">{{ l.short }}</button>
        </div>
        <label class="switch" title="Show edge labels">
          <input type="checkbox" v-model="showEdgeLabels" />
          <span class="track" aria-hidden="true"></span>
          <span>Labels</span>
        </label>
        <span class="count">
          <span v-if="influenceCount" title="Influence links shown (darker is stronger)"><i class="l-inf"></i>{{ shown.inf }}/{{ influenceCount }} links</span>
          <span title="Facts shown (fainter lines)"><i class="l-know"></i>{{ shown.facts }}/{{ shown.factsTotal }} facts</span>
        </span>
      </div>
      <div class="header-tools">
        <span v-if="currentPhase === 1 || isSimulating" class="live-dot" role="status"
              :title="$t('graph.realtimeUpdating')" :aria-label="$t('graph.realtimeUpdating')"></span>
        <button class="tool-btn" @click="$emit('refresh')" :disabled="loading" :title="$t('graph.refreshGraph')" :aria-label="$t('graph.refreshGraph')">
          <PhArrowClockwise class="icon-refresh" :class="{ 'spinning': loading }" :size="15" />
        </button>
        <button class="tool-btn" @click="$emit('toggle-maximize')" :title="$t('graph.toggleMaximize')" :aria-label="$t('graph.toggleMaximize')">
          <PhCornersOut class="icon-maximize" :size="16" />
        </button>
      </div>
    </div>
    
    <div class="graph-container" ref="graphContainer">
      <!-- Graph visualization -->
      <div v-if="graphData" class="graph-view">
        <svg ref="graphSvg" class="graph-svg"></svg>

        <!-- Node / edge detail panel -->
        <div v-if="selectedItem" class="detail-panel">
          <div class="detail-panel-header">
            <span class="detail-title" :title="selectedItem.type === 'node' ? selectedItem.data.name : null">{{ selectedItem.type === 'node' ? (selectedItem.data.name || $t('graph.nodeDetails')) : selectedItem.type === 'influence' ? 'Influence' : $t('graph.relationship') }}</span>
            <span v-if="selectedItem.type === 'node'" class="detail-type-badge" :style="{ background: selectedItem.color, color: '#fff' }">
              {{ selectedItem.entityType }}
            </span>
            <button class="detail-close" aria-label="Close" title="Close" @click="closeDetailPanel"><PhX :size="16" /></button>
          </div>
          
          <!-- Node details -->
          <div v-if="selectedItem.type === 'node'" class="detail-content">
            <div class="detail-row">
              <span class="detail-label">UUID</span>
              <span class="detail-value uuid-text">{{ selectedItem.data.uuid }}</span>
            </div>
            <div class="detail-row" v-if="selectedItem.data.created_at">
              <span class="detail-label">Created</span>
              <span class="detail-value">{{ formatDateTime(selectedItem.data.created_at) }}</span>
            </div>

            <!-- Properties -->
            <div class="detail-section" v-if="selectedItem.data.attributes && Object.keys(selectedItem.data.attributes).length > 0">
              <div class="section-title">Properties</div>
              <div class="properties-list">
                <div v-for="(value, key) in selectedItem.data.attributes" :key="key" class="property-item">
                  <span class="property-key">{{ key }}</span>
                  <span class="property-value">{{ value || 'None' }}</span>
                </div>
              </div>
            </div>

            <!-- Summary -->
            <div class="detail-section" v-if="selectedItem.data.summary">
              <div class="section-title">Summary</div>
              <div class="summary-text">{{ selectedItem.data.summary }}</div>
            </div>

            <!-- Labels -->
            <div class="detail-section" v-if="selectedItem.data.labels && selectedItem.data.labels.length > 0">
              <div class="section-title">Labels</div>
              <div class="labels-list">
                <span v-for="label in selectedItem.data.labels" :key="label" class="label-tag">
                  {{ label }}
                </span>
              </div>
            </div>
          </div>
          
          <!-- Influence between two agents (from the audit trail) -->
          <div v-else-if="selectedItem.type === 'influence'" class="detail-content">
            <div class="inf-pair">
              <button type="button" @click="focusAgentId(selectedItem.data.from)">{{ trail.agentName(selectedItem.data.from) }}</button>
              <PhArrowRight class="inf-arrow" :size="14" weight="bold" />
              <button type="button" @click="focusAgentId(selectedItem.data.to)">{{ trail.agentName(selectedItem.data.to) }}</button>
            </div>
            <p class="inf-sum">{{ selectedItem.data.count }} reaction{{ selectedItem.data.count === 1 ? '' : 's' }}</p>
            <div class="inf-actions">
              <span v-for="(n, a) in selectedItem.data.actions" :key="a" class="inf-chip">{{ n }} × {{ actionWord(a) }}</span>
            </div>
            <div class="inf-dep">
              <div class="section-title">How much {{ trail.agentName(selectedItem.data.to) }} depended on it</div>
              <div class="dep-bar"><i :style="{ width: `${dependence(selectedItem.data)}%` }"></i></div>
              <span class="dep-text">{{ dependence(selectedItem.data) }}% of its decisions reacted to {{ trail.agentName(selectedItem.data.from) }}
                ({{ selectedItem.data.count }} of {{ decisionsOf(selectedItem.data.to) }})</span>
            </div>
            <div class="section-title">The reactions</div>
            <button v-for="id in selectedItem.data.decisions" :key="id" type="button" class="inf-row"
                    @click="setFocus(simulationId, { eventId: id })">
              <span class="inf-act">R{{ decisionById(id)?.round }} {{ actionWord(decisionById(id)?.action) }}</span>
              <span class="inf-text">{{ decisionById(id)?.decision_summary }}</span>
            </button>
          </div>

          <!-- Edge details -->
          <div v-else class="detail-content">
            <!-- Self-loop group details -->
            <template v-if="selectedItem.data.isSelfLoopGroup">
              <div class="edge-relation-header self-loop-header">
                {{ selectedItem.data.source_name }} · self relations
                <span class="self-loop-count">{{ selectedItem.data.selfLoopCount }}</span>
              </div>
              
              <div class="self-loop-list">
                <div 
                  v-for="(loop, idx) in selectedItem.data.selfLoopEdges" 
                  :key="loop.uuid || idx" 
                  class="self-loop-item"
                  :class="{ expanded: expandedSelfLoops.has(loop.uuid || idx) }"
                >
                  <div 
                    class="self-loop-item-header"
                    @click="toggleSelfLoop(loop.uuid || idx)"
                  >
                    <span class="self-loop-index">#{{ idx + 1 }}</span>
                    <span class="self-loop-name">{{ loop.name || loop.fact_type || 'RELATED' }}</span>
                    <span class="self-loop-toggle"><PhMinus v-if="expandedSelfLoops.has(loop.uuid || idx)" :size="12" weight="bold" /><PhPlus v-else :size="12" weight="bold" /></span>
                  </div>
                  
                  <div class="self-loop-item-content" v-show="expandedSelfLoops.has(loop.uuid || idx)">
                    <div class="detail-row" v-if="loop.uuid">
                      <span class="detail-label">UUID</span>
                      <span class="detail-value uuid-text">{{ loop.uuid }}</span>
                    </div>
                    <div class="detail-row" v-if="loop.fact">
                      <span class="detail-label">Fact</span>
                      <span class="detail-value fact-text">{{ loop.fact }}</span>
                    </div>
                    <div class="detail-row" v-if="loop.fact_type">
                      <span class="detail-label">Type</span>
                      <span class="detail-value">{{ loop.fact_type }}</span>
                    </div>
                    <div class="detail-row" v-if="loop.created_at">
                      <span class="detail-label">Created</span>
                      <span class="detail-value">{{ formatDateTime(loop.created_at) }}</span>
                    </div>
                    <div v-if="loop.episodes && loop.episodes.length > 0" class="self-loop-episodes">
                      <span class="detail-label">Episodes</span>
                      <div class="episodes-list compact">
                        <span v-for="ep in loop.episodes" :key="ep" class="episode-tag small">{{ ep }}</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </template>
            
            <!-- Regular edge details -->
            <template v-else>
              <div class="edge-relation-header">
                {{ selectedItem.data.source_name }} <PhArrowRight class="rel-arrow" :size="13" /> {{ selectedItem.data.name || 'RELATED_TO' }} <PhArrowRight class="rel-arrow" :size="13" /> {{ selectedItem.data.target_name }}
              </div>
              
              <div class="detail-row" v-if="selectedItem.data.fact">
                <span class="detail-label">Fact</span>
                <span class="detail-value fact-text">{{ selectedItem.data.fact }}</span>
              </div>
              <div class="detail-row">
                <span class="detail-label">Type</span>
                <span class="detail-value">{{ selectedItem.data.fact_type || 'Unknown' }}</span>
              </div>
              <div class="detail-row">
                <span class="detail-label">UUID</span>
                <span class="detail-value uuid-text">{{ selectedItem.data.uuid }}</span>
              </div>

              <!-- Episodes -->
              <div class="detail-section" v-if="selectedItem.data.episodes && selectedItem.data.episodes.length > 0">
                <div class="section-title">Episodes</div>
                <div class="episodes-list">
                  <span v-for="ep in selectedItem.data.episodes" :key="ep" class="episode-tag">
                    {{ ep }}
                  </span>
                </div>
              </div>
              
              <div class="detail-row" v-if="selectedItem.data.created_at">
                <span class="detail-label">Created</span>
                <span class="detail-value">{{ formatDateTime(selectedItem.data.created_at) }}</span>
              </div>
              <div class="detail-row" v-if="selectedItem.data.valid_at">
                <span class="detail-label">Valid from</span>
                <span class="detail-value">{{ formatDateTime(selectedItem.data.valid_at) }}</span>
              </div>
            </template>
          </div>
        </div>
      </div>
      
      <!-- Loading state -->
      <div v-else-if="loading" class="graph-state">
        <div class="loading-spinner"></div>
        <p>{{ $t('graph.graphDataLoading') }}</p>
      </div>
      
      <!-- Waiting / empty state -->
      <div v-else class="graph-state">
        <div class="empty-icon"><PhDiamondsFour :size="48" /></div>
        <p class="empty-text">{{ $t('graph.waitingOntology') }}</p>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, watch, nextTick, computed } from 'vue'
import * as d3 from 'd3'
import { focusOf, setFocus, useAuditTrail } from '../composables/auditTrail'
import { PhArrowClockwise, PhArrowRight, PhCornersOut, PhDiamondsFour, PhMinus, PhPlus, PhX } from '@phosphor-icons/vue'

const props = defineProps({
  graphData: Object,
  loading: Boolean,
  currentPhase: Number,
  isSimulating: Boolean,
  // When set, agent nodes show their decisions anchored on Solana
  simulationId: { type: String, default: null }
})

const emit = defineEmits(['refresh', 'toggle-maximize'])

const graphContainer = ref(null)
const graphSvg = ref(null)
const selectedItem = ref(null)

// A graph entity is an agent when the simulation's decisions carry its uuid.
const trail = useAuditTrail(computed(() => props.simulationId))
// Focus: clicking an agent's node focuses that agent everywhere; the focused agent's
// node gets an orange ring, whoever focused it (feed, inspector, run bar).
const focus = computed(() => focusOf(props.simulationId))
const agentOfNode = raw => {
  if (!raw || !trail.hasTrail.value) return null
  const byUuid = trail.entityDecisions(raw.uuid)
  if (byUuid.length) return byUuid[0].agent_id
  const name = (raw.name || '').trim().toLowerCase()
  const hit = name && (trail.data.value.decisions || []).find(d => (d.agent || '').trim().toLowerCase() === name)
  return hit ? hit.agent_id : null
}
const focusedUuids = computed(() => {
  if (!focus.value.agentId || !trail.hasTrail.value) return new Set()
  return new Set(trail.agentDecisions(focus.value.agentId).map(d => d.entity_uuid).filter(Boolean))
})
let nodeSelRef = null

// ---- line strength: facts weighted by their sources, influence by reactions ----
// Grey lines are knowledge-graph facts; their weight is how many sources state them.
// Dark arrows are influence in the simulation: A -> B when B commented on, quoted,
// reposted, liked or followed A's content (weighted 3/3/2/1/1, from the audit trail).
// Strength is drawn as opacity: strong links are near-solid, weak ones barely visible.
// Levels say what a link means, not a raw weight: the strongest relations, agents that
// reacted to each other more than once, or every single reaction.
const LINK_LEVELS = [
  { id: 'strongest', short: 'SR', name: 'Strongest', hint: 'Influence at least half as strong as the top link; facts stated by 3+ sources', facts: 3 },
  { id: 'strong', short: 'S', name: 'Strong', hint: 'Agents that reacted to each other more than once; facts stated by 2+ sources', facts: 2 },
  { id: 'all', short: 'A', name: 'All', hint: 'Every reaction and fact; one-off reactions stay faint', facts: 1 }
]
const linkLevel = ref('strong')
const level = computed(() => LINK_LEVELS.find(l => l.id === linkLevel.value) || LINK_LEVELS[1])
const shown = ref({ inf: 0, facts: 0, factsTotal: 0 })
const influence = computed(() => trail.data.value?.influence || null)
const influenceCount = computed(() => influence.value?.edges?.length || 0)
const agentUuid = computed(() => {
  const map = {}
  for (const d of trail.data.value?.decisions || []) if (d.entity_uuid && map[d.agent_id] == null) map[d.agent_id] = d.entity_uuid
  return map
})
const maxInfluence = computed(() => Math.max(1, ...(influence.value?.edges || []).map(e => e.weight)))
const levelShows = e => {
  const top = e.weight >= maxInfluence.value / 2
  if (level.value.id === 'strongest') return top
  if (level.value.id === 'strong') return top || e.count >= 2
  return true
}
const kgWeight = d => (d.isSelfLoop ? (d.rawData?.selfLoopCount || 1) : (d.rawData?.episodes?.length || 1))
let maxFactWeight = 1
const kgWidth = d => 0.8 + Math.min(2.4, (kgWeight(d) - 1) * 0.8)
const touchesFocus = d => {
  const keep = focusedUuids.value
  return keep.size > 0 && (keep.has(d.source?.rawData?.uuid) || keep.has(d.target?.rawData?.uuid))
}
// Facts stay in the background: faint, a little darker the more sources state them
const factOpacity = d => {
  if (touchesFocus(d)) return 0.55
  const s = (kgWeight(d) - 1) / Math.max(1, maxFactWeight - 1)
  return (focus.value.agentId ? 0.04 : 0.08) + 0.17 * s
}
const infStrength = e => e.weight / maxInfluence.value
const infTouches = e => !!focus.value.agentId && (String(e.from) === focus.value.agentId || String(e.to) === focus.value.agentId)
// Opacity is the strength signal: a curve so only the strongest links read as solid
const infOpacity = e => {
  const base = 0.04 + 0.88 * Math.pow(infStrength(e), 1.8)
  if (!focus.value.agentId) return base
  return infTouches(e) ? Math.max(base, 0.3) : base * 0.2
}
const infWidth = e => 1 + 2.2 * Math.sqrt(infStrength(e))
const endId = end => (end && typeof end === 'object' ? end.id : end)
let linkSelRef = null
let nodeLabelSelRef = null
let influenceGroupRef = null
let influenceSelRef = null
let nodesById = {}

const ACTION_WORDS = { CREATE_COMMENT: 'comment', QUOTE_POST: 'quote', REPOST: 'repost', LIKE_POST: 'like', LIKE_COMMENT: 'like',
  DISLIKE_POST: 'dislike', DISLIKE_COMMENT: 'dislike', FOLLOW: 'follow', MUTE: 'mute', CREATE_POST: 'post' }
const actionWord = a => ACTION_WORDS[a] || (a || '').toLowerCase().replace('_', ' ')
const decisionById = id => trail.index.value.byId.get(id) || null
const decisionsOf = agentId => influence.value?.agents?.[String(agentId)]?.decisions || 0
const dependence = edge => {
  const total = decisionsOf(edge.to)
  return total ? Math.round((edge.count / total) * 100) : 0
}
const focusAgentId = id => setFocus(props.simulationId, { agentId: String(id), eventId: null, batchId: null })

function resetLinkStyles () {
  linkSelRef?.attr('stroke', '#8A8A8A').attr('stroke-width', kgWidth).attr('stroke-opacity', factOpacity)
}
function influenceData () {
  const uuid = agentUuid.value
  return (influence.value?.edges || []).map(e => ({
    key: `${e.source}->${e.target}`, from: e.source, to: e.target, weight: e.weight, count: e.count,
    actions: e.actions, decisions: e.decisions, source: nodesById[uuid[e.source]], target: nodesById[uuid[e.target]]
  })).filter(e => e.source && e.target)
}
function positionInfluence () {
  influenceSelRef?.attr('d', d => {
    const sx = d.source.x, sy = d.source.y, tx = d.target.x, ty = d.target.y
    const dx = tx - sx, dy = ty - sy
    const dist = Math.sqrt(dx * dx + dy * dy) || 1
    // bend a little so the arrow does not sit on top of a fact line between the same nodes
    const cx = (sx + tx) / 2 - (dy / dist) * dist * 0.18
    const cy = (sy + ty) / 2 + (dx / dist) * dist * 0.18
    const ex = tx - cx, ey = ty - cy
    const elen = Math.sqrt(ex * ex + ey * ey) || 1
    const r = 14
    return `M${sx},${sy} Q${cx},${cy} ${tx - (ex / elen) * r},${ty - (ey / elen) * r}`
  })
}
function updateInfluence () {
  if (!influenceGroupRef) return
  influenceSelRef = influenceGroupRef.selectAll('path')
    .data(influenceData(), d => d.key)
    .join(enter => enter.append('path')
      .attr('fill', 'none')
      .attr('stroke', '#111')
      .attr('marker-end', 'url(#influence-arrow)')
      .style('cursor', 'pointer')
      .on('click', (event, d) => { event.stopPropagation(); selectedItem.value = { type: 'influence', data: d } })
      // element opacity (not stroke-opacity) so the arrowhead fades with its line
      .on('mouseenter', (event) => d3.select(event.currentTarget).style('opacity', 1))
      .on('mouseleave', (event, d) => d3.select(event.currentTarget).style('opacity', infOpacity(d)))
      .call(path => path.append('title')))
  influenceSelRef.attr('stroke-width', infWidth)
    .select('title').text(d => `${trail.agentName(d.from)} to ${trail.agentName(d.to)}: ${d.count} reaction${d.count === 1 ? '' : 's'}, ${dependence(d)}% of ${trail.agentName(d.to)}'s decisions`)
  positionInfluence()
  applyStrength()
}
function applyStrength () {
  const minFacts = level.value.facts
  const visible = new Set()
  const counts = { inf: 0, facts: 0, factsTotal: 0 }
  const factShown = d => kgWeight(d) >= minFacts || touchesFocus(d)
  linkSelRef?.style('display', d => {
    counts.factsTotal += 1
    const ok = factShown(d)
    if (ok) { counts.facts += 1; visible.add(endId(d.source)); visible.add(endId(d.target)) }
    return ok ? null : 'none'
  }).attr('stroke-opacity', factOpacity)
  const labelShown = d => (showEdgeLabels.value && factShown(d) ? 'block' : 'none')
  linkLabelsRef?.style('display', labelShown)
  linkLabelBgRef?.style('display', labelShown)
  influenceSelRef?.style('display', d => {
    const ok = levelShows(d) || infTouches(d)
    if (ok) { counts.inf += 1; visible.add(d.source.id); visible.add(d.target.id) }
    return ok ? null : 'none'
  }).style('opacity', infOpacity)
  const keep = focusedUuids.value
  const opacity = d => (visible.has(d.id) || keep.has(d.rawData?.uuid) ? 1 : 0.2)
  nodeSelRef?.style('opacity', opacity)
  nodeLabelSelRef?.style('opacity', opacity)
  shown.value = counts
}
watch(linkLevel, applyStrength)
watch(() => focus.value.agentId, applyStrength)
watch(() => JSON.stringify((influence.value?.edges || []).map(e => [e.source, e.target, e.weight])) + JSON.stringify(agentUuid.value), updateInfluence)
watch(focusedUuids, applyStrength)
function applyAgentFocus () {
  if (!nodeSelRef) return
  const uuids = focusedUuids.value
  nodeSelRef
    .attr('r', d => (uuids.has(d.rawData?.uuid) ? 14 : 10))
    .attr('stroke', d => (uuids.has(d.rawData?.uuid) ? '#D4531F' : '#fff'))
    .attr('stroke-width', d => (uuids.has(d.rawData?.uuid) ? 5 : 2.5))
}
watch(focusedUuids, applyAgentFocus)

const showEdgeLabels = ref(false) // Off by default: hundreds of labels bury the graph
const expandedSelfLoops = ref(new Set()) // Expanded self-loop items

// Toggle expand/collapse of a self-loop item
const toggleSelfLoop = (id) => {
  const newSet = new Set(expandedSelfLoops.value)
  if (newSet.has(id)) {
    newSet.delete(id)
  } else {
    newSet.add(id)
  }
  expandedSelfLoops.value = newSet
}

// Entity type -> node colour (the colour is the type; the node panel names it)
const entityTypes = computed(() => {
  if (!props.graphData?.nodes) return []
  const typeMap = {}
  // Color palette
  const colors = ['#FF6B35', '#004E89', '#7B2D8E', '#1A936F', '#C5283D', '#E9724C', '#3498db', '#9b59b6', '#27ae60', '#f39c12']
  
  props.graphData.nodes.forEach(node => {
    const type = node.labels?.find(l => l !== 'Entity') || 'Entity'
    if (!typeMap[type]) {
      typeMap[type] = { name: type, count: 0, color: colors[Object.keys(typeMap).length % colors.length] }
    }
    typeMap[type].count++
  })
  return Object.values(typeMap)
})

// Format date/time
const formatDateTime = (dateStr) => {
  if (!dateStr) return ''
  try {
    const date = new Date(dateStr)
    return date.toLocaleString('en-US', { 
      month: 'short', 
      day: 'numeric', 
      year: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
      hour12: true 
    })
  } catch {
    return dateStr
  }
}

const closeDetailPanel = () => {
  selectedItem.value = null
  expandedSelfLoops.value = new Set() // Reset expanded state
}

let currentSimulation = null
let linkLabelsRef = null
let linkLabelBgRef = null

// ---- size: the svg follows its pane (split handle, docked inspector, window) ----
// The layout is built once per graph at the pane's size; later size changes only move the
// viewBox, the zoom extent and the centre forces, and slide the nodes so the graph stays
// centred. A pane that is collapsed (0 wide) when the data arrives is drawn when it opens.
let size = { width: 0, height: 0 }
let pendingRender = false // the data arrived while the pane had no size
let zoomRef = null
let drawRef = null // draws the current positions (the simulation's tick)
let simNodesRef = null
let resizeObserver = null
let fitFrame = 0
let userMoved = false // the user zoomed, panned or dragged a node: stop auto-fitting
const measure = () => {
  const el = graphContainer.value
  return { width: el?.clientWidth || 0, height: el?.clientHeight || 0 }
}

// Zoom so every node (with room for its label) is inside the pane; never enlarge past 1:1
const fitToNodes = (animate) => {
  const nodes = simNodesRef
  if (!zoomRef || !graphSvg.value || !nodes?.length || !size.width || !size.height) return
  let x0 = Infinity; let y0 = Infinity; let x1 = -Infinity; let y1 = -Infinity
  for (const n of nodes) {
    if (!Number.isFinite(n.x) || !Number.isFinite(n.y)) continue
    x0 = Math.min(x0, n.x); y0 = Math.min(y0, n.y); x1 = Math.max(x1, n.x); y1 = Math.max(y1, n.y)
  }
  if (!Number.isFinite(x0)) return
  const pad = 64
  const scale = Math.max(0.1, Math.min(1, size.width / (x1 - x0 + pad * 2), size.height / (y1 - y0 + pad * 2)))
  const t = d3.zoomIdentity
    .translate(size.width / 2 - scale * (x0 + x1) / 2, size.height / 2 - scale * (y0 + y1) / 2)
    .scale(scale)
  const svg = d3.select(graphSvg.value)
  ;(animate ? svg.transition().duration(450) : svg).call(zoomRef.transform, t)
}

const renderGraph = () => {
  if (!graphSvg.value || !props.graphData) return
  const { width, height } = measure()
  // Not laid out yet, or collapsed by the view mode: never lay out at 0 wide
  if (!width || !height) { pendingRender = true; return }
  pendingRender = false
  size = { width, height }

  // Stop the previous simulation
  if (currentSimulation) {
    currentSimulation.stop()
  }
  currentSimulation = null
  zoomRef = null
  drawRef = null
  simNodesRef = null

  const svg = d3.select(graphSvg.value)
    .attr('width', width)
    .attr('height', height)
    .attr('viewBox', `0 0 ${width} ${height}`)
    
  svg.selectAll('*').remove()
  
  const nodesData = props.graphData.nodes || []
  const edgesData = props.graphData.edges || []
  
  if (nodesData.length === 0) return

  // Prep data
  const nodeMap = {}
  nodesData.forEach(n => nodeMap[n.uuid] = n)
  
  const nodes = nodesData.map(n => ({
    id: n.uuid,
    name: n.name || 'Unnamed',
    type: n.labels?.find(l => l !== 'Entity') || 'Entity',
    rawData: n
  }))
  
  const nodeIds = new Set(nodes.map(n => n.id))
  
  // Process edges: count edges and assign an index per node pair
  const edgePairCount = {}
  const selfLoopEdges = {} // Self-loop edges grouped by node
  const tempEdges = edgesData
    .filter(e => nodeIds.has(e.source_node_uuid) && nodeIds.has(e.target_node_uuid))
  
  // Count edges between each node pair and collect self-loops
  tempEdges.forEach(e => {
    if (e.source_node_uuid === e.target_node_uuid) {
      // Self-loop - collect into an array
      if (!selfLoopEdges[e.source_node_uuid]) {
        selfLoopEdges[e.source_node_uuid] = []
      }
      selfLoopEdges[e.source_node_uuid].push({
        ...e,
        source_name: nodeMap[e.source_node_uuid]?.name,
        target_name: nodeMap[e.target_node_uuid]?.name
      })
    } else {
      const pairKey = [e.source_node_uuid, e.target_node_uuid].sort().join('_')
      edgePairCount[pairKey] = (edgePairCount[pairKey] || 0) + 1
    }
  })
  
  // Track which edge index we are at for each node pair
  const edgePairIndex = {}
  const processedSelfLoopNodes = new Set() // Nodes whose self-loops are already processed
  
  const edges = []
  
  tempEdges.forEach(e => {
    const isSelfLoop = e.source_node_uuid === e.target_node_uuid
    
    if (isSelfLoop) {
      // Self-loop - add only one merged self-loop per node
      if (processedSelfLoopNodes.has(e.source_node_uuid)) {
        return // Already processed, skip
      }
      processedSelfLoopNodes.add(e.source_node_uuid)
      
      const allSelfLoops = selfLoopEdges[e.source_node_uuid]
      const nodeName = nodeMap[e.source_node_uuid]?.name || 'Unknown'
      
      edges.push({
        source: e.source_node_uuid,
        target: e.target_node_uuid,
        type: 'SELF_LOOP',
        name: `Self Relations (${allSelfLoops.length})`,
        curvature: 0,
        isSelfLoop: true,
        rawData: {
          isSelfLoopGroup: true,
          source_name: nodeName,
          target_name: nodeName,
          selfLoopCount: allSelfLoops.length,
          selfLoopEdges: allSelfLoops // Details of all self-loop edges
        }
      })
      return
    }
    
    const pairKey = [e.source_node_uuid, e.target_node_uuid].sort().join('_')
    const totalCount = edgePairCount[pairKey]
    const currentIndex = edgePairIndex[pairKey] || 0
    edgePairIndex[pairKey] = currentIndex + 1
    
    // Check whether the edge direction matches the normalized direction (source UUID < target UUID)
    const isReversed = e.source_node_uuid > e.target_node_uuid
    
    // Curvature: spread multiple edges apart; a single edge is a straight line
    let curvature = 0
    if (totalCount > 1) {
      // Distribute curvature evenly so edges are clearly distinguishable
      // The curvature range grows with the number of edges
      const curvatureRange = Math.min(1.2, 0.6 + totalCount * 0.15)
      curvature = ((currentIndex / (totalCount - 1)) - 0.5) * curvatureRange * 2
      
      // Flip curvature if the edge runs opposite to the normalized direction,
      // so all edges share one reference frame and don't overlap due to direction
      if (isReversed) {
        curvature = -curvature
      }
    }
    
    edges.push({
      source: e.source_node_uuid,
      target: e.target_node_uuid,
      type: e.fact_type || e.name || 'RELATED',
      name: e.name || e.fact_type || 'RELATED',
      curvature,
      isSelfLoop: false,
      pairIndex: currentIndex,
      pairTotal: totalCount,
      rawData: {
        ...e,
        source_name: nodeMap[e.source_node_uuid]?.name,
        target_name: nodeMap[e.target_node_uuid]?.name
      }
    })
  })
    
  // Color scale
  const colorMap = {}
  entityTypes.value.forEach(t => colorMap[t.name] = t.color)
  const getColor = (type) => colorMap[type] || '#999'

  // Simulation - node spacing adapts to edge count
  const simulation = d3.forceSimulation(nodes)
    .force('link', d3.forceLink(edges).id(d => d.id).distance(d => {
      // Scale distance by the number of edges between this node pair
      // Base distance 150, plus 50 per additional edge
      const baseDistance = 150
      const edgeCount = d.pairTotal || 1
      return baseDistance + (edgeCount - 1) * 50
    }))
    .force('charge', d3.forceManyBody().strength(-400))
    .force('center', d3.forceCenter(width / 2, height / 2))
    .force('collide', d3.forceCollide(50))
    // Pull toward the center so disconnected clusters gather in the middle
    .force('x', d3.forceX(width / 2).strength(0.04))
    .force('y', d3.forceY(height / 2).strength(0.04))
  
  currentSimulation = simulation

  const g = svg.append('g')
  
  // Zoom (a press that moves less than 4px still counts as a click)
  const zoom = d3.zoom().extent([[0, 0], [width, height]]).scaleExtent([0.1, 4]).clickDistance(4).on('zoom', (event) => {
    if (event.sourceEvent) userMoved = true // a wheel or a drag, not a programmatic fit
    g.attr('transform', event.transform)
  })
  svg.call(zoom)
  zoomRef = zoom

  // Links - use <path> to support curves
  const linkGroup = g.append('g').attr('class', 'links')
  // Influence arrows sit above the fact lines and below the nodes
  svg.append('defs').append('marker')
    .attr('id', 'influence-arrow').attr('viewBox', '0 -5 10 10').attr('refX', 9).attr('refY', 0)
    .attr('markerWidth', 4).attr('markerHeight', 4).attr('orient', 'auto')
    .append('path').attr('d', 'M0,-5L10,0L0,5').attr('fill', '#111')
  const influenceGroup = g.append('g').attr('class', 'influence')
  nodesById = Object.fromEntries(nodes.map(n => [n.id, n]))
  
  // Compute the link path
  const getLinkPath = (d) => {
    const sx = d.source.x, sy = d.source.y
    const tx = d.target.x, ty = d.target.y
    
    // Self-loop
    if (d.isSelfLoop) {
      // Self-loop: draw an arc that leaves the node and comes back
      const loopRadius = 30
      // Start at the right side of the node and loop around
      const x1 = sx + 8  // Start offset
      const y1 = sy - 4
      const x2 = sx + 8  // End offset
      const y2 = sy + 4
      // Draw the self-loop as an arc (sweep-flag=1 = clockwise)
      return `M${x1},${y1} A${loopRadius},${loopRadius} 0 1,1 ${x2},${y2}`
    }
    
    if (d.curvature === 0) {
      // Straight line
      return `M${sx},${sy} L${tx},${ty}`
    }
    
    // Curve control point - scaled by edge count and distance
    const dx = tx - sx, dy = ty - sy
    const dist = Math.sqrt(dx * dx + dy * dy)
    // Offset perpendicular to the link, proportional to distance, so the curve is clearly visible
    // More edges -> larger offset ratio
    const pairTotal = d.pairTotal || 1
    const offsetRatio = 0.25 + pairTotal * 0.05 // Base 25%, plus 5% per edge
    const baseOffset = Math.max(35, dist * offsetRatio)
    const offsetX = -dy / dist * d.curvature * baseOffset
    const offsetY = dx / dist * d.curvature * baseOffset
    const cx = (sx + tx) / 2 + offsetX
    const cy = (sy + ty) / 2 + offsetY
    
    return `M${sx},${sy} Q${cx},${cy} ${tx},${ty}`
  }
  
  // Compute the curve midpoint (for label placement)
  const getLinkMidpoint = (d) => {
    const sx = d.source.x, sy = d.source.y
    const tx = d.target.x, ty = d.target.y
    
    // Self-loop
    if (d.isSelfLoop) {
      // Self-loop label position: right of the node
      return { x: sx + 70, y: sy }
    }
    
    if (d.curvature === 0) {
      return { x: (sx + tx) / 2, y: (sy + ty) / 2 }
    }
    
    // Midpoint of the quadratic Bezier curve at t=0.5
    const dx = tx - sx, dy = ty - sy
    const dist = Math.sqrt(dx * dx + dy * dy)
    const pairTotal = d.pairTotal || 1
    const offsetRatio = 0.25 + pairTotal * 0.05
    const baseOffset = Math.max(35, dist * offsetRatio)
    const offsetX = -dy / dist * d.curvature * baseOffset
    const offsetY = dx / dist * d.curvature * baseOffset
    const cx = (sx + tx) / 2 + offsetX
    const cy = (sy + ty) / 2 + offsetY
    
    // Quadratic Bezier: B(t) = (1-t)²P0 + 2(1-t)tP1 + t²P2, t=0.5
    const midX = 0.25 * sx + 0.5 * cx + 0.25 * tx
    const midY = 0.25 * sy + 0.5 * cy + 0.25 * ty
    
    return { x: midX, y: midY }
  }
  
  maxFactWeight = Math.max(1, ...edges.map(kgWeight))
  const link = linkGroup.selectAll('path')
    .data(edges)
    .enter().append('path')
    .attr('stroke', '#8A8A8A')
    .attr('stroke-width', kgWidth)
    .attr('stroke-opacity', factOpacity)
    .attr('fill', 'none')
    .style('cursor', 'pointer')
    .on('click', (event, d) => {
      event.stopPropagation()
      // Reset previously selected edge styles
      resetLinkStyles()
      linkLabelBg.attr('fill', 'rgba(255,255,255,0.95)')
      linkLabels.attr('fill', '#6B6B6B')
      // Highlight the selected edge
      d3.select(event.target).attr('stroke', '#161616').attr('stroke-width', 3).attr('stroke-opacity', 1)
      
      selectedItem.value = {
        type: 'edge',
        data: d.rawData
      }
    })

  // Link labels background (white background for legibility)
  const linkLabelBg = linkGroup.selectAll('rect')
    .data(edges)
    .enter().append('rect')
    .attr('fill', 'rgba(255,255,255,0.95)')
    .attr('rx', 3)
    .attr('ry', 3)
    .style('cursor', 'pointer')
    .style('pointer-events', 'all')
    .style('display', showEdgeLabels.value ? 'block' : 'none')
    .on('click', (event, d) => {
      event.stopPropagation()
      resetLinkStyles()
      linkLabelBg.attr('fill', 'rgba(255,255,255,0.95)')
      linkLabels.attr('fill', '#6B6B6B')
      // Highlight the corresponding edge
      link.filter(l => l === d).attr('stroke', '#161616').attr('stroke-width', 3).attr('stroke-opacity', 1)
      d3.select(event.target).attr('fill', 'rgba(22, 22, 22, 0.06)')
      
      selectedItem.value = {
        type: 'edge',
        data: d.rawData
      }
    })

  // Link labels
  const linkLabels = linkGroup.selectAll('text')
    .data(edges)
    .enter().append('text')
    .text(d => d.name)
    .attr('font-size', '9px')
    .attr('fill', '#6B6B6B')
    .attr('text-anchor', 'middle')
    .attr('dominant-baseline', 'middle')
    .style('cursor', 'pointer')
    .style('pointer-events', 'all')
    .style('font-family', "'JetBrains Mono', monospace")
    .style('display', showEdgeLabels.value ? 'block' : 'none')
    .on('click', (event, d) => {
      event.stopPropagation()
      resetLinkStyles()
      linkLabelBg.attr('fill', 'rgba(255,255,255,0.95)')
      linkLabels.attr('fill', '#6B6B6B')
      // Highlight the corresponding edge
      link.filter(l => l === d).attr('stroke', '#161616').attr('stroke-width', 3).attr('stroke-opacity', 1)
      d3.select(event.target).attr('fill', '#161616')
      
      selectedItem.value = {
        type: 'edge',
        data: d.rawData
      }
    })
  
  // Keep references so label visibility can be toggled
  linkLabelsRef = linkLabels
  linkLabelBgRef = linkLabelBg
  linkSelRef = link

  // Nodes group
  const nodeGroup = g.append('g').attr('class', 'nodes')
  
  // Node circles
  const node = nodeGroup.selectAll('circle')
    .data(nodes)
    .enter().append('circle')
    .attr('r', 10)
    .attr('fill', d => getColor(d.type))
    .attr('stroke', '#fff')
    .attr('stroke-width', 2.5)
    .style('cursor', 'pointer')
    .call(d3.drag()
      .on('start', (event, d) => {
        // Only record the position; don't restart the simulation yet (distinguish click vs. drag)
        d.fx = d.x
        d.fy = d.y
        d._dragStartX = event.x
        d._dragStartY = event.y
        d._isDragging = false
      })
      .on('drag', (event, d) => {
        // Detect a real drag (movement beyond a threshold)
        const dx = event.x - d._dragStartX
        const dy = event.y - d._dragStartY
        const distance = Math.sqrt(dx * dx + dy * dy)
        
        if (!d._isDragging && distance > 3) {
          // Restart the simulation only once a real drag is detected
          d._isDragging = true
          userMoved = true
          simulation.alphaTarget(0.3).restart()
        }
        
        if (d._isDragging) {
          d.fx = event.x
          d.fy = event.y
        }
      })
      .on('end', (event, d) => {
        // Only cool the simulation down if a real drag happened
        if (d._isDragging) {
          simulation.alphaTarget(0)
        }
        d.fx = null
        d.fy = null
        d._isDragging = false
      })
    )
    .on('click', (event, d) => {
      event.stopPropagation()
      // Reset all node styles
      node.attr('stroke', '#fff').attr('stroke-width', 2.5)
      resetLinkStyles()
      // Highlight the selected node
      d3.select(event.target).attr('stroke', '#161616').attr('stroke-width', 4)
      // Highlight edges connected to this node
      link.filter(l => l.source.id === d.id || l.target.id === d.id)
        .attr('stroke', '#161616')
        .attr('stroke-width', 2.5)
        .attr('stroke-opacity', 0.8)
      
      // A simulated agent: focus it across the feed, run bar and inspector, which also
      // shows its graph profile. Other entities keep the details box here.
      const agentId = props.simulationId ? agentOfNode(d.rawData) : null
      if (agentId != null) {
        selectedItem.value = null
        setFocus(props.simulationId, {
          agentId: String(agentId), eventId: null, batchId: null,
          entity: { agentId: String(agentId), name: d.rawData?.name, summary: d.rawData?.summary, type: d.type, color: getColor(d.type) }
        })
      } else {
        selectedItem.value = { type: 'node', data: d.rawData, entityType: d.type, color: getColor(d.type) }
        applyAgentFocus()
      }
    })
    .on('mouseenter', (event, d) => {
      if (!selectedItem.value || selectedItem.value.data?.uuid !== d.rawData.uuid) {
        d3.select(event.target).attr('stroke', '#333').attr('stroke-width', 3)
      }
    })
    .on('mouseleave', (event, d) => {
      if (!selectedItem.value || selectedItem.value.data?.uuid !== d.rawData.uuid) {
        d3.select(event.target).attr('stroke', '#fff').attr('stroke-width', 2.5)
      }
    })

  // Node Labels
  nodeSelRef = node
  applyAgentFocus()

  const nodeLabels = nodeGroup.selectAll('text')
    .data(nodes)
    .enter().append('text')
    .text(d => d.name.length > 8 ? d.name.substring(0, 8) + '…' : d.name)
    .attr('font-size', '11px')
    .attr('fill', '#161616')
    .attr('font-weight', '500')
    .attr('dx', 14)
    .attr('dy', 4)
    .style('pointer-events', 'none')
    .style('font-family', "'Space Grotesk', system-ui, sans-serif")

  nodeLabelSelRef = nodeLabels
  influenceGroupRef = influenceGroup
  updateInfluence()

  const draw = () => {
    // Update link paths
    link.attr('d', d => getLinkPath(d))
    positionInfluence()
    
    // Update edge label positions (no rotation; horizontal text is easier to read)
    linkLabels.each(function(d) {
      const mid = getLinkMidpoint(d)
      d3.select(this)
        .attr('x', mid.x)
        .attr('y', mid.y)
        .attr('transform', '') // Remove rotation, keep horizontal
    })
    
    // Update edge label backgrounds
    linkLabelBg.each(function(d, i) {
      const mid = getLinkMidpoint(d)
      const textEl = linkLabels.nodes()[i]
      const bbox = textEl.getBBox()
      d3.select(this)
        .attr('x', mid.x - bbox.width / 2 - 4)
        .attr('y', mid.y - bbox.height / 2 - 2)
        .attr('width', bbox.width + 8)
        .attr('height', bbox.height + 4)
        .attr('transform', '') // Remove rotation
    })

    node
      .attr('cx', d => d.x)
      .attr('cy', d => d.y)

    nodeLabels
      .attr('x', d => d.x)
      .attr('y', d => d.y)
  }
  simulation.on('tick', draw)
  drawRef = draw
  simNodesRef = nodes

  // Settle most of the layout before the first paint, fit it to the pane, and fit once more
  // (animated) when the forces come to rest, unless the user has taken over the view
  userMoved = false
  simulation.tick(200)
  draw()
  fitToNodes(false)
  simulation.on('end', () => { if (!userMoved) fitToNodes(true) })

  // Clicking empty space (not a node, a shown link, an arrow or a label) deselects: the detail
  // panel closes and the shared focus clears. The click that ends a pan does not count: d3-zoom
  // cancels it, and the pointer's travel is checked too.
  let pressedAt = null
  svg.on('pointerdown.deselect', (event) => { pressedAt = [event.clientX, event.clientY] })
  svg.on('click', (event) => {
    if (event.defaultPrevented) return
    if (pressedAt && Math.hypot(event.clientX - pressedAt[0], event.clientY - pressedAt[1]) > 4) return
    closeDetailPanel()
    node.attr('stroke', '#fff').attr('stroke-width', 2.5)
    resetLinkStyles()
    linkLabelBg.attr('fill', 'rgba(255,255,255,0.95)')
    linkLabels.attr('fill', '#6B6B6B')
    setFocus(props.simulationId, { agentId: null, eventId: null, batchId: null, entity: null }, { open: false })
  })
}

// Fit the drawn graph to the pane's current size without rebuilding it. The nodes slide by
// half the change so the layout stays centred; a graph that could not be drawn yet is drawn now.
const fitSize = () => {
  if (!graphSvg.value || !props.graphData) return
  const { width, height } = measure()
  if (!width || !height) return
  if (pendingRender) { renderGraph(); return }
  if (!currentSimulation) return
  const dx = (width - size.width) / 2
  const dy = (height - size.height) / 2
  if (!dx && !dy) return
  size = { width, height }
  d3.select(graphSvg.value).attr('width', width).attr('height', height).attr('viewBox', `0 0 ${width} ${height}`)
  zoomRef?.extent([[0, 0], [width, height]])
  currentSimulation.force('center')?.x(width / 2).y(height / 2)
  currentSimulation.force('x')?.x(width / 2)
  currentSimulation.force('y')?.y(height / 2)
  for (const n of simNodesRef || []) {
    n.x += dx
    n.y += dy
    if (n.fx != null) n.fx += dx
    if (n.fy != null) n.fy += dy
  }
  drawRef?.()
  if (!userMoved) fitToNodes(false)
}
// One fit per frame, however many size changes a drag reports
const scheduleFit = () => {
  if (!fitFrame) fitFrame = requestAnimationFrame(() => { fitFrame = 0; fitSize() })
}

watch(() => props.graphData, () => {
  nextTick(renderGraph)
}, { deep: true })

// Watch the edge label toggle
watch(showEdgeLabels, () => applyStrength())

// The pane's own size is what matters (split handle, docked inspector, view mode); the window
// resize event stays as a fallback and for the synthetic events the layout code dispatches.
const handleResize = () => scheduleFit()

onMounted(() => {
  window.addEventListener('resize', handleResize)
  if (typeof ResizeObserver !== 'undefined' && graphContainer.value) {
    resizeObserver = new ResizeObserver(scheduleFit)
    resizeObserver.observe(graphContainer.value)
  }
  if (props.graphData) nextTick(renderGraph)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  resizeObserver?.disconnect()
  resizeObserver = null
  if (fitFrame) cancelAnimationFrame(fitFrame)
  if (currentSimulation) {
    currentSimulation.stop()
  }
})
</script>

<style scoped>
.graph-panel {
  position: relative;
  width: 100%;
  height: 100%;
  background-color: #FAFAFA;
  background-image: radial-gradient(#D0D0D0 1.5px, transparent 1.5px);
  background-size: 24px 24px;
  overflow: hidden;
  container-type: inline-size;
}

.panel-header {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  padding: 16px 20px;
  z-index: 10;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  background: linear-gradient(to bottom, rgba(255,255,255,0.95), rgba(255,255,255,0));
  pointer-events: none;
}

.header-tools {
  pointer-events: auto;
  display: flex;
  gap: 8px;
  align-items: center;
  margin-left: auto;
}

.tool-btn {
  width: 32px;
  height: 32px;
  padding: 0;
  border: 1px solid #E8E8E8;
  background: #FFF;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: #6B6B6B;
  transition: color 0.15s, border-color 0.15s;
}

.tool-btn:hover:not(:disabled) {
  color: #161616;
  border-color: #D7D7D7;
}

.tool-btn:disabled { cursor: default; }
.tool-btn:focus-visible { outline: 2px solid #161616; outline-offset: 2px; }

.icon-refresh.spinning {
  animation: spin 1s linear infinite;
}

@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }

/* Graph is updating live (building, or the simulation writes memory) */
.live-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #161616;
  animation: live-pulse 1.6s ease-in-out infinite;
}

@keyframes live-pulse { 0%, 100% { opacity: 0.2; } 50% { opacity: 1; } }

/* Links filter, edge labels and counts: one compact row in the header */
.link-controls {
  pointer-events: auto;
  display: flex;
  align-items: center;
  gap: 10px;
  height: 32px;
  padding: 0 10px 0 4px;
  background: #FFF;
  border: 1px solid #E8E8E8;
  border-radius: 6px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 10px;
  color: #6B6B6B;
  white-space: nowrap;
}

.seg { display: inline-flex; border: 1px solid #161616; }
.seg button {
  border: none;
  background: #FFF;
  color: #161616;
  min-width: 26px;
  height: 22px;
  padding: 0 6px;
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}
.seg button + button { border-left: 1px solid #161616; }
.seg button.on { background: #161616; color: #FFF; }
.seg button:not(.on):hover { background: #F2F2F2; }
.seg button:focus-visible { outline: 2px solid #161616; outline-offset: 2px; }

.switch {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  user-select: none;
}
.switch:hover { color: #161616; }
.switch input { position: absolute; opacity: 0; width: 1px; height: 1px; margin: 0; }
.switch .track {
  position: relative;
  width: 24px;
  height: 14px;
  border-radius: 7px;
  background: #D7D7D7;
  flex-shrink: 0;
  transition: background 0.15s;
}
.switch .track::before {
  content: '';
  position: absolute;
  top: 2px;
  left: 2px;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: #FFF;
  transition: transform 0.15s;
}
.switch input:checked + .track { background: #161616; }
.switch input:checked + .track::before { transform: translateX(10px); }
.switch input:checked ~ span:last-child { color: #161616; }
.switch input:focus-visible + .track { outline: 2px solid #161616; outline-offset: 2px; }

.count {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  height: 16px;
  padding-left: 10px;
  border-left: 1px solid #E8E8E8;
}
.count > span { display: inline-flex; align-items: center; gap: 5px; }
.l-know { display: inline-block; width: 12px; height: 2px; background: #8A8A8A; opacity: 0.45; }
/* weak to strong: the same black, fading in */
.l-inf { display: inline-block; width: 14px; height: 2px; background: linear-gradient(90deg, rgba(17,17,17,.12), #111); }

@container (max-width: 440px) {
  .count { display: none; }
}

@media (prefers-reduced-motion: reduce) {
  .live-dot { animation: none; opacity: 0.6; }
  .icon-refresh.spinning { animation: none; }
}

.graph-container {
  width: 100%;
  height: 100%;
}

.graph-view, .graph-svg {
  width: 100%;
  height: 100%;
  display: block;
}

.graph-state {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  text-align: center;
  color: #999;
}

.empty-icon {
  font-size: 48px;
  margin-bottom: 16px;
  opacity: 0.2;
}

.inf-pair { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 6px; }
.inf-pair button { border: 1px solid #000; background: #FFF; padding: 4px 8px; font: inherit; font-weight: 700; font-size: 13px; cursor: pointer; }
.inf-pair button:hover { background: #F2F2F2; }
.inf-arrow { color: #000; flex-shrink: 0; }
.inf-sum { font-size: 12px; color: #555; margin: 0 0 6px; }
.inf-actions { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 12px; }
.inf-chip { font-family: 'JetBrains Mono', monospace; font-size: 10px; border: 1px solid #BDBDBD; color: #333; padding: 1px 6px; }
.inf-dep { margin-bottom: 14px; }
.dep-bar { height: 8px; background: #F2F2F2; margin: 4px 0; }
.dep-bar i { display: block; height: 100%; background: #111; }
.dep-text { font-size: 12px; color: #444; }
.inf-row { width: 100%; display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 8px; align-items: center; border: none; border-top: 1px solid #F0F0F0;
  background: none; padding: 7px 0; font: inherit; font-size: 12px; text-align: left; cursor: pointer; }
.inf-row:hover .inf-text { text-decoration: underline; }
.inf-act { font-family: 'JetBrains Mono', monospace; font-size: 9px; background: #000; color: #FFF; padding: 1px 5px; text-transform: uppercase; }
.inf-text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #333; }

/* Detail Panel - Right Side */
.detail-panel {
  position: absolute;
  top: 64px;
  right: 20px;
  width: 320px;
  max-height: calc(100% - 84px);
  background: #FFF;
  border: 1px solid #E8E8E8;
  border-radius: 8px;
  box-shadow: 0 8px 32px rgba(0,0,0,0.08);
  overflow: hidden;
  font-family: 'Space Grotesk', system-ui, sans-serif;
  font-size: 13px;
  color: #161616;
  z-index: 20;
  display: flex;
  flex-direction: column;
}

.detail-panel-header {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  border-bottom: 1px solid #E8E8E8;
  flex-shrink: 0;
}

.detail-title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 600;
  color: #161616;
  font-size: 14px;
}

.detail-type-badge {
  flex-shrink: 0;
  max-width: 120px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  padding: 2px 8px;
  border-radius: 10px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 10px;
}

.detail-close {
  flex-shrink: 0;
  background: none;
  border: none;
  cursor: pointer;
  color: #6B6B6B;
  line-height: 1;
  display: inline-flex;
  align-items: center;
  padding: 0;
  transition: color 0.15s;
}

.detail-close:hover {
  color: #161616;
}

.detail-content {
  padding: 14px;
  overflow-y: auto;
  flex: 1;
}

.detail-row {
  margin-bottom: 10px;
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.detail-label {
  flex-shrink: 0;
  color: #6B6B6B;
  font-family: 'JetBrains Mono', monospace;
  font-size: 10px;
  min-width: 64px;
}

.detail-value {
  color: #161616;
  flex: 1;
  min-width: 0;
  word-break: break-word;
}

.detail-value.uuid-text {
  font-family: 'JetBrains Mono', monospace;
  font-size: 10px;
  color: #6B6B6B;
}

.detail-value.fact-text {
  line-height: 1.5;
  color: #444;
}

.detail-section {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid #E8E8E8;
}

.section-title {
  font-size: 12px;
  font-weight: 600;
  color: #6B6B6B;
  margin-bottom: 8px;
}

.properties-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.property-item {
  display: flex;
  gap: 8px;
}

.property-key {
  color: #888;
  font-weight: 500;
  min-width: 90px;
}

.property-value {
  color: #333;
  flex: 1;
}

.summary-text {
  line-height: 1.6;
  color: #444;
  font-size: 12px;
}

.labels-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.label-tag {
  display: inline-block;
  padding: 4px 12px;
  background: #F5F5F5;
  border: 1px solid #E0E0E0;
  border-radius: 16px;
  font-size: 11px;
  color: #555;
}

.episodes-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.episode-tag {
  display: inline-block;
  padding: 6px 10px;
  background: #F8F8F8;
  border: 1px solid #E8E8E8;
  border-radius: 6px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 10px;
  color: #666;
  word-break: break-all;
}

/* Edge relation header */
.edge-relation-header {
  background: #F5F5F5;
  padding: 10px 12px;
  border-radius: 6px;
  margin-bottom: 14px;
  font-size: 13px;
  font-weight: 500;
  color: #161616;
  line-height: 1.5;
  word-break: break-word;
}

.edge-relation-header .rel-arrow {
  vertical-align: -2px;
}

/* Loading spinner */
.loading-spinner {
  width: 40px;
  height: 40px;
  border: 3px solid #E0E0E0;
  border-top-color: #161616;
  border-radius: 50%;
  animation: spin 1s linear infinite;
  margin: 0 auto 16px;
}

/* Self-loop styles */
.self-loop-header {
  display: flex;
  align-items: center;
  gap: 8px;
  border: 1px solid #E8E8E8;
}

.self-loop-count {
  margin-left: auto;
  font-family: 'JetBrains Mono', monospace;
  font-size: 10px;
  color: #6B6B6B;
  background: #FFF;
  border: 1px solid #E8E8E8;
  padding: 1px 7px;
  border-radius: 10px;
}

.self-loop-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.self-loop-item {
  background: #FAFAFA;
  border: 1px solid #EAEAEA;
  border-radius: 8px;
}

.self-loop-item-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  background: #F5F5F5;
  cursor: pointer;
  transition: background 0.2s;
}

.self-loop-item-header:hover {
  background: #EEEEEE;
}

.self-loop-item.expanded .self-loop-item-header {
  background: #E8E8E8;
}

.self-loop-index {
  font-size: 10px;
  font-weight: 600;
  color: #888;
  background: #E0E0E0;
  padding: 2px 6px;
  border-radius: 4px;
}

.self-loop-name {
  font-size: 12px;
  font-weight: 500;
  color: #333;
  flex: 1;
}

.self-loop-toggle {
  width: 20px;
  height: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 14px;
  font-weight: 600;
  color: #888;
  background: #E0E0E0;
  border-radius: 4px;
  transition: all 0.2s;
}

.self-loop-item.expanded .self-loop-toggle {
  background: #D0D0D0;
  color: #666;
}

.self-loop-item-content {
  padding: 12px;
  border-top: 1px solid #EAEAEA;
}

.self-loop-item-content .detail-row {
  margin-bottom: 8px;
}

.self-loop-item-content .detail-label {
  font-size: 11px;
  min-width: 60px;
}

.self-loop-item-content .detail-value {
  font-size: 12px;
}

.self-loop-episodes {
  margin-top: 8px;
}

.episodes-list.compact {
  flex-direction: row;
  flex-wrap: wrap;
  gap: 4px;
}

.episode-tag.small {
  padding: 3px 6px;
  font-size: 9px;
}
</style>
