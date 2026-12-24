<script setup lang="ts">
import { computed, ref } from "vue";
import type { DialProfile } from "../types/call";
import type { CallSummary } from "../api/types";
import { HOOK_LABELS, highlight } from "../api/mapping";
import { ArrowLeft, CheckCircle2, PhoneForwarded, ShieldAlert } from "lucide-vue-next";

const props = defineProps<{
  profile: DialProfile;
  summary?: CallSummary | null;
}>();

const emit = defineEmits<{
  (e: "back"): void;
}>();

const reported = ref(false);
const notifiedFamily = ref(false);

const riskBarClass = computed(() =>
  props.profile.overallRiskScore >= 75
    ? "bg-red-500"
    : props.profile.overallRiskScore >= 40
    ? "bg-amber-400"
    : "bg-emerald-500",
);

const verdictTitle = computed(() => {
  switch (props.profile.overallStatus) {
    case "warning":
      return "Có dấu hiệu bất thường";
    case "safe":
      return "Không có dấu hiệu bất thường";
    case "unanalyzed":
    default:
      return "Chưa được phân tích";
  }
});

// Ambient glow gradient emanating from the top of the screen reflecting the final verdict
const glowGradient = computed(() => {
  switch (props.profile.overallStatus) {
    case "warning":
      // Warm red/coral alert glow
      return `
        radial-gradient(120% 90% at 50% -10%, rgba(239, 68, 68, 0.22) 0%, rgba(244, 63, 94, 0.12) 50%, transparent 100%),
        linear-gradient(180deg, rgba(239, 68, 68, 0.14) 0%, rgba(239, 68, 68, 0.05) 60%, rgba(251, 252, 253, 0) 100%)
      `;
    case "safe":
      // Fresh emerald green safe glow
      return `
        radial-gradient(120% 90% at 50% -10%, rgba(0, 200, 83, 0.22) 0%, rgba(16, 185, 129, 0.12) 50%, transparent 100%),
        linear-gradient(180deg, rgba(0, 200, 83, 0.14) 0%, rgba(0, 200, 83, 0.05) 60%, rgba(251, 252, 253, 0) 100%)
      `;
    case "unanalyzed":
    default:
      // Subtle neutral slate glow
      return `
        radial-gradient(120% 90% at 50% -10%, rgba(100, 116, 139, 0.18) 0%, rgba(148, 163, 184, 0.10) 50%, transparent 100%),
        linear-gradient(180deg, rgba(100, 116, 139, 0.10) 0%, rgba(148, 163, 184, 0.03) 60%, rgba(251, 252, 253, 0) 100%)
      `;
  }
});
</script>

<template>
  <div
    class="w-full h-full bg-[#fbfcfd] flex flex-col overflow-hidden select-none animate-fadeIn relative z-50"
  >
    <!-- Glow from top of screen reflecting final verdict, behind verdict text until call log heading -->
    <div
      class="pointer-events-none absolute top-0 inset-x-0 h-[320px] z-0 overflow-hidden"
      aria-hidden="true"
      :style="{
        background: glowGradient,
      }"
    />

    <!-- Top Navigation Bar: Title is mathematically centered across screen width -->
    <header
      class="w-full h-10 px-6 pt-[calc(env(safe-area-inset-top,16px)+14px)] box-content z-20 relative flex items-center justify-between shrink-0"
    >
      <!-- Back button on the left -->
      <button
        type="button"
        @click="emit('back')"
        class="p-2 -ml-2 rounded-xl text-gray-900 hover:bg-gray-100/60 active:bg-gray-200/60 transition-colors focus:outline-none cursor-pointer relative z-20"
        aria-label="Quay lại màn hình chính"
      >
        <ArrowLeft class="w-6 h-6 stroke-[2.2]" />
      </button>

      <!-- Center Title: Absolute inset-x-0 guarantees 100% horizontal centering -->
      <div
        class="absolute inset-x-0 top-0 bottom-0 pt-[calc(env(safe-area-inset-top,16px)+14px)] flex items-center justify-center pointer-events-none z-10"
      >
        <h2 class="text-base font-semibold text-gray-900 tracking-tight">
          Hồ sơ số gọi
        </h2>
      </div>

      <!-- Right spacer to balance flex row -->
      <div class="w-8 h-8 pointer-events-none relative z-20" />
    </header>

    <!-- Scrollable content -->
    <div
      class="flex-1 overflow-y-auto px-6 py-5 space-y-6 no-scrollbar pb-[calc(env(safe-area-inset-bottom,16px)+24px)] relative z-10"
    >
      <!-- Caller Name / Number -->
      <div class="space-y-1">
        <h1 class="text-[24px] sm:text-[26px] font-bold text-gray-950 tracking-tight leading-tight">
          {{ profile.contactName || profile.caller }}
        </h1>
        <p
          v-if="profile.contactName"
          class="text-sm text-gray-400 font-normal"
        >
          {{ profile.formattedNumber || profile.caller }}
        </p>
      </div>

      <!-- FINAL CONCLUSION ON THE TOP -->
      <div class="pt-1 pb-6 border-b border-gray-100 space-y-3">
        <div class="flex items-center justify-between">
          <span class="text-xs font-medium text-gray-400 uppercase tracking-wider">
            Kết luận
          </span>
          <span class="text-sm font-bold tabular-nums text-gray-900">
            Mức rủi ro: {{ profile.overallRiskScore }}/100
          </span>
        </div>

        <div class="relative h-2 rounded-full bg-gray-100 overflow-hidden">
          <div class="h-full transition-all duration-300" :class="riskBarClass" :style="{ width: `${profile.overallRiskScore}%` }" />
          <div class="absolute top-0 bottom-0 w-0.5 bg-gray-700/70 left-[75%]" />
        </div>

        <div class="text-[19px] font-bold text-gray-950 tracking-tight">
          {{ verdictTitle }}
        </div>

        <div v-if="profile.threatBadges.length" class="flex flex-wrap gap-1.5">
          <span
            v-for="badge in profile.threatBadges"
            :key="badge"
            class="text-xs font-medium px-2.5 py-1 rounded-full bg-red-100 text-red-800"
          >
            {{ badge }}
          </span>
        </div>

        <p class="text-[13.5px] text-gray-600 leading-relaxed font-normal">
          {{ profile.conclusionSummary }}
        </p>

        <p
          v-if="profile.conclusionRecommendation"
          class="text-[13px] text-gray-500 font-normal pt-1"
        >
          {{ profile.conclusionRecommendation }}
        </p>

        <div class="grid grid-cols-2 gap-2 pt-2">
          <button
            type="button"
            :disabled="reported"
            class="flex items-center justify-center gap-1.5 rounded-xl py-2.5 px-3 text-xs font-semibold border transition-colors cursor-pointer"
            :class="reported ? 'bg-emerald-50 border-emerald-200 text-emerald-700' : 'bg-white border-gray-200 text-gray-800 hover:bg-gray-50'"
            @click="reported = true"
          >
            <CheckCircle2 v-if="reported" class="w-4 h-4" />
            <ShieldAlert v-else class="w-4 h-4 text-red-500" />
            {{ reported ? "Đã báo nhà mạng" : "Báo cáo nhà mạng" }}
          </button>
          <button
            type="button"
            :disabled="notifiedFamily"
            class="flex items-center justify-center gap-1.5 rounded-xl py-2.5 px-3 text-xs font-semibold border transition-colors cursor-pointer"
            :class="notifiedFamily ? 'bg-emerald-50 border-emerald-200 text-emerald-700' : 'bg-white border-gray-200 text-gray-800 hover:bg-gray-50'"
            @click="notifiedFamily = true"
          >
            <CheckCircle2 v-if="notifiedFamily" class="w-4 h-4" />
            <PhoneForwarded v-else class="w-4 h-4 text-emerald-600" />
            {{ notifiedFamily ? "Đã báo người thân" : "Báo người thân" }}
          </button>
        </div>
      </div>

      <!-- CALL TRANSCRIPT (from GET /calls/{call_id}) -->
      <div v-if="summary?.windows?.length" class="pb-5 border-b border-gray-100 space-y-2.5">
        <h2 class="text-xs font-medium text-gray-400 uppercase tracking-wider">
          Nội dung cuộc gọi gần nhất
        </h2>
        <div class="rounded-2xl bg-white border border-gray-100 p-3.5 space-y-2 max-h-56 overflow-y-auto text-[13px] leading-relaxed text-gray-700">
          <div v-for="w in summary.windows" :key="w.index" class="flex gap-2">
            <span class="text-[11px] text-gray-400 tabular-nums shrink-0 pt-0.5">{{ Math.floor(w.start_s) }}s</span>
            <span v-if="w.status === 'silent'" class="text-gray-300">…</span>
            <span v-else-if="w.status === 'error'" class="text-red-500 text-xs">Lỗi phân tích đoạn này</span>
            <span v-else>
              <template v-for="(p, i) in highlight(w.transcript ?? '', w.flags)" :key="i">
                <mark
                  v-if="p.hook && p.hook !== 'none'"
                  class="rounded px-1 bg-red-100 text-red-900 font-medium"
                  :title="HOOK_LABELS[p.hook]"
                >{{ p.text }}</mark>
                <template v-else>{{ p.text }}</template>
              </template>
            </span>
          </div>
        </div>
      </div>

      <!-- PAST CALLS WITH ANALYZE RESULT FOR EACH CALL -->
      <div class="space-y-3">
        <div class="flex items-center justify-between">
          <h2 class="text-xs font-medium text-gray-400 uppercase tracking-wider">
            Lịch sử cuộc gọi
          </h2>
          <span class="text-xs text-gray-400 font-normal">
            {{ profile.pastCalls.length }} cuộc gọi
          </span>
        </div>

        <!-- Flat list divided by subtle lines -->
        <div class="divide-y divide-gray-100">
          <div
            v-for="call in profile.pastCalls"
            :key="call.id"
            class="py-4 space-y-1.5 first:pt-2 last:pb-2"
          >
            <!-- Call metadata line -->
            <div class="flex items-center justify-between text-xs text-gray-400 font-normal">
              <span>{{ call.timestamp }} • {{ call.duration }}</span>
              <span>
                {{
                  call.callType === "incoming"
                    ? "Cuộc gọi đến"
                    : call.callType === "outgoing"
                    ? "Cuộc gọi đi"
                    : "Cuộc gọi nhỡ"
                }}
              </span>
            </div>

            <!-- Call Verdict / Analyze Result -->
            <div class="text-[15px] font-semibold text-gray-950 tracking-tight">
              {{ call.statusText.replace("\n", " ") }}
            </div>

            <!-- Brief summary of this call -->
            <p
              v-if="call.summary"
              class="text-[13px] text-gray-500 leading-relaxed font-normal"
            >
              {{ call.summary }}
            </p>
          </div>

          <div
            v-if="profile.pastCalls.length === 0"
            class="py-8 text-center text-sm text-gray-400 font-normal"
          >
            Chưa có lịch sử cuộc gọi nào.
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
@keyframes fadeIn {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}

.animate-fadeIn {
  animation: fadeIn 0.18s cubic-bezier(0.16, 1, 0.3, 1) forwards;
}
</style>
