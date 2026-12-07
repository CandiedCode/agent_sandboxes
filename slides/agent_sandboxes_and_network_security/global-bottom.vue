<!-- Slide number in the bottom-right corner of every slide except the cover layout
     (the title slide and "Thank you"). Slidev draws global-bottom.vue on each slide,
     in the viewer and in PDF export alike. -->
<template>
  <div
    v-if="$nav.currentLayout !== 'cover'"
    class="slide-number"
  >
    <span class="current">{{ $nav.currentPage }}</span> / {{ $nav.total }}
  </div>
</template>

<style scoped>
.slide-number {
  position: absolute;
  right: 2.5rem;
  bottom: 1.25rem;
  font: 600 0.72rem/1 'JetBrains Mono', ui-monospace, monospace;
  letter-spacing: 0.1em;
  color: #6f6f6f;
}
.current {
  color: #e5341c;
}
</style>
