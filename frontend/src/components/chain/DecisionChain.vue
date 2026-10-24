<template>
  <div ref="root" class="decision-chain" :class="[direction, { compact }]">
    <div v-if="direction === 'vertical' && !compact" class="genesis">
      <span class="g-dot"></span><span>start of this agent's {{ platformLabel }} chain</span>
    </div>
    <template v-for="(d, i) in decisions" :key="d.event_id">
      <div v-if="i > 0 || (direction === 'vertical' && !compact)" class="link" aria-hidden="true"><span></span></div>
      <button type="button" class="node" :class="[d.block?.state || 'pending', { selected: d.event_id === selectedId }]"
              :title="`${d.action} · round ${d.round}\n${d.decision_summary || ''}`" @click="$emit('select', d.event_id)">
        <div class="top">
          <span class="h">#{{ indexOffset + i + 1 }}</span>
          <span class="act">{{ shortAction(d.action) }}</span>
          <span class="r">R{{ d.round }}</span>
          <i class="dot" :class="d.block?.state || 'pending'"></i>
        </div>
        <p v-if="!compact" class="sum">{{ d.decision_summary }}</p>
        <div class="bottom">
          <StanceMeter v-if="d.annotation" compact :value="d.annotation.stance" />
          <span v-else class="muted">untagged</span>
          <span v-if="!compact" class="anchor mono">{{ d.block ? `in block #${pad(d.block.index)}` : 'sealing…' }}</span>
        </div>
        <div v-if="!compact" class="hashes mono">
          <span :title="d.event_id">id {{ short(d.event_id) }}</span>
          <span v-if="d.previous_id" :title="d.previous_id">prev {{ short(d.previous_id) }}</span>
        </div>
      </button>
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import StanceMeter from './StanceMeter.vue'

// An agent's decisions drawn as hash-linked blocks, like the audit chain itself.
const props = defineProps({
  decisions: { type: Array, required: true },
  direction: { type: String, default: 'vertical' }, // vertical | horizontal
  compact: Boolean,
  selectedId: { type: String, default: null },
  indexOffset: { type: Number, default: 0 },
  platform: { type: String, default: '' }
})
defineEmits(['select'])
const root = ref(null)

const platformLabel = computed(() => ({ twitter: 'Info Plaza', reddit: 'Topic Community' }[props.platform] || ''))
const pad = n => String(n).padStart(3, '0')
const short = s => (s && s.length > 12 ? `${s.slice(0, 6)}…${s.slice(-4)}` : s || '')
const shortAction = a => ({ CREATE_POST: 'POST', CREATE_COMMENT: 'COMMENT', QUOTE_POST: 'QUOTE', LIKE_POST: 'LIKE', LIKE_COMMENT: 'LIKE', DISLIKE_POST: 'DISLIKE', DO_NOTHING: 'IDLE' }[a] || a)

// Horizontal chains open scrolled to the newest block.
async function toEnd () {
  await nextTick()
  if (props.direction === 'horizontal' && root.value) root.value.scrollLeft = root.value.scrollWidth
}
onMounted(toEnd)
watch(() => props.decisions.length, toEnd)
</script>

<style scoped>
.decision-chain { display: flex; font-family: 'Space Grotesk', system-ui, sans-serif; }
.decision-chain.vertical { flex-direction: column; align-items: stretch; }
.decision-chain.horizontal { flex-direction: row; align-items: center; overflow-x: auto; padding: 2px 4px 8px 2px; scrollbar-width: thin; }
.mono { font-family: 'JetBrains Mono', monospace; }
.muted { color: #999; font-size: 10px; }

/* genesis cap */
.genesis { display: flex; align-items: center; gap: 8px; font-family: 'JetBrains Mono', monospace; font-size: 10px; color: #888; text-transform: uppercase; letter-spacing: .06em; padding-left: 10px; }
.g-dot { width: 12px; height: 12px; border: 2px solid #000; border-radius: 50%; background: #FFF; }

/* the chain links: two interlocking rings on a bar */
.link { flex: none; display: flex; align-items: center; justify-content: center; }
.link span { display: block; position: relative; background: #000; }
.link span::before, .link span::after { content: ''; position: absolute; border: 2px solid #000; border-radius: 6px; background: #FFF; }
.vertical .link { height: 30px; padding-left: 14px; justify-content: flex-start; }
.vertical .link span { width: 3px; height: 100%; }
.vertical .link span::before, .vertical .link span::after { left: -6px; width: 11px; height: 12px; }
.vertical .link span::before { top: 3px; }
.vertical .link span::after { bottom: 3px; }
.horizontal .link { width: 26px; }
.horizontal .link span { height: 3px; width: 100%; }
.horizontal .link span::before, .horizontal .link span::after { top: -6px; width: 10px; height: 9px; }
.horizontal .link span::before { left: 2px; }
.horizontal .link span::after { right: 2px; }

/* blocks */
.node {
  flex: none; display: flex; flex-direction: column; gap: 6px; text-align: left; font: inherit; color: #000; cursor: pointer;
  border: 2px solid #000; background: #FFF; box-shadow: 4px 4px 0 #000; padding: 9px 10px;
  transition: transform .12s ease, box-shadow .12s ease, border-color .12s ease;
}
.horizontal .node { width: 128px; padding: 7px 8px; gap: 5px; box-shadow: 3px 3px 0 #000; }
.node.pending { border-style: dashed; box-shadow: 4px 4px 0 #BDBDBD; }
.node:hover { transform: translate(-1px, -1px); border-color: #FF5722; box-shadow: 5px 5px 0 #FF5722; }
.node.selected { border-color: #FF5722; box-shadow: 4px 4px 0 #FF5722; }
.node:focus-visible { outline: 2px solid #FF5722; outline-offset: 2px; }
.top { display: flex; align-items: center; gap: 6px; }
.h { font-family: 'JetBrains Mono', monospace; font-weight: 800; font-size: 13px; }
.act { font-family: 'JetBrains Mono', monospace; font-size: 9px; background: #000; color: #FFF; padding: 1px 5px; }
.r { font-family: 'JetBrains Mono', monospace; font-size: 10px; color: #666; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #BDBDBD; margin-left: auto; flex: none; }
.dot.finalized { background: #4CAF50; }
.sum { font-size: 12px; line-height: 1.4; color: #333; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; margin: 0; }
.bottom { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.anchor { font-size: 10px; color: #FF5722; }
.hashes { display: flex; justify-content: space-between; gap: 8px; font-size: 9px; color: #999; border-top: 1px dashed #E0E0E0; padding-top: 5px; }
@media (prefers-reduced-motion: reduce) { .node { transition: none; } }
</style>
