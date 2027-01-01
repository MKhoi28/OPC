<script setup lang="ts">
// The shield in front of each call or chat. Decorative: the words next to it say the same.
export type Shield = "safe" | "alert" | "watch" | "running" | "none";
defineProps<{ status: Shield }>();

const COLOR = { safe: "text-calm", alert: "text-alarm", watch: "text-watch", running: "text-beam", none: "text-soft" };
const MARK = {
  safe: "M9.5 14.5L6.8 11.8L5.5 13.1L9.5 17.1L18.5 8.1L17.2 6.8L9.5 14.5Z",
  alert: "M10.8 6.5H13.2V14.5H10.8V6.5ZM10.8 16.5H13.2V19H10.8V16.5Z",
  watch: "M10.8 6.5H13.2V14.5H10.8V6.5ZM10.8 16.5H13.2V19H10.8V16.5Z",
  running: "M6.5 13H17.5V15.5H6.5V13Z",
  none: "M6.5 13H17.5V15.5H6.5V13Z",
};
</script>

<template>
  <svg class="h-7 w-6 shrink-0" :class="COLOR[status]" viewBox="0 0 24 28" fill="currentColor" aria-hidden="true">
    <path d="M12 0L2 4.5V11.8C2 19.3 6.3 26.2 12 28C17.7 26.2 22 19.3 22 11.8V4.5L12 0Z" />
    <path class="fill-deep" :d="MARK[status]" />
  </svg>
</template>
