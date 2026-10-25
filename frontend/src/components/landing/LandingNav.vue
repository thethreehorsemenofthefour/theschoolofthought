<template>
  <header class="nav" :class="[tone, { sticky }]">
    <router-link class="wordmark" to="/" aria-label="School of Thought">
      <svg class="mark" viewBox="0 0 20 20" aria-hidden="true">
        <path d="M6 5.5v9M6 11.5c0-2.2 1.6-3 3.6-3H12" />
        <circle cx="6" cy="4" r="2" /><circle cx="6" cy="16" r="2" /><circle class="branch" cx="14" cy="8.5" r="2" />
      </svg>
      <span>School of Thought</span>
    </router-link>
    <nav class="links" aria-label="Site">
      <router-link class="link demo" to="/demo">DEMO</router-link>
      <a class="link" href="#history" @click.prevent="toHistory">History</a>
    </nav>
  </header>
</template>

<script setup>
defineProps({ tone: { type: String, default: 'light' }, sticky: Boolean })
function toHistory () {
  document.getElementById('history')?.scrollIntoView({ behavior: 'smooth' })
}
</script>

<style scoped>
.nav {
  height: 64px; padding: 0 40px;
  display: flex; align-items: center; justify-content: space-between;
  color: var(--ink);
}
.nav.sticky {
  position: sticky; top: 0; z-index: 20;
  background: rgba(250, 250, 250, 0.86); backdrop-filter: saturate(1.4) blur(10px);
  border-bottom: 1px solid var(--line);
}
.wordmark {
  display: inline-flex; align-items: center; gap: 10px; text-decoration: none; color: inherit;
  font: 600 17px/1 var(--sans); letter-spacing: -0.02em;
}
.mark { width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 1.6; }
.mark .branch { fill: var(--accent); stroke: var(--accent); }
.links { display: flex; align-items: center; gap: 20px; }
.link { font: 500 14px var(--sans); color: var(--ink-2); text-decoration: none; }
.link:hover { color: var(--ink); }
.demo {
  font: 600 12px var(--mono); letter-spacing: 0.06em; color: var(--ink);
  border: 1px solid var(--ink); padding: 5px 8px; border-radius: 7px;
  transition: background 0.2s, color 0.2s;
}
.demo:hover { background: var(--ink); color: var(--bg); }

/* on ink */
.nav.dark { color: #FAFAFA; }
.nav.dark .link { color: #C9C9C9; }
.nav.dark .link:hover, .nav.dark .demo { color: #FAFAFA; }
.nav.dark .demo { border-color: #FAFAFA; }
.nav.dark .demo:hover { background: #FAFAFA; color: var(--ink); }

/* mono */
.nav.mono .wordmark { font: 500 13px/1 var(--mono); letter-spacing: 0.04em; text-transform: uppercase; }
.nav.mono .link { font: 500 12px var(--mono); letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); }
.nav.mono .link:hover { color: var(--ink); }
.nav.mono .demo { border: 0; padding: 0; color: var(--ink); }
.nav.mono .demo:hover { background: none; text-decoration: underline; text-underline-offset: 4px; }

@media (max-width: 640px) { .nav { padding: 0 16px; } }
</style>
