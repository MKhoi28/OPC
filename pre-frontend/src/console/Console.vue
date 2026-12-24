<script setup lang="ts">
// The operator's console: watch calls, decide on the alerted ones, check reported images.
import { computed, onMounted, onUnmounted, ref } from "vue";
import { decideCall, getCall, health, listCalls } from "../shared/api";
import ConnectionForm from "../shared/ConnectionForm.vue";
import ImageCheck from "../shared/ImageCheck.vue";
import type { CallRow, CallSummary, Decision, Health, ServerMsg } from "../shared/types";
import CallFeed from "./CallFeed.vue";
import CallView from "./CallView.vue";
import CallQueue from "./CallQueue.vue";

const POLL_MS = 2000; // the server has something new every 2 s window

const tab = ref<"calls" | "images">("calls");
const server = ref<Health>();
const trouble = ref("");
const rows = ref<CallRow[]>([]);
const opened = ref<CallSummary>();
const live = ref<CallSummary>(); // the call this console is feeding
const behind = ref(0);
const problem = ref("");
const search = ref("");
const connection = ref<HTMLDialogElement>();

const shown = computed(() => {
  const call = opened.value ?? live.value;
  const row = rows.value.find((r) => r.call_id === call?.call_id); // newer report and decision
  return call && row ? { ...call, reported: row.reported, decision: row.decision } : call;
});

async function open(id: string) {
  problem.value = "";
  if (id === live.value?.call_id) {
    opened.value = undefined;
    return;
  }
  try {
    opened.value = await getCall(id);
  } catch (e) {
    problem.value = (e as Error).message;
  }
}

async function decide(value: Decision) {
  const id = shown.value!.call_id;
  problem.value = "";
  try {
    const row = await decideCall(id, value);
    rows.value = rows.value.map((r) => (r.call_id === id ? row : r));
  } catch (e) {
    problem.value = (e as Error).message;
  }
}

function onStream(m: ServerMsg, meta: { caller: string; callee: string }) {
  if (m.type === "started") {
    opened.value = undefined;
    behind.value = 0;
    live.value = {
      type: "summary", call_id: m.call_id, ...meta, active: true, max_call_risk: 0, alert_at_s: null,
      started_at: Date.now() / 1000, duration_s: 0, hooks: [], reported: false, decision: null,
      transcript: "", windows: [],
    };
  } else if (m.type === "summary") {
    live.value = m;
  } else if (live.value && m.type === "window") {
    live.value.windows.push(m);
    live.value.max_call_risk = Math.max(live.value.max_call_risk, m.call_risk);
    live.value.duration_s = m.end_s;
    behind.value = 0;
  } else if (live.value && m.type === "alert") {
    live.value.alert_at_s = m.at_s;
  } else if (m.type === "lag") {
    behind.value = m.behind_s;
  }
}
function onFeedEnd() {
  if (live.value) live.value.active = false; // also when the connection dropped
  behind.value = 0;
}

async function poll() {
  try {
    [server.value, rows.value] = await Promise.all([health(), listCalls()]);
    trouble.value = "";
    const id = opened.value?.active && opened.value.call_id;
    if (id) {
      const fresh = await getCall(id);
      if (opened.value?.call_id === id) opened.value = fresh;
    }
  } catch (e) {
    trouble.value = (e as Error).message.split(".")[0]; // the header has room for one sentence
  }
}
let timer: ReturnType<typeof setTimeout>;
let gone = false;
async function loop() {
  await poll();
  if (!gone) timer = setTimeout(loop, POLL_MS);
}
onMounted(loop);
onUnmounted(() => {
  gone = true;
  clearTimeout(timer);
});
</script>

<template>
  <div class="flex h-full flex-col">
    <header class="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-line bg-deep px-5 py-3">
      <span class="flex items-center gap-3 text-lg font-bold tracking-[0.2em]"><img src="/logo.svg" alt="" class="h-6" /> TRACEON</span>
      <nav class="flex gap-1">
        <button
          v-for="[id, name] in [['calls', 'Cuộc gọi'], ['images', 'Tin nhắn và mã QR']] as const"
          :key="id"
          class="rounded-md px-3 py-1.5"
          :class="tab === id ? 'bg-white font-semibold text-navy' : 'hover:bg-white/10'"
          :aria-current="tab === id ? 'page' : undefined"
          @click="tab = id"
        >
          {{ name }}
        </button>
      </nav>
      <button class="ml-auto flex items-center gap-2 rounded-md px-3 py-1.5 hover:bg-white/10" @click="connection?.showModal()">
        <span class="size-2.5 rounded-full" :class="trouble ? 'bg-alarm' : server ? 'bg-calm' : 'bg-beam'" />
        {{ trouble || (server ? "Đã kết nối" : "Đang kết nối") }}
      </button>
    </header>
    <p v-if="server?.model === 'stub'" class="bg-watch px-5 py-1.5 text-sm text-deep">
      Máy chủ đang chạy thử: lời thoại và mức rủi ro là kịch bản có sẵn, không phải kết quả thật.
    </p>

    <main v-show="tab === 'calls'" class="flex min-h-0 flex-1 flex-col max-lg:overflow-y-auto lg:grid lg:grid-cols-[21rem_1fr] lg:grid-rows-1">
      <CallQueue v-model:search="search" :rows="rows" :current="shown?.call_id" @open="open" />
      <div class="flex flex-col bg-panel max-lg:order-first max-lg:shrink-0 lg:min-h-0">
        <CallFeed @message="onStream" @end="onFeedEnd" />
        <p v-if="problem" role="alert" class="px-6 pt-4 text-alarm">{{ problem }}</p>
        <CallView
          v-if="shown"
          :key="shown.call_id"
          :call="shown"
          :behind="opened ? 0 : behind"
          @decide="decide"
          @history="search = $event"
        />
        <p v-else class="m-auto max-w-md p-8 text-center text-soft">
          Chọn một cuộc gọi trong danh sách, hoặc chọn một tệp ghi âm ở trên rồi bấm “Phát cuộc gọi”.
        </p>
      </div>
    </main>
    <main v-if="tab === 'images'" class="min-h-0 flex-1 overflow-y-auto">
      <div class="mx-auto max-w-2xl p-6">
        <h1 class="mb-4 text-2xl font-bold">Kiểm tra ảnh thuê bao gửi đến</h1>
        <ImageCheck operator />
      </div>
    </main>

    <dialog ref="connection" class="m-auto w-[min(28rem,92vw)] rounded-xl border border-line bg-navy p-6 text-white backdrop:bg-deep/70" aria-labelledby="connection-title">
      <h2 id="connection-title" class="mb-4 text-xl font-bold">Kết nối máy chủ</h2>
      <ConnectionForm />
      <button class="btn mt-5 w-full" @click="connection?.close()">Đóng</button>
    </dialog>
  </div>
</template>
