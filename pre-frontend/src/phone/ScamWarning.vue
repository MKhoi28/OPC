<script setup lang="ts">
// Covers the screen while an alerted call is still running. Big, short, and says what to do first.
import { onMounted, onUnmounted, ref } from "vue";
import { settings } from "../shared/api";
import { hookNames } from "../shared/format";
import type { CallRow } from "../shared/types";
import { soundAlarm } from "./alarm";
import ReportButton from "./ReportButton.vue";

defineProps<{ call: CallRow }>();
const emit = defineEmits<{ close: [] }>();
const title = ref<HTMLElement>();
let silence = () => {};
onMounted(() => {
  title.value?.focus(); // so a screen reader starts here
  silence = soundAlarm(settings.loudAlarm);
});
onUnmounted(() => silence()); // closed, or the call ended
</script>

<template>
  <div
    role="alertdialog"
    aria-modal="true"
    aria-labelledby="warning-title"
    class="absolute inset-0 z-10 flex flex-col justify-between gap-6 overflow-y-auto bg-alarm px-6 pt-[calc(env(safe-area-inset-top)+3rem)] pb-[calc(env(safe-area-inset-bottom)+1.5rem)] text-deep"
  >
    <div>
      <h1 id="warning-title" ref="title" tabindex="-1" class="text-4xl leading-tight font-bold text-white shadow-none outline-none">Cuộc gọi này có dấu hiệu lừa đảo</h1>
      <p class="mt-3 text-xl">Số gọi đến: {{ call.caller || "số ẩn" }}</p>
      <p class="mt-8 text-2xl leading-snug font-bold text-white">Đừng chuyển tiền. Đừng đọc mã OTP. Hãy cúp máy.</p>
      <p class="mt-2 text-lg">Nếu cần, hãy tự gọi lại số chính thức của ngân hàng hoặc cơ quan đó.</p>
      <template v-if="hookNames(call.hooks).length">
        <p class="mt-8 text-lg">TraceOn nhận thấy:</p>
        <ul class="mt-1 list-disc space-y-1 pl-6 text-lg font-semibold">
          <li v-for="h in hookNames(call.hooks)" :key="h">{{ h }}</li>
        </ul>
      </template>
    </div>
    <div class="space-y-3">
      <button class="w-full rounded-xl bg-deep py-4 text-lg font-bold text-white" @click="emit('close')">Tôi đã hiểu</button>
      <ReportButton :call="call" />
    </div>
  </div>
</template>
