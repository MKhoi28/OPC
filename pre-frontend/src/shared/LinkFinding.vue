<script setup lang="ts">
// Never a clickable link: opening it is exactly what the scammer wants.
import { flagText } from "./format";
import type { LinkCheck } from "./types";

defineProps<{ link: LinkCheck }>();
</script>

<template>
  <div>
    <p>Dẫn tới trang <strong class="break-all">{{ link.host || link.url }}</strong></p>
    <p class="text-sm break-all text-soft">{{ link.url }}</p>
    <p v-for="f in link.flags" :key="f.code" class="mt-1" :class="f.alert ? 'font-semibold text-alarm' : 'text-watch'">
      {{ flagText(f) }}
    </p>
  </div>
</template>
