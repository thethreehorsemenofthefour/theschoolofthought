<template>
  <ul class="influence-tree" :class="{ root: depth === 0 }">
    <li v-for="node in nodes" :key="node.id" :class="{ open: isOpen(node) }">
      <div class="row" :class="{ on: node.id === focus.eventId }">
        <button v-if="node.children.length" type="button" class="twisty" :aria-expanded="isOpen(node)" @click="toggle(node)">
          {{ isOpen(node) ? '▾' : '▸' }}
        </button>
        <span v-else class="twisty leaf">·</span>
        <button type="button" class="who" title="Focus this agent" @click="focusAgent(node.decision.agent_id)">
          {{ trail.agentName(node.decision.agent_id) }}
        </button>
        <button type="button" class="what" title="Open this decision" @click="setFocus(simulationId, { eventId: node.id })">
          <span class="act">{{ actionWord(node.decision.action) }}</span>
          <span class="txt">{{ node.decision.decision_summary }}</span>
        </button>
        <span v-if="node.reach" class="reach" :title="`${node.reach} reactions downstream from ${node.agents} other agents`">
          {{ node.reach }} ↳ {{ node.agents }} agent{{ node.agents === 1 ? '' : 's' }}
        </span>
      </div>
      <InfluenceTree v-if="isOpen(node) && node.children.length" :simulation-id="simulationId" :roots="node.children.map(c => c.id)"
                     :depth="depth + 1" :max-depth="maxDepth" />
    </li>
  </ul>
</template>

<script setup>
import { computed, reactive } from 'vue'
import { focusOf, setFocus, useAuditTrail } from '../../composables/auditTrail'

defineOptions({ name: 'InfluenceTree' })

// Who a decision affected: its reactions, their reactions, and so on. Branches that
// reached the most agents come first; each row opens the decision or focuses the agent.
const props = defineProps({
  simulationId: { type: String, required: true },
  roots: { type: Array, required: true }, // decision event ids at this level
  depth: { type: Number, default: 0 },
  maxDepth: { type: Number, default: 5 }
})
const trail = useAuditTrail(computed(() => props.simulationId))
const focus = computed(() => focusOf(props.simulationId))
const reactions = computed(() => trail.data.value?.influence?.reactions || {})
const opened = reactive({})

// Downstream size of a decision: reactions below it, and how many distinct other agents.
function measure (id, seen = new Set()) {
  if (seen.has(id)) return { reach: 0, agents: new Set() }
  seen.add(id)
  const author = trail.index.value.byId.get(id)?.agent_id
  let reach = 0
  const agents = new Set()
  for (const child of reactions.value[id] || []) {
    const d = trail.index.value.byId.get(child)
    if (!d) continue
    reach += 1
    if (d.agent_id !== author) agents.add(d.agent_id)
    const sub = measure(child, seen)
    reach += sub.reach
    sub.agents.forEach(a => { if (a !== author) agents.add(a) })
  }
  return { reach, agents }
}

const nodes = computed(() => props.roots
  .map(id => {
    const decision = trail.index.value.byId.get(id)
    if (!decision) return null
    const { reach, agents } = measure(id)
    const children = props.depth + 1 < props.maxDepth
      ? (reactions.value[id] || []).filter(c => trail.index.value.byId.get(c)).map(c => ({ id: c, reach: measure(c).reach }))
        .sort((a, b) => b.reach - a.reach)
      : []
    return { id, decision, reach, agents: agents.size, children }
  })
  .filter(Boolean)
  .sort((a, b) => b.reach - a.reach))

// The first level opens by default; deeper levels open on click.
const isOpen = node => opened[node.id] ?? props.depth === 0
const toggle = node => { opened[node.id] = !isOpen(node) }
const focusAgent = id => setFocus(props.simulationId, { agentId: String(id), eventId: null, batchId: null })

const WORDS = { CREATE_POST: 'post', CREATE_COMMENT: 'comment', QUOTE_POST: 'quote', REPOST: 'repost', LIKE_POST: 'like',
  LIKE_COMMENT: 'like', DISLIKE_POST: 'dislike', FOLLOW: 'follow', MUTE: 'mute', INTERVIEW: 'interview' }
const actionWord = a => WORDS[a] || (a || '').toLowerCase()
</script>

<style scoped>
.influence-tree { list-style: none; margin: 0; padding: 0 0 0 16px; font-family: 'Space Grotesk', system-ui, sans-serif; }
.influence-tree.root { padding-left: 0; }
.influence-tree li { position: relative; }
/* tree connectors */
.influence-tree:not(.root) > li::before { content: ''; position: absolute; left: -10px; top: 0; bottom: 0; border-left: 1px solid #CFCFCF; }
.influence-tree:not(.root) > li:last-child::before { bottom: auto; height: 15px; }
.influence-tree:not(.root) > li::after { content: ''; position: absolute; left: -10px; top: 15px; width: 9px; border-top: 1px solid #CFCFCF; }
.row { display: grid; grid-template-columns: 14px auto minmax(0, 1fr) auto; align-items: center; gap: 6px; padding: 4px 4px; border-radius: 2px; }
.row:hover { background: #FAFAFA; }
.row.on { background: #FFF3EE; }
.twisty { border: none; background: none; padding: 0; font-size: 11px; color: #777; cursor: pointer; width: 14px; text-align: center; }
.twisty.leaf { cursor: default; color: #CCC; }
.who { border: none; background: none; padding: 0; font: inherit; font-size: 12px; font-weight: 700; cursor: pointer; white-space: nowrap; max-width: 130px; overflow: hidden; text-overflow: ellipsis; }
.who:hover { text-decoration: underline; }
.what { display: flex; align-items: center; gap: 6px; min-width: 0; border: none; background: none; padding: 0; font: inherit; cursor: pointer; text-align: left; }
.what:hover .txt { text-decoration: underline; }
.act { flex: none; font-family: 'JetBrains Mono', monospace; font-size: 9px; text-transform: uppercase; background: #000; color: #FFF; padding: 1px 5px; }
.txt { font-size: 12px; color: #444; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.reach { flex: none; font-family: 'JetBrains Mono', monospace; font-size: 10px; color: #666; white-space: nowrap; }
</style>
