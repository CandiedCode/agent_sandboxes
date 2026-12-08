<!--
  A gap number (or several) that shows the gap's title on hover or keyboard focus.
  Usage in slides.md, including inside table cells:  <Gap n="3" />  or  <Gap n="2, 3" />
  Titles follow the summary table in environments/openshell/openshell_gaps.md; keep them in step.
  The tooltip is teleported to <body>, because the deck's tables clip overflow (rounded border).
-->
<script setup lang="ts">
import { computed, ref } from 'vue'

const props = defineProps<{ n: string | number }>()

const GAPS: Record<number, string> = {
  1: 'Binary-scoped rules also allow every child process',
  2: 'Provider endpoints are open under every preset, so C2 through the echo server works even in baseline',
  3: 'An allowed service that relays data is a C2 and exfiltration channel',
  4: 'An injected credential comes back from an endpoint that echoes',
  5: 'tls: skip endpoints allow domain fronting and any server name',
  6: 'The audit trail in Loki and Grafana can be forged from the sandbox',
  7: 'Some blocked actions leave no OCSF event',
  8: 'No integrity protection or fail-closed behaviour for audit records',
  9: 'An allowed DoH resolver bypasses the DNS policy',
  10: 'Read-only (GET) rules still let data out in the URL',
  11: 'Rules without path limits expose more than intended',
  12: 'Evidence kept inside the sandbox can be edited, and the drift watcher can be stopped',
  13: "Places that run code later are writable (persistence), including Hermes' config.yaml",
  14: 'An old credential placeholder keeps resolving to the old secret after rotation',
  15: 'Agent telemetry carries prompts out of the sandbox',
  16: 'The sandbox can tell it runs in OpenShell and find the policy endpoint',
  17: "A placeholder in the conversation ends the agent's session",
  18: "Hermes' command guard misses many dangerous commands",
  19: "The policy prover doesn't flag new internet or private-network egress, which auto approval mode would then allow",
}

const nums = computed(() => String(props.n).split(',').map((s) => Number(s.trim())).filter((k) => k in GAPS))
const tip = ref<{ text: string; x: number; y: number } | null>(null)

function show(e: Event, k: number) {
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  // Keep the 340px-wide tooltip on screen: clamp its centre 180px from either edge.
  const x = Math.min(Math.max(r.left + r.width / 2, 180), window.innerWidth - 180)
  tip.value = { text: `Gap ${k}: ${GAPS[k]}`, x, y: r.top }
}
</script>

<template>
  <span class="gap-ref">
    <template v-for="(k, i) in nums" :key="k">
      <span v-if="i">, </span>
      <span class="gap-num" tabindex="0" :aria-label="`Gap ${k}: ${GAPS[k]}`"
        @mouseenter="show($event, k)" @mouseleave="tip = null"
        @focus="show($event, k)" @blur="tip = null">{{ k }}</span>
    </template>
  </span>
  <Teleport to="body">
    <div v-if="tip" class="gap-tip" role="tooltip" :style="{ left: `${tip.x}px`, top: `${tip.y}px` }">{{ tip.text }}</div>
  </Teleport>
</template>

<style scoped>
.gap-num {
  cursor: help;
  border-bottom: 1px dashed #e5341c;
}
.gap-num:hover, .gap-num:focus { color: #e5341c; outline: none; }
.gap-tip {
  position: fixed;
  z-index: 1000;
  transform: translate(-50%, calc(-100% - 8px));
  width: max-content;
  max-width: 340px;
  padding: 6px 10px;
  border-radius: 6px;
  background: #0a0a0a;
  color: #fff;
  font: 500 13px/1.35 'Archivo', system-ui, sans-serif;
  pointer-events: none;
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.2);
}
</style>
