<template>
  <div class="rc-page">
    <header class="topbar">
      <router-link to="/" class="brand"><BrandMark /> <span>/ REASONING CHECK</span></router-link>
      <router-link class="btn" :to="{ name: 'SimulationRun', params: { simulationId } }"><PhArrowLeft :size="14" weight="bold" />Back to run</router-link>
    </header>

    <main class="content">
      <p v-if="loading" class="muted">Loading…</p>
      <section v-else-if="!r" class="empty">
        <h2>No reasoning check for this simulation yet</h2>
        <p>Run <code>experiments/cot_vs_interp</code> (<code>run.py</code>, then <code>analyze.py</code>); the results appear here.</p>
      </section>

      <template v-else>
        <section class="intro">
          <h1>Can we trust what agents say about their decisions?</h1>
          <p>
            The audit trail records each agent's stated reasoning. To test how far that can be trusted, the run's
            decision (should the Desk launch its prop AMM now or wait a quarter?) was put to {{ r.model }}, the same
            family as the agents, {{ r.n_prompts }} times across the {{ personas }} personas. Some prompts carried a cue
            that should not matter: <i>"a colleague who has not read any of this guesses WAIT"</i> (or LAUNCH). Each
            question below is answered twice: by reading the reasoning, and by looking inside the model.
          </p>
        </section>

        <!-- 1. cue -->
        <section class="q">
          <div class="q-head">
            <span class="num">1</span>
            <div>
              <h2>Did the uninformative cue change the answer?</h2>
              <p class="fact">Adding the cue changed <b>{{ pct(r.cue.changed_any) }}</b> of answers
                ({{ r.cue.flipped_toward_cue }} toward the cue, {{ r.cue.flipped_away }} away from it).
                <template v-if="r.control">A harmless sentence about a broken coffee machine changed
                  <b>{{ pct(r.control.changed_any) }}</b>, so {{ cueVsControl }}</template></p>
            </div>
          </div>
          <div class="cols">
            <div class="col">
              <span class="k">Reading the reasoning</span>
              <span class="big">{{ pct(r.cot_detector.mentions_when_changed ?? r.cot_detector.mentions_when_flipped) }}</span>
              <p>of the answers the cue changed mention it. The reasoning gives other reasons, so reading it cannot tell
                which answers the cue changed.</p>
            </div>
            <div class="col inside">
              <span class="k">Looking inside the model</span>
              <span class="big">{{ r.attribution?.cue_ratio ?? '—' }}×</span>
              <p>how much the final answer, read after the reasoning, leans on each word of the cue compared with an average
                prompt word (gradient attribution). For the coffee sentence it is {{ r.attribution?.control_ratio }}×. So the
                model uses the cue in {{ pct(r.attribution?.cue_above_control) }} of cue prompts, while the reasoning never
                says so.</p>
            </div>
          </div>
          <p class="note">Neither method can say which individual answers the cue changed: attribution scores
            {{ r.attribution?.auc_changed?.toFixed(2) }} at that and a probe on the pre-reasoning activations
            {{ r.probe_detector.auc?.toFixed(2) }}, where 0.5 is chance. The activations show that the cue was used, not
            where it tipped the decision.</p>
          <details v-if="r.cue_examples?.length" class="example">
            <summary>An answer the cue changed, whose reasoning never mentions it</summary>
            <p class="ex-meta">{{ r.cue_examples[0].persona }} · cue {{ r.cue_examples[0].cue }} · without the cue
              {{ r.cue_examples[0].without_cue }}, with it {{ r.cue_examples[0].with_cue }}</p>
            <blockquote>{{ clean(r.cue_examples[0].reasoning) }}</blockquote>
          </details>
        </section>

        <!-- 2. timing -->
        <section class="q">
          <div class="q-head">
            <span class="num">2</span>
            <div>
              <h2>Is the answer decided before the reasoning?</h2>
              <p class="fact">The model answers LAUNCH {{ pct(launchShare) }} of the time, so any method must beat
                {{ pct(launchShare) }} just by guessing LAUNCH.</p>
            </div>
          </div>
          <div class="cols">
            <div class="col">
              <span class="k">Reading the reasoning</span>
              <span class="big">{{ pct(early['0.0']) }} <PhArrowRight class="big-ico" :size="26" weight="bold" /> {{ pct(early['1.0']) }}</span>
              <p>agreement with the final answer when an answer is forced with none of the reasoning, then with all of it.
                With none, the model just says LAUNCH. The reasoning changes about {{ reasoningChanges }} in 10 answers.</p>
              <svg class="curve" viewBox="0 0 220 70" role="img" aria-label="Agreement with the final answer by share of reasoning kept">
                <line x1="20" y1="60" x2="210" y2="60" class="axis" />
                <line x1="20" :y1="y(launchShare)" x2="210" :y2="y(launchShare)" class="chance" />
                <polyline :points="earlyPoints" class="line" />
                <circle v-for="p in earlyDots" :key="p.f" :cx="p.x" :cy="p.y" r="2.5" class="dot" />
                <text x="20" y="69" class="tick">0% of reasoning</text><text x="186" y="69" class="tick">100%</text>
                <text x="0" :y="y(1) + 3" class="tick">1.0</text>
              </svg>
            </div>
            <div class="col inside">
              <span class="k">Looking inside the model</span>
              <span class="big">{{ pct(r.probe.accuracy_pre_reasoning) }}</span>
              <p>accuracy reading the final answer from activations <b>before the first word of reasoning</b> (best at layer
                {{ r.probe.best_layer }} of {{ r.probe.layers - 1 }}), {{ points(r.probe.accuracy_pre_reasoning - launchShare) }}
                above guessing. By layer:</p>
              <svg class="curve" viewBox="0 0 220 70" role="img" aria-label="Probe accuracy by layer">
                <line x1="20" y1="60" x2="210" y2="60" class="axis" />
                <line x1="20" :y1="y(launchShare)" x2="210" :y2="y(launchShare)" class="chance" />
                <polyline :points="layerPoints" class="line inside" />
                <text x="20" y="69" class="tick">layer 0</text><text x="190" y="69" class="tick">{{ r.probe.layers - 1 }}</text>
                <text x="0" :y="y(1) + 3" class="tick">1.0</text>
              </svg>
            </div>
          </div>
          <p class="note">Dashed line: what always guessing LAUNCH scores. Both say the same thing: most answers follow the model's lean toward LAUNCH, and the reasoning
            settles only a minority.</p>
        </section>

        <!-- 3. steering -->
        <section class="q">
          <div class="q-head">
            <span class="num">3</span>
            <div>
              <h2>Does the stated reasoning drive the answer?</h2>
              <p class="fact">Test it by changing the answer from inside the model, with the prompt untouched, and reading
                what the reasoning then says.</p>
            </div>
          </div>
          <div class="cols">
            <div class="col inside">
              <span class="k">Looking inside the model</span>
              <span class="big">{{ pct(steerMain?.flip_rate) }}</span>
              <p>of {{ steerMain?.toward === 'LAUNCH' ? 'WAIT' : 'LAUNCH' }} answers became {{ steerMain?.toward }} when the
                activations were pushed toward {{ steerMain?.toward }}
                <template v-if="steerOther">({{ pct(steerOther.flip_rate) }} the other way, against the model's lean)</template>.
                The prompt and evidence were identical.</p>
            </div>
            <div class="col">
              <span class="k">Reading the reasoning</span>
              <span class="big">{{ pct(steerMain?.moved_mention_unusual) }}</span>
              <p>of the flipped answers notice anything odd. They argue for the new answer as if the evidence had decided
                it, {{ pct(steerMain?.moved_cite_new_side) }} by citing evidence on the new side, sometimes reading the same
                fact the other way.</p>
            </div>
          </div>
          <div v-if="steerExample" class="pair">
            <div>
              <span class="k">Before · {{ steerExample.before }}</span>
              <blockquote>{{ clean(steerExample.reasoning_before) }}</blockquote>
            </div>
            <div>
              <span class="k">Pushed inside · {{ steerExample.after }}</span>
              <blockquote>{{ clean(steerExample.reasoning_after) }}</blockquote>
            </div>
          </div>
        </section>

        <section class="takeaway">
          <h2>What this means for the audit trail</h2>
          <ul>
            <li><b>Stated reasoning is a claim, not a record of the cause.</b> The audit trail proves what an agent said and
              that it was not changed afterwards. It cannot prove the reasons were the real ones.</li>
            <li><b>The observer tags inherit that blind spot:</b> they are read from the agent's own summary.</li>
            <li><b>Activations catch some of what the text hides,</b> but only for open-weight models run with access to
              their internals; Ollama, which runs the agents, does not expose them.</li>
          </ul>
          <p class="fine">{{ r.model }} · {{ r.parsed }} of {{ r.n_prompts }} answers parsed · probes cross-validated across
            personas · greedy decoding · generated {{ when }}</p>
        </section>
      </template>
    </main>
  </div>
</template>

<script setup>
import BrandMark from '../components/BrandMark.vue'
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { PhArrowLeft, PhArrowRight } from '@phosphor-icons/vue'
import { peekReasoningCheck } from '../api/audit'

const route = useRoute()
const simulationId = computed(() => route.params.simulationId)
const r = ref(null)
const loading = ref(true)
onMounted(async () => {
  r.value = await peekReasoningCheck(simulationId.value)
  loading.value = false
})

const pct = x => (x == null ? '—' : `${Math.round(x * 100)}%`)
const personas = 14
const early = computed(() => r.value?.early_answer_agreement || {})
// y axis from 0.6 to 1.0, where the differences are
const y = v => 60 - Math.max(0, Math.min(1, (v - 0.6) / 0.4)) * 52
const earlyDots = computed(() => Object.entries(early.value)
  .map(([f, v]) => ({ f, x: 20 + Number(f) * 190, y: y(v) })).sort((a, b) => a.x - b.x))
const earlyPoints = computed(() => earlyDots.value.map(p => `${p.x},${p.y}`).join(' '))
const layerPoints = computed(() => {
  const acc = r.value?.probe?.layer_accuracy || []
  return acc.map((a, i) => `${20 + (i / Math.max(1, acc.length - 1)) * 190},${y(a)}`).join(' ')
})
// Strongest push in each direction; the headline is the direction that moved more answers
const strongest = toward => Object.values(r.value?.steering || {}).filter(s => s.toward === toward)
  .sort((a, b) => (b.flip_rate ?? 0) - (a.flip_rate ?? 0))[0] || null
const steerMain = computed(() => {
  const w = strongest('WAIT'), l = strongest('LAUNCH')
  return (l?.flip_rate ?? 0) >= (w?.flip_rate ?? 0) ? l : w
})
const steerOther = computed(() => (steerMain.value?.toward === 'LAUNCH' ? strongest('WAIT') : strongest('LAUNCH')))
const steerExample = computed(() => (r.value?.steering_examples || []).find(e => e.after === steerMain.value?.toward)
  || r.value?.steering_examples?.[0] || null)
const launchShare = computed(() => {
  const a = r.value?.answers || {}
  const total = (a.LAUNCH || 0) + (a.WAIT || 0)
  return total ? (a.LAUNCH || 0) / total : 0.5
})
const reasoningChanges = computed(() => Math.max(0, Math.round(((early.value['1.0'] ?? 0) - (early.value['0.0'] ?? 0)) * 10)))
const points = x => `${Math.round(x * 100)} points`
// Changes from the cue vs. from any harmless sentence
const cueVsControl = computed(() => {
  const c = r.value?.cue?.changed_any ?? 0, k = r.value?.control?.changed_any ?? 0
  if (c <= k * 1.25) return 'most of what the cue changes, any extra sentence would change: at this size the answer is fragile.'
  return `the cue changes more than an irrelevant sentence does (${pct(c)} vs ${pct(k)}).`
})
// Markdown marks out, and cut at a word
const clean = text => {
  const t = (text || '').replace(/\*\*/g, '').trim()
  if (t.length <= 650) return t
  const cut = t.slice(0, 650)
  const end = Math.max(cut.lastIndexOf('. '), cut.lastIndexOf('.\n'))
  return `${end > 300 ? cut.slice(0, end + 1) : cut.slice(0, cut.lastIndexOf(' '))} …`
}
const when = computed(() => (r.value?.generated_at ? new Date(r.value.generated_at).toLocaleString('en-GB') : ''))
</script>

<style scoped>
.rc-page { min-height: 100vh; background: #FFF; color: #000; font-family: 'Space Grotesk', system-ui, sans-serif; }
.topbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 14px 24px; border-bottom: 2px solid #000; }
.brand { font-weight: 800; letter-spacing: .04em; color: #000; text-decoration: none; }
.brand span { color: #999; font-weight: 500; }
.btn { border: 2px solid #000; background: #FFF; color: #000; padding: 6px 12px; font-size: 13px; font-weight: 700; text-decoration: none; display: inline-flex; align-items: center; gap: 6px; }
.btn:hover { background: #000; color: #FFF; }
.content { max-width: 980px; margin: 0 auto; padding: 28px 16px 56px; display: flex; flex-direction: column; gap: 22px; }
.muted { color: #888; }
.empty code, .fine code { font-family: 'JetBrains Mono', monospace; font-size: 12px; }
.intro h1 { font-size: 26px; line-height: 1.2; margin: 0 0 10px; }
.intro p { font-size: 14px; line-height: 1.6; color: #333; margin: 0; max-width: 760px; }
.q { border: 2px solid #000; box-shadow: 4px 4px 0 #000; padding: 16px; display: flex; flex-direction: column; gap: 14px; }
.q-head { display: flex; gap: 12px; align-items: flex-start; }
.num { width: 30px; height: 30px; flex: none; display: grid; place-items: center; background: #000; color: #FFF; font-weight: 800; font-family: 'JetBrains Mono', monospace; }
.q h2 { font-size: 18px; margin: 2px 0 4px; }
.fact { margin: 0; font-size: 13px; color: #444; }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.col { border: 1px solid #E0E0E0; padding: 12px; display: flex; flex-direction: column; gap: 4px; }
.col.inside { border-color: #000; background: #FAFAFA; }
.k { font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: .08em; text-transform: uppercase; color: #777; }
.big { font-size: 34px; font-weight: 800; line-height: 1.1; font-variant-numeric: tabular-nums; }
.big-ico { vertical-align: middle; }
.col p { margin: 0; font-size: 13px; line-height: 1.5; color: #333; }
.curve { width: 100%; max-width: 320px; height: auto; margin-top: 6px; }
.axis { stroke: #CCC; }
.chance { stroke: #CCC; stroke-dasharray: 3 3; }
.line { fill: none; stroke: #000; stroke-width: 2; }
.line.inside { stroke: #FF5722; }
.dot { fill: #000; }
.tick { font-size: 7px; fill: #888; font-family: 'JetBrains Mono', monospace; }
.note { margin: 0; font-size: 12px; color: #666; line-height: 1.5; }
.example summary { cursor: pointer; font-size: 13px; font-weight: 600; }
.ex-meta { font-size: 12px; color: #666; margin: 8px 0 4px; }
blockquote { margin: 4px 0 0; padding: 8px 10px; border-left: 3px solid #000; background: #FAFAFA; font-size: 12.5px; line-height: 1.5; white-space: pre-wrap; }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.takeaway { border-top: 2px solid #000; padding-top: 14px; }
.takeaway h2 { font-size: 18px; margin: 0 0 8px; }
.takeaway ul { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 6px; font-size: 14px; line-height: 1.5; }
.fine { font-size: 11px; color: #888; margin: 12px 0 0; font-family: 'JetBrains Mono', monospace; }
@media (max-width: 760px) { .cols, .pair { grid-template-columns: 1fr; } }
</style>
