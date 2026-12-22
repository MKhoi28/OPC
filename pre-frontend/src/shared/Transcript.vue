<script setup lang="ts">
// What was said, 2 seconds per line, with the flagged phrases marked and named.
import { ref } from "vue";
import { clock, highlight, hookNames } from "./format";
import type { WindowMsg } from "./types";

defineProps<{ windows: WindowMsg[] }>();

const list = ref<HTMLElement>();
defineExpose({
  show: (index: number) => list.value?.querySelector(`[data-window="${index}"]`)?.scrollIntoView({ block: "center" }),
});
</script>

<template>
  <ol ref="list" class="space-y-2">
    <li v-for="w in windows" :key="w.index" :data-window="w.index" class="grid grid-cols-[3rem_1fr]">
      <span class="pt-0.5 text-sm text-soft">{{ clock(w.start_s) }}</span>
      <span v-if="w.status === 'silent'" class="text-soft">(im lặng)</span>
      <span v-else-if="w.status === 'error'" class="text-watch">Không phân tích được đoạn này</span>
      <span v-else>
        <template v-for="(part, i) in highlight(w.transcript ?? '', w.flags)" :key="i">
          <mark v-if="part.hook && part.hook !== 'none'" class="rounded-sm bg-alarm-pale px-0.5 font-semibold text-alarm">{{ part.text }}</mark>
          <template v-else>{{ part.text }}</template>
        </template>
        <span v-if="w.flags?.length" class="block text-sm text-soft">{{ hookNames(w.flags.map((f) => f.hook)).join(", ") }}</span>
      </span>
    </li>
  </ol>
</template>
