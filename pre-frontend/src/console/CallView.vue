<script setup lang="ts">
// One call, running or finished: its risk over time, the alert, and what was said.
import { computed, nextTick, ref, watch } from "vue";
import { Download, History } from "lucide-vue-next";
import { clock, duration, hookNames, level, when } from "../shared/format";
import RiskTrace from "../shared/RiskTrace.vue";
import Transcript from "../shared/Transcript.vue";
import type { CallSummary, Decision } from "../shared/types";

const props = defineProps<{ call: CallSummary; behind: number }>();
const emit = defineEmits<{ decide: [value: Decision]; history: [caller: string] }>();

const risk = computed(() => (props.call.active ? (props.call.windows.at(-1)?.call_risk ?? 0) : props.call.max_call_risk));
const hooks = computed(() => hookNames(props.call.windows.flatMap((w) => w.flags ?? []).map((f) => f.hook)));
const TONE = { high: "text-alarm", watch: "text-watch", low: "text-white" };

const scroller = ref<HTMLElement>();
const transcript = ref<InstanceType<typeof Transcript>>();
watch(
  () => props.call.windows.length,
  async () => {
    await nextTick();
    if (props.call.active) scroller.value?.scrollTo({ top: scroller.value.scrollHeight, behavior: "smooth" });
  },
);

function save() {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(props.call, null, 2)], { type: "application/json" }));
  a.download = `traceon-${props.call.call_id}.json`;
  a.click();
  URL.revokeObjectURL(a.href);
}
</script>

<template>
  <article class="flex flex-col lg:min-h-0 lg:flex-1">
    <div class="space-y-4 px-6 pt-5">
      <div class="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 class="text-2xl font-bold">{{ call.caller || "Số ẩn" }}</h1>
          <p class="text-soft">
            gọi đến {{ call.callee || "số không rõ" }} lúc {{ when(call.started_at) }},
            {{ call.active ? "đang diễn ra" : `dài ${duration(call.duration_s)}` }}
          </p>
        </div>
        <div class="flex flex-wrap items-center gap-3">
          <button v-if="call.caller" class="btn-quiet" @click="emit('history', call.caller)">
            <History class="size-4" aria-hidden="true" /> Các cuộc gọi từ số này
          </button>
          <button v-if="!call.active" class="btn-quiet" @click="save"><Download class="size-4" aria-hidden="true" /> Lưu JSON</button>
          <p class="text-right leading-none" :class="TONE[level(risk)]">
            <span class="text-5xl font-bold">{{ risk }}</span>
            <span class="mt-1 block text-sm">{{ call.active ? "rủi ro hiện tại" : "rủi ro cao nhất" }}</span>
          </p>
        </div>
      </div>

      <RiskTrace :windows="call.windows" @pick="transcript?.show($event)" />
      <p v-if="behind" role="status" class="text-watch">Máy chủ đang chậm {{ behind.toFixed(0) }} giây so với cuộc gọi.</p>

      <div v-if="call.alert_at_s !== null" role="alert" class="rounded-xl bg-alarm p-4 text-deep">
        <p class="text-lg font-bold">Nguy cơ lừa đảo cao, chuyển quản trị viên xử lý</p>
        <p>
          Cảnh báo ở phút {{ clock(call.alert_at_s) }}.
          <template v-if="hooks.length">Dấu hiệu: {{ hooks.join(", ").toLowerCase() }}.</template>
        </p>
      </div>
      <p v-if="call.reported" class="font-semibold text-alarm">Thuê bao đã báo cáo cuộc gọi này.</p>
      <div v-if="call.alert_at_s !== null || call.reported" class="flex flex-wrap items-center gap-3">
        <p v-if="call.decision" class="font-semibold text-calm">
          {{ call.decision === "escalated" ? "Đã chuyển quản trị viên xử lý." : "Đã xem, không cần xử lý thêm." }}
        </p>
        <button v-if="call.decision !== 'escalated'" class="btn" @click="emit('decide', 'escalated')">Chuyển xử lý</button>
        <button v-if="!call.decision" class="btn-quiet" @click="emit('decide', 'reviewed')">Đã xem, không xử lý</button>
        <span class="text-sm text-soft">TraceOn không tự chặn hay ngắt cuộc gọi.</span>
      </div>
    </div>

    <div ref="scroller" class="mt-4 border-t border-line px-6 py-4 lg:min-h-40 lg:flex-1 lg:overflow-y-auto">
      <p v-if="!call.windows.length" class="text-soft">{{ call.active ? "Đang nghe đoạn đầu tiên…" : "Cuộc gọi quá ngắn, không có gì để phân tích." }}</p>
      <Transcript ref="transcript" :windows="call.windows" class="max-w-[75ch]" />
    </div>
  </article>
</template>
