<template>
  <!-- /4 Line: no box at all; the prompt is a ruled line, the controls a mono row under it -->
  <div class="sot l4">
    <LandingNav tone="mono" />
    <main class="main">
      <h1 class="h1">Rehearse a decision<br><em>before you make it.</em></h1>
      <form
        class="line"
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
          rows="2"
          :maxlength="MAX_PROMPT"
          placeholder="What are you deciding?"
          aria-label="What are you deciding?"
          :aria-invalid="!!error"
          @input="onInput"
          @keydown="onKey"
        ></textarea>
        <div class="row">
          <Attachments look="line" label="Files" :files="files" @add="addFiles" @remove="removeFile" />
          <ModelSwitch look="line" :models="models" :switching="switching" @choose="chooseProfile" />
          <span class="grow"></span>
          <button type="submit" class="go" :disabled="!canSubmit">
            Continue
            <PhCircleNotch v-if="busy" class="spin" :size="15" />
            <PhArrowRight v-else class="arrow" :size="15" />
          </button>
        </div>
        <p v-if="error" class="err" role="alert">{{ error }}</p>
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
.main { max-width: 1320px; margin: 0 auto; padding: 13vh 40px 140px; }
.h1 {
  max-width: 900px;
  font: 500 clamp(36px, 4vw, 52px)/1.04 var(--sans); letter-spacing: -0.04em;
  margin-bottom: 64px;
}
.h1 em { font-style: normal; color: var(--muted); }

.line { max-width: 900px; }
.line textarea {
  display: block; width: 100%; min-height: 72px; resize: none;
  border: 0; border-bottom: 1px solid var(--ink); border-radius: 0; outline: none; background: transparent;
  padding: 0 0 14px; font-size: clamp(20px, 2vw, 26px); line-height: 1.4;
  transition: border-color 0.2s, background 0.2s;
}
.line textarea:focus { border-bottom-width: 2px; padding-bottom: 13px; }
.line.over textarea { background: var(--accent-soft); }
.line.invalid textarea { border-color: var(--danger); }
.row { display: flex; align-items: center; flex-wrap: wrap; gap: 28px; margin-top: 18px; }
.go {
  display: inline-flex; align-items: center; gap: 8px;
  border: 0; background: none; padding: 0; cursor: pointer;
  font: 500 12px/1 var(--mono); letter-spacing: 0.05em; text-transform: uppercase; color: var(--ink);
}
.go .arrow { transition: transform 0.3s var(--ease); }
.go:hover:not(:disabled) .arrow { transform: translateX(4px); }
.go:disabled { color: var(--faint); cursor: not-allowed; }

.hist { border-top: 1px solid var(--line); padding: 24px 0 40px; scroll-margin-top: 24px; }

@media (max-width: 640px) {
  .main { padding: 8vh 16px 80px; }
  .h1 { margin-bottom: 40px; }
  .row { gap: 18px; }
}
</style>
