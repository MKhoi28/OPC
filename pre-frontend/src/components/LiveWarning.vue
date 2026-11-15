<script setup lang="ts">
// Shown while a call to this subscriber is alerted (the same signal as the console's alert).
import { ref } from "vue";
import { ShieldAlert } from "lucide-vue-next";

defineProps<{ caller: string; reasons: string[] }>();
const emit = defineEmits<{ (e: "close"): void }>();

const reported = ref(false);
function report() {
  reported.value = true; // UI-only for the demo: no report endpoint yet
  setTimeout(() => emit("close"), 1500);
}
</script>

<template>
  <div
    class="absolute inset-0 z-[60] bg-red-600 text-white flex flex-col px-6 pt-[calc(env(safe-area-inset-top,16px)+40px)] pb-[calc(env(safe-area-inset-bottom,16px)+24px)] animate-fadeIn"
    role="alertdialog"
    aria-labelledby="warn-title"
  >
    <div class="flex-1 flex flex-col items-center text-center">
      <ShieldAlert class="w-20 h-20 stroke-[1.6]" />
      <h1 id="warn-title" class="mt-5 text-[26px] font-bold leading-tight">Cảnh báo cuộc gọi lừa đảo</h1>
      <p class="mt-2 text-base text-red-100">{{ caller }}</p>

      <div v-if="reasons.length" class="mt-8 w-full text-left">
        <p class="text-sm text-red-100 mb-2">TraceOn phát hiện trong cuộc gọi này:</p>
        <ul class="space-y-1.5">
          <li v-for="r in reasons" :key="r" class="rounded-xl bg-white/15 px-4 py-2.5 text-[15px] font-medium">{{ r }}</li>
        </ul>
      </div>

      <p class="mt-8 text-[15px] leading-relaxed">
        Không chuyển tiền, không đọc mã OTP. Hãy dập máy và tự gọi lại số chính thức nếu cần.
      </p>
    </div>

    <div class="space-y-3">
      <button
        type="button"
        class="w-full rounded-2xl bg-white text-red-700 font-semibold py-4 text-base cursor-pointer"
        @click="emit('close')"
      >
        Tôi đã hiểu
      </button>
      <button
        type="button"
        :disabled="reported"
        class="w-full rounded-2xl border border-white/60 font-medium py-3.5 text-base cursor-pointer"
        @click="report"
      >
        {{ reported ? "Đã gửi báo cáo cho nhà mạng" : "Báo cáo nhà mạng" }}
      </button>
    </div>
  </div>
</template>

<style scoped>
@keyframes fadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}
.animate-fadeIn {
  animation: fadeIn 0.2s ease-out forwards;
}
</style>
