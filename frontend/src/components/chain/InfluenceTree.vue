<template>
  <ul class="influence-tree" :class="{ root: depth === 0, flat }">
    <li v-for="node in nodes" :key="node.id">
      <div class="row" :class="{ on: node.id === focus.eventId }">
        <template v-if="!flat">
          <button v-if="node.children.length" type="button" class="twisty" :aria-expanded="isOpen(node)" :aria-label="isOpen(node) ? 'Collapse' : 'Expand'" @click="toggle(node)">
            <PhCaretDown v-if="isOpen(node)" :size="11" weight="bold" /><PhCaretRight v-else :size="11" weight="bold" />
          </button>
          <span v-else class="twisty leaf"><PhDot :size="14" weight="bold" /></span>
        </template>
        <button type="button" class="who" :title="`Focus ${trail.agentName(node.decision.agent_id)}`" @click="focusAgent(node.decision.agent_id)">
          {{ trail.agentName(node.decision.agent_id) }}
        </button>
        <button type="button" class="what" :title="`${actionWord(node.decision.action)}: ${node.decision.decision_summary || ''}`"
                @click="setFocus(simulationId, { eventId: node.id })">
          <component :is="actionIcon(node.decision.action)" class="act" :size="13" />
          <span class="txt">{{ node.decision.decision_summary }}</span>
        </button>
        <span v-if="node.reach" class="reach mono" :title="`${node.reach} reactions downstream from ${node.agents} other agent${node.agents === 1 ? '' : 's'}`">
          <PhArrowElbowDownRight :size="10" />{{ node.reach }}
        </span>
      </div>
      <InfluenceTree v-if="!flat && isOpen(node) && node.children.length" :simulation-id="simulationId" :roots="node.children.map(c => c.id)"
                     :depth="depth + 1" :max-depth="maxDepth" />
    </li>
  </ul>
</template>

<script>
import {
  PhArrowsClockwise, PhChatCircle, PhDotOutline, PhHeart, PhMagnifyingGlass, PhMicrophone, PhMinus, PhNotePencil, PhQuotes,
  PhRepeat, PhSpeakerHigh, PhSpeakerSlash, PhThumbsDown, PhTrendUp, PhUserMinus, PhUserPlus
} from '@phosphor-icons/vue'

// One icon and one word per agent action, shared by the inspector's lists.
const ACTIONS = {
  CREATE_POST: [PhNotePencil, 'post'], CREATE_COMMENT: [PhChatCircle, 'comment'], QUOTE_POST: [PhQuotes, 'quote'],
  REPOST: [PhRepeat, 'repost'], LIKE_POST: [PhHeart, 'like'], LIKE_COMMENT: [PhHeart, 'like'],
  DISLIKE_POST: [PhThumbsDown, 'dislike'], DISLIKE_COMMENT: [PhThumbsDown, 'dislike'], FOLLOW: [PhUserPlus, 'follow'],
  UNFOLLOW: [PhUserMinus, 'unfollow'], MUTE: [PhSpeakerSlash, 'mute'], UNMUTE: [PhSpeakerHigh, 'unmute'],
  SEARCH_POSTS: [PhMagnifyingGlass, 'search'], SEARCH_USER: [PhMagnifyingGlass, 'search'], TREND: [PhTrendUp, 'trends'],
  REFRESH: [PhArrowsClockwise, 'refresh'], DO_NOTHING: [PhMinus, 'nothing'], INTERVIEW: [PhMicrophone, 'interview']
}
export const actionIcon = a => ACTIONS[a]?.[0] || PhDotOutline
export const actionWord = a => ACTIONS[a]?.[1] || (a || '').replace(/_/g, ' ').toLowerCase()
</script>

<script setup>
import { computed, reactive } from 'vue'
import { PhArrowElbowDownRight, PhCaretDown, PhCaretRight, PhDot } from '@phosphor-icons/vue'
import { focusOf, setFocus, useAuditTrail } from '../../composables/auditTrail'

defineOptions({ name: 'InfluenceTree' })

// Who a decision affected: its reactions, their reactions, and so on. Branches that
// reached the most agents come first; each row opens the decision or focuses the agent.
// `flat` draws the roots only, as one compact row each.
const props = defineProps({
  simulationId: { type: String, required: true },
  roots: { type: Array, required: true }, // decision event ids at this level
  depth: { type: Number, default: 0 },
  maxDepth: { type: Number, default: 5 },
  flat: Boolean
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
    const children = !props.flat && props.depth + 1 < props.maxDepth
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
</script>

<style scoped>
.influence-tree { list-style: none; margin: 0; padding: 0 0 0 16px; font-family: 'Space Grotesk', system-ui, sans-serif; color: #161616; }
.influence-tree.root { padding-left: 0; }
.influence-tree li { position: relative; }
.mono { font-family: 'JetBrains Mono', monospace; }
/* tree connectors */
.influence-tree:not(.root) > li::before { content: ''; position: absolute; left: -10px; top: 0; bottom: 0; border-left: 1px solid #D7D7D7; }
.influence-tree:not(.root) > li:last-child::before { bottom: auto; height: 15px; }
.influence-tree:not(.root) > li::after { content: ''; position: absolute; left: -10px; top: 15px; width: 9px; border-top: 1px solid #D7D7D7; }
.row { display: grid; grid-template-columns: 14px auto minmax(0, 1fr) auto; align-items: center; gap: 7px; padding: 5px 6px; border-radius: 6px; min-height: 30px; }
.flat .row { grid-template-columns: minmax(0, 120px) minmax(0, 1fr) auto; }
.flat > li + li { border-top: 1px solid #F0F0F0; }
.row:hover { background: #F7F7F7; }
.row.on { background: #FBEEE7; box-shadow: inset 2px 0 0 #D4531F; }
.twisty { border: none; background: none; padding: 0; color: #6B6B6B; cursor: pointer; width: 14px; display: flex; align-items: center; justify-content: center; }
.twisty.leaf { cursor: default; color: #D7D7D7; }
.who { border: none; background: none; padding: 0; font: inherit; font-size: 12px; font-weight: 600; color: #161616; cursor: pointer; white-space: nowrap; max-width: 130px; overflow: hidden; text-overflow: ellipsis; text-align: left; }
.who:hover { text-decoration: underline; }
.what { display: flex; align-items: center; gap: 6px; min-width: 0; border: none; background: none; padding: 0; font: inherit; cursor: pointer; text-align: left; color: inherit; }
.what:hover .txt { color: #161616; }
.act { flex: none; color: #6B6B6B; }
.txt { font-size: 12px; line-height: 1.4; color: #555; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.reach { flex: none; display: inline-flex; align-items: center; gap: 2px; font-size: 10.5px; font-weight: 600; color: #161616; white-space: nowrap; }
.reach svg { color: #A3A3A3; }
</style>
