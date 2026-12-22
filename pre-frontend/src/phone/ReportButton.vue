<script setup lang="ts">
import { ref } from "vue";
import { reportCall } from "../shared/api";
import type { CallRow } from "../shared/types";

const props = defineProps<{ call: CallRow }>();
const sent = ref(false);
const busy = ref(false);
const problem = ref("");
async function report() {
  busy.value = true;
  problem.value = "";
  try {
    await reportCall(props.call.call_id);
    sent.value = true;
  } catch (e) {
    problem.value = `Chưa gửi được. ${(e as Error).message}`;
  }
  busy.value = false;
}
</script>

<template>
  <div>
    <p v-if="call.reported || sent" role="status" class="py-3 text-center font-semibold">Đã báo cáo cho nhà mạng</p>
    <button v-else class="w-full rounded-xl border-2 border-current py-3.5 text-lg font-bold disabled:opacity-50" :disabled="busy" @click="report">
      Báo cáo cho nhà mạng
    </button>
    <p v-if="problem" role="alert" class="mt-2 text-center">{{ problem }}</p>
  </div>
</template>
