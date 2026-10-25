<template>
  <!-- Fish drifting down a stream on the right of the page, in loose schools -->
  <div class="stream" aria-hidden="true">
    <svg viewBox="0 0 1440 900" preserveAspectRatio="xMaxYMid slice">
      <defs>
        <path id="stream-a" d="M 1250 -140 C 1070 140, 1430 380, 1240 600 C 1120 740, 1310 880, 1190 1060" />
        <path id="stream-b" d="M 1340 -160 C 1170 120, 1500 410, 1310 650 C 1200 790, 1370 900, 1270 1080" />
        <g id="angel">
          <!-- a plain fish: lens body, forked tail -->
          <path d="M 16 0 C 16 -5 8 -9 0 -9 C -7 -9 -11 -6 -13 -3 L -22 -10 L -19 0 L -22 10 L -13 3
                   C -11 6 -7 9 0 9 C 8 9 16 5 16 0 Z" />
        </g>
      </defs>
      <g v-for="f in fish" :key="f.id" :opacity="f.o">
        <g :transform="`translate(0 ${f.dy}) scale(${f.s})`">
          <use href="#angel">
            <animateTransform attributeName="transform" type="rotate" :values="`${-f.w};${f.w};${-f.w}`" :dur="`${f.wd}s`" repeatCount="indefinite" />
          </use>
        </g>
        <animateMotion :dur="`${f.d}s`" :begin="`${f.b}s`" repeatCount="indefinite" rotate="auto">
          <mpath :href="f.path" />
        </animateMotion>
      </g>
    </svg>
  </div>
</template>

<script setup>
// Seeded, so the stream looks the same on every visit
function rng (seed) {
  return () => {
    seed = (seed + 0x6D2B79F5) | 0
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}
const rand = rng(20261025)
const schools = [0.05, 0.38, 0.71] // where along the stream each school starts
const fish = Array.from({ length: 18 }, (_, i) => {
  const d = 44 + rand() * 30 // seconds for the whole stream
  const school = i < 15 ? schools[i % schools.length] : rand() // three stragglers
  const phase = (school + (rand() - 0.5) * 0.12 + 1) % 1
  return {
    id: i,
    path: i % 2 ? '#stream-b' : '#stream-a',
    d: d.toFixed(1),
    b: (-phase * d).toFixed(1),
    dy: Math.round((rand() - 0.5) * 130),
    s: (0.42 + rand() * 0.6).toFixed(2),
    o: (0.055 + rand() * 0.05).toFixed(3),
    w: (3 + rand() * 4).toFixed(1),
    wd: (2.6 + rand() * 1.8).toFixed(1)
  }
})
</script>

<style scoped>
.stream { position: fixed; inset: 0; z-index: 0; pointer-events: none; overflow: hidden; }
.stream svg { width: 100%; height: 100%; display: block; }
.stream use { fill: #161616; }
@media (max-width: 640px), (prefers-reduced-motion: reduce) { .stream { display: none; } }
</style>
