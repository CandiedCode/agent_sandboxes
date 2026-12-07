<!--
Puts an SVG from public/ straight into the slide, so links inside it work (an <img> SVG
can't be clicked). Links open in a new tab, so the deck stays where it is.
Usage: <InlineSvg src="/diagrams/sandbox-landscape.svg" class="h-85" />
-->
<script setup lang="ts">
import { onMounted, ref } from 'vue'

const props = defineProps<{ src: string }>()
const svg = ref('')

onMounted(async () => {
  const url = import.meta.env.BASE_URL.replace(/\/$/, '') + props.src
  const text = await (await fetch(url)).text()
  svg.value = text.replace(/<a /g, '<a target="_blank" rel="noopener noreferrer" ')
})
</script>

<template>
  <div class="inline-svg" v-html="svg" />
</template>

<style scoped>
.inline-svg :deep(svg) {
  width: 100%;
  height: 100%;
}
</style>
