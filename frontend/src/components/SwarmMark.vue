<template>
  <!-- A small swarm of fish silhouettes in the corner: the agents, facing every way -->
  <div class="swarm" aria-hidden="true">
    <svg :viewBox="`0 0 ${W} ${H}`" :width="W" :height="H">
      <g v-for="f in fish" :key="f.id" :transform="`translate(${f.x} ${f.y}) rotate(${f.r}) scale(${f.s})`">
        <g class="fish" :style="{ '--d': `${f.d}s`, '--t': `${f.t}s` }">
          <path d="M0 8C6 0 18 0 26 8 18 16 6 16 0 8Zm26 0 9-6v12Z" />
        </g>
      </g>
    </svg>
  </div>
</template>

<script setup>
const W = 280
const H = 200

// Seeded, so the swarm is the same on every visit
function rng (seed) {
  return () => {
    seed = (seed + 0x6D2B79F5) | 0
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}
const rand = rng(20261025)
const fish = Array.from({ length: 17 }, (_, i) => ({
  id: i,
  x: 16 + rand() * (W - 70),
  y: 12 + rand() * (H - 50),
  r: Math.round(rand() * 360),
  s: 0.5 + rand() * 0.85,
  d: (7 + rand() * 7).toFixed(1),
  t: (-rand() * 10).toFixed(1)
}))
</script>

<style scoped>
.swarm { position: fixed; right: 20px; bottom: 12px; pointer-events: none; z-index: 1; }
.fish path { fill: #161616; opacity: 0.085; }
.fish { animation: drift var(--d) ease-in-out var(--t) infinite alternate; }
@keyframes drift { from { transform: translate(0, 0); } to { transform: translate(7px, -5px); } }
@media (prefers-reduced-motion: reduce) { .fish { animation: none; } }
@media (max-width: 640px) { .swarm { display: none; } }
</style>
