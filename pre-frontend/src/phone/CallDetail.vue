<script setup lang="ts">
import { ref, watch } from "vue";
import { ArrowLeft } from "lucide-vue-next";
import { getCall } from "../shared/api";
import { duration, hookNames, when } from "../shared/format";
import RiskTrace from "../shared/RiskTrace.vue";
import Transcript from "../shared/Transcript.vue";
import type { CallRow, CallSummary } from "../shared/types";
import ReportButton from "./ReportButton.vue";

const props = defineProps<{ row: CallRow }>();
const emit = defineEmits<{ back: [] }>();

const call = ref<CallSummary>();
const problem = ref("");
const transcript = ref<InstanceType<typeof Transcript>>();
watch(
  () => [props.row.duration_s, props.row.active], // changes while the call is running
  async () => {
    try {
      call.value = await getCall(props.row.call_id);
      problem.value = "";
    } catch (e) {
      problem.value = (e as Error).message;
    }
  },
  { immediate: true },
);
</script>

<template>
  <main class="space-y-6 px-5 py-5">
    <button class="-ml-2 flex items-center gap-2 rounded-md p-2 font-semibold" @click="emit('back')">
      <ArrowLeft class="size-6" aria-hidden="true" /> Cuộc gọi gần đây
    </button>
    <div>
      <h1 class="text-3xl font-bold">{{ row.caller || "Số ẩn" }}</h1>
      <p class="text-soft">Gọi lúc {{ when(row.started_at) }}, {{ row.active ? "đang diễn ra" : `dài ${duration(row.duration_s)}` }}</p>
    </div>

    <div v-if="row.alert_at_s !== null" class="rounded-xl border border-alarm bg-panel p-5">
      <p class="text-xl font-bold text-alarm">Có dấu hiệu lừa đảo</p>
      <ul class="mt-2 list-disc pl-5">
        <li v-for="h in hookNames(row.hooks)" :key="h">{{ h }}</li>
      </ul>
      <p class="mt-3">Nếu bạn đã chuyển tiền hoặc đọc mã OTP, hãy gọi ngay cho ngân hàng của bạn.</p>
    </div>
    <p v-else-if="!row.active && row.duration_s === 0" class="rounded-xl border border-line bg-panel p-5">
      Cuộc gọi quá ngắn nên chưa được phân tích.
    </p>
    <p v-else-if="!row.active" class="rounded-xl border border-calm bg-panel p-5">
      Không thấy dấu hiệu lừa đảo. Kết quả này có thể sót, nên nếu nghi ngờ bạn vẫn có thể báo cáo.
    </p>

    <p v-if="problem" role="alert" class="text-alarm">{{ problem }}</p>
    <template v-if="call">
      <section>
        <h2 class="mb-6 font-bold">Mức rủi ro trong cuộc gọi</h2>
        <RiskTrace :windows="call.windows" @pick="transcript?.show($event)" />
      </section>
      <section>
        <h2 class="mb-2 font-bold">Nội dung cuộc gọi</h2>
        <Transcript ref="transcript" :windows="call.windows" />
      </section>
    </template>
    <ReportButton :call="row" class="text-alarm" />
  </main>
</template>
