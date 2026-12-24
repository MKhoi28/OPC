<script setup lang="ts">
// The call's risk over time: one bar per 2-second window, rising towards the alert line.
import { nextTick, ref, watch } from "vue";
import { ALERT_AT, clock, level } from "./format";
import type { WindowMsg } from "./types";

const props = defineProps<{ windows: WindowMsg[] }>();
const emit = defineEmits<{ pick: [index: number] }>();

const COLOR = { high: "bg-alarm", watch: "bg-watch", low: "bg-signal" };
const strip = ref<HTMLElement>();
watch(
  () => props.windows.length,
  async () => {
    await nextTick();
    if (strip.value) strip.value.scrollLeft = strip.value.scrollWidth;
  },
);
const peak = () => Math.max(0, ...props.windows.map((w) => w.call_risk));
</script>

<template>
  <div class="relative h-28" role="img" :aria-label="`Diễn biến rủi ro, cao nhất ${peak()} trên 100`">
    <!-- above the chart and in white, or the red bars of a long call hide both -->
    <span class="absolute right-0 -top-4 text-xs text-soft">vạch ngang: ngưỡng cảnh báo {{ ALERT_AT }}</span>
    <div class="pointer-events-none absolute inset-x-0 z-1 border-t border-dashed border-white" :style="{ bottom: `${ALERT_AT}%` }" />
    <div ref="strip" class="flex h-full items-end gap-[3px] overflow-x-auto border-b border-line">
      <div
        v-for="w in windows"
        :key="w.index"
        class="flex h-full max-w-5 min-w-1 flex-1 cursor-pointer items-end"
        :title="`${clock(w.start_s)}: rủi ro ${w.call_risk}`"
        @click="emit('pick', w.index)"
      >
        <div
          class="w-full rounded-t-full transition-[height] duration-300"
          :class="[COLOR[level(w.call_risk)], w.status !== 'ok' && 'opacity-35']"
          :style="{ height: `${Math.max(3, w.call_risk)}%` }"
        />
      </div>
    </div>
  </div>
</template>
