<template>
  <!-- div root, so pages' ".brand span" rules don't restyle the name -->
  <div class="got-brand">
    <svg class="got-mark" viewBox="0 0 20 20" aria-hidden="true">
      <path d="M6 5.5v9M6 11.5c0-2.2 1.6-3 3.6-3H12" />
      <circle cx="6" cy="4" r="2" /><circle cx="6" cy="16" r="2" /><circle class="got-branch" cx="14" cy="8.5" r="2" />
    </svg>
    School of Thought
  </div>
</template>

<style scoped>
.got-brand {
  display: inline-flex; align-items: center; gap: 9px; vertical-align: middle;
  font: 600 17px/1 'Space Grotesk', system-ui, sans-serif; letter-spacing: -0.02em; color: #161616;
}
.got-mark { width: 20px; height: 20px; fill: #FFFFFF; stroke: #161616; stroke-width: 1.6; flex: none; }
.got-branch { fill: #D4531F; stroke: #D4531F; }
</style>
