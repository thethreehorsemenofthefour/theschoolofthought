<template>
  <!-- /2 Split: the heading and its settings on the left, a bare writing surface on the right -->
  <div class="sot l2">
    <LandingNav sticky />
    <main class="main">
      <div class="left">
        <h1 class="h1">Rehearse a decision<br><em>before you make it.</em></h1>
        <div class="controls">
          <ModelSwitch look="text" :models="models" :switching="switching" @choose="chooseProfile" />
          <Attachments look="text" label="Attach files" :files="files" @add="addFiles" @remove="removeFile" />
        </div>
      </div>
      <form
        class="right"
        :class="{ over: dragOver, invalid: !!error }"
        novalidate
        @submit.prevent="submit"
        @dragover.prevent="dragOver = true"
        @dragleave.prevent="dragOver = false"
        @drop.prevent="onDrop"
      >
        <textarea
          ref="promptEl"
          v-model="prompt"
          rows="4"
          :maxlength="MAX_PROMPT"
          placeholder="What are you deciding?"
          aria-label="What are you deciding?"
          :aria-invalid="!!error"
          @input="onInput"
          @keydown="onKey"
        ></textarea>
        <div class="foot">
          <p v-if="error" class="err" role="alert">{{ error }}</p>
          <span class="grow"></span>
          <button type="submit" class="go" :disabled="!canSubmit">
            Continue
            <PhCircleNotch v-if="busy" class="spin" :size="16" />
            <PhArrowRight v-else class="arrow" :size="16" />
          </button>
        </div>
      </form>
    </main>
    <section id="history" class="hist"><HistoryDatabase /></section>
  </div>
</template>

<script setup>
import { PhArrowRight, PhCircleNotch } from '@phosphor-icons/vue'
import HistoryDatabase from '../../components/HistoryDatabase.vue'
import LandingNav from '../../components/landing/LandingNav.vue'
import ModelSwitch from '../../components/landing/ModelSwitch.vue'
import Attachments from '../../components/landing/Attachments.vue'
import { useLandingCompose } from '../../composables/landingCompose'
import './tokens.css'

const {
  MAX_PROMPT, prompt, error, busy, promptEl, files, dragOver, models, switching, canSubmit,
  onInput, onKey, addFiles, removeFile, onDrop, submit, chooseProfile
} = useLandingCompose()
</script>

<style scoped>
.main {
  max-width: 1320px; margin: 0 auto; padding: 11vh 40px 120px;
  display: grid; grid-template-columns: 5fr 7fr; gap: 72px; align-items: start;
}
.h1 {
  font: 500 clamp(44px, 5.4vw, 76px)/0.98 var(--sans); letter-spacing: -0.045em;
}
.h1 em { font-style: normal; color: var(--muted); }
.controls { display: flex; flex-wrap: wrap; align-items: center; gap: 28px; margin-top: 40px; }

.right { border-bottom: 2px solid var(--ink); transition: background 0.2s; padding-top: 6px; }
.right.over { background: var(--accent-soft); }
.right.invalid { border-color: var(--danger); }
.right textarea {
  display: block; width: 100%; min-height: 168px; resize: none;
  border: 0; outline: none; background: transparent;
  padding: 0 0 16px; font-size: clamp(20px, 1.8vw, 26px); line-height: 1.4;
}
.foot { display: flex; align-items: center; gap: 16px; padding-bottom: 14px; }
.foot .err { margin: 0; }
.go {
  display: inline-flex; align-items: center; gap: 8px;
  height: 44px; padding: 0 18px 0 20px; border-radius: 999px; border: 0; cursor: pointer;
  background: var(--ink); color: var(--bg); font: 500 15px/1 var(--sans);
  transition: background 0.2s, transform 0.15s var(--ease);
}
.go:hover:not(:disabled) { background: #2B2B2B; }
.go:hover:not(:disabled) .arrow { transform: translateX(3px); }
.go .arrow { transition: transform 0.3s var(--ease); }
.go:active:not(:disabled) { transform: translateY(1px) scale(0.985); }
.go:disabled { background: var(--line); color: var(--faint); cursor: not-allowed; }

.hist { border-top: 1px solid var(--line); background: var(--surface); padding: 24px 0 40px; scroll-margin-top: 64px; }

@media (max-width: 960px) {
  .main { grid-template-columns: 1fr; gap: 40px; padding: 8vh 24px 80px; }
  .controls { margin-top: 24px; }
}
@media (max-width: 640px) {
  .main { padding: 6vh 16px 64px; }
  .right textarea { min-height: 120px; }
}
</style>
