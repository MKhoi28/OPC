<script setup lang="ts">
// Operator console: stream a call (standing in for the network's audio feed), watch the live
// transcript and risk, triage alerted calls. Never blocks or hangs up a call: a human decides.
import { computed, nextTick, onMounted, onUnmounted, reactive, ref } from "vue";
import { AlertTriangle, CheckCircle2, Play, Radio, Settings, Square } from "lucide-vue-next";
import { getCall, health, listCalls, settings, streamCall } from "../api/client";
import { RATE, decodeFile } from "../api/audio";
import { HOOK_LABELS, formatDuration, formatTime, highlight, reasons } from "../api/mapping";
import type { CallRow, CallSummary, Hook, ServerMsg, WindowMsg } from "../api/types";

const ALERT_AT = 75; // live_app's ALERT_THRESHOLD, for the gauge marker only

// --- connection ---
const online = ref<boolean | null>(null);
const showSettings = ref(false);
async function ping() {
  try {
    online.value = (await health()).status === "ok";
  } catch {
    online.value = false;
  }
}

// --- the simulated call ---
const audio = ref<{ name: string; pcm: Int16Array; buffer: AudioBuffer } | null>(null);
const caller = ref("0901234567");
const callee = ref(settings.myNumber);
const decodeError = ref("");

async function pick(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0];
  if (!file) return;
  decodeError.value = "";
  try {
    audio.value = { name: file.name, ...(await decodeFile(file)) };
  } catch {
    audio.value = null;
    decodeError.value = "Trình duyệt không đọc được tệp này (thử .m4a, .mp3 hoặc .wav).";
  }
}

const live = reactive({
  running: false,
  callId: "",
  windows: [] as WindowMsg[],
  risk: 0,
  alertAt: null as number | null,
  behind: 0,
  error: "",
});
let call: { stop: () => void } | null = null;
let player: AudioContext | null = null;

function onMsg(m: ServerMsg) {
  if (m.type === "started") {
    live.callId = m.call_id;
    player = new AudioContext(); // play the call aloud, in step with what is being sent
    const src = player.createBufferSource();
    src.buffer = audio.value!.buffer;
    src.connect(player.destination);
    src.start();
  } else if (m.type === "window") {
    live.windows.push(m);
    live.risk = m.call_risk;
    live.behind = 0;
    scrollDown();
  } else if (m.type === "alert") {
    live.alertAt = m.at_s;
  } else if (m.type === "lag") {
    live.behind = m.behind_s;
  } else if (m.type === "error") {
    live.error = m.message;
  }
}

async function start() {
  if (!audio.value) return;
  Object.assign(live, { running: true, callId: "", windows: [], risk: 0, alertAt: null, behind: 0, error: "" });
  selected.value = null;
  decision.value = "";
  const c = streamCall(audio.value.pcm, RATE, { caller: caller.value, callee: callee.value }, onMsg);
  call = c;
  await c.done;
  live.running = false;
  player?.close();
  player = null;
  refresh();
}

function stop() {
  call?.stop();
  player?.close();
  player = null;
}

// --- what the main panel shows: the live call, or a call picked from the queue ---
const selected = ref<CallSummary | null>(null);
const shown = computed(() =>
  selected.value
    ? {
        windows: selected.value.windows,
        risk: selected.value.max_call_risk,
        alertAt: selected.value.alert_at_s,
        caller: selected.value.caller,
        callee: selected.value.callee,
        callId: selected.value.call_id,
      }
    : { windows: live.windows, risk: live.risk, alertAt: live.alertAt, caller: caller.value, callee: callee.value, callId: live.callId },
);
const riskColor = (r: number) => (r >= ALERT_AT ? "bg-red-500" : r >= 40 ? "bg-amber-400" : "bg-emerald-500");
const mmss = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

// UI-only decisions for the demo (no backend endpoint yet)
const decision = ref<"" | "escalated" | "reviewed">("");
const decided = reactive<Record<string, "escalated" | "reviewed">>({});
function decide(d: "escalated" | "reviewed") {
  decision.value = d;
  if (shown.value.callId) decided[shown.value.callId] = d;
}

const transcriptEl = ref<HTMLElement | null>(null);
async function scrollDown() {
  await nextTick();
  transcriptEl.value?.scrollTo({ top: transcriptEl.value.scrollHeight, behavior: "smooth" });
}

// --- review queue ---
const rows = ref<CallRow[]>([]);
const onlyAlerts = ref(true);
const queue = computed(() => rows.value.filter((r) => !onlyAlerts.value || r.alert_at_s !== null));
async function refresh() {
  try {
    rows.value = await listCalls();
  } catch {
    /* the connection dot shows it */
  }
}
async function open(r: CallRow) {
  if (live.running) return; // keep the live call on screen
  selected.value = await getCall(r.call_id);
  decision.value = decided[r.call_id] ?? "";
  scrollDown();
}

const hookColor: Partial<Record<Hook, string>> = {
  authority_impersonation: "bg-violet-100 text-violet-800",
  urgency: "bg-amber-100 text-amber-800",
  fear_of_loss: "bg-orange-100 text-orange-800",
  credential_request: "bg-sky-100 text-sky-800",
  money_transfer: "bg-red-100 text-red-800",
  secrecy: "bg-fuchsia-100 text-fuchsia-800",
  reward_lure: "bg-lime-100 text-lime-800",
};

let timer: ReturnType<typeof setInterval>;
onMounted(() => {
  ping();
  refresh();
  timer = setInterval(() => {
    ping();
    refresh();
  }, 3000);
});
onUnmounted(() => clearInterval(timer));
</script>

<template>
  <div class="h-screen overflow-y-auto bg-slate-50 text-slate-900 select-text">
    <header class="sticky top-0 z-10 bg-white border-b border-slate-200">
      <div class="max-w-7xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-3">
        <div class="flex items-baseline gap-3 min-w-0">
          <span class="text-lg font-bold text-emerald-600">TraceOn</span>
          <span class="text-sm text-slate-500 truncate">Bảng điều khiển chống lừa đảo · Nhà mạng A</span>
        </div>
        <div class="flex items-center gap-3 shrink-0">
          <span class="flex items-center gap-1.5 text-xs text-slate-500">
            <span
              class="w-2 h-2 rounded-full"
              :class="online === null ? 'bg-slate-300' : online ? 'bg-emerald-500' : 'bg-red-500'"
            />
            {{ online === null ? "Đang kết nối" : online ? "Máy chủ hoạt động" : "Mất kết nối" }}
          </span>
          <button
            type="button"
            class="p-2 rounded-lg hover:bg-slate-100 cursor-pointer"
            aria-label="Cài đặt kết nối"
            @click="showSettings = !showSettings"
          >
            <Settings class="w-5 h-5 text-slate-500" />
          </button>
        </div>
      </div>
      <div v-if="showSettings" class="max-w-7xl mx-auto px-4 sm:px-6 pb-3 grid sm:grid-cols-[2fr_1fr] gap-2">
        <label class="text-xs text-slate-500">
          Địa chỉ máy chủ
          <input v-model.trim="settings.baseUrl" class="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm text-slate-900" />
        </label>
        <label class="text-xs text-slate-500">
          Token
          <input v-model.trim="settings.token" type="password" class="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm text-slate-900" />
        </label>
      </div>
    </header>

    <main class="max-w-7xl mx-auto px-4 sm:px-6 py-5 grid gap-5 lg:grid-cols-[1fr_380px]">
      <div class="space-y-5 min-w-0">
        <!-- stream a call -->
        <section class="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
          <h2 class="text-sm font-semibold flex items-center gap-2">
            <Radio class="w-4 h-4 text-slate-400" /> Luồng âm thanh cuộc gọi (mô phỏng mạng lưới)
          </h2>
          <div class="grid sm:grid-cols-3 gap-2">
            <label class="text-xs text-slate-500 sm:col-span-3">
              Tệp ghi âm cuộc gọi
              <input type="file" accept="audio/*,video/mp4" :disabled="live.running" class="mt-1 block w-full text-sm" @change="pick" />
            </label>
            <label class="text-xs text-slate-500">
              Số gọi đến
              <input v-model.trim="caller" :disabled="live.running" class="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm text-slate-900" />
            </label>
            <label class="text-xs text-slate-500">
              Thuê bao nhận
              <input v-model.trim="callee" :disabled="live.running" class="mt-1 w-full rounded-md border border-slate-300 px-2 py-1.5 text-sm text-slate-900" />
            </label>
            <div class="flex items-end">
              <button
                v-if="!live.running"
                type="button"
                :disabled="!audio"
                class="w-full flex items-center justify-center gap-2 rounded-md bg-emerald-600 text-white text-sm font-medium py-2 disabled:opacity-40 cursor-pointer"
                @click="start"
              >
                <Play class="w-4 h-4" /> Bắt đầu cuộc gọi
              </button>
              <button
                v-else
                type="button"
                class="w-full flex items-center justify-center gap-2 rounded-md bg-slate-800 text-white text-sm font-medium py-2 cursor-pointer"
                @click="stop"
              >
                <Square class="w-4 h-4" /> Kết thúc
              </button>
            </div>
          </div>
          <p v-if="audio" class="text-xs text-slate-500">{{ audio.name }} · {{ mmss(audio.buffer.duration) }}</p>
          <p v-if="decodeError" class="text-xs text-red-600">{{ decodeError }}</p>
          <p v-if="live.error" class="text-xs text-red-600">{{ live.error }}</p>
        </section>

        <!-- the call on screen -->
        <section class="bg-white rounded-xl border border-slate-200 p-4 space-y-4">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div class="text-sm">
              <span class="font-semibold">{{ shown.caller || "Số ẩn" }}</span>
              <span class="text-slate-400"> → {{ shown.callee || "—" }}</span>
            </div>
            <div class="flex items-center gap-2 text-xs">
              <span v-if="live.behind && !selected" class="px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
                Máy chủ chậm {{ live.behind.toFixed(0) }} s
              </span>
              <span v-if="live.running && !selected" class="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800">Đang diễn ra</span>
              <span v-else-if="selected" class="px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">Đã kết thúc</span>
            </div>
          </div>

          <!-- risk gauge -->
          <div>
            <div class="flex items-baseline justify-between">
              <span class="text-xs text-slate-500">Mức rủi ro cuộc gọi</span>
              <span class="text-3xl font-bold tabular-nums">{{ shown.risk }}</span>
            </div>
            <div class="relative mt-2 h-3 rounded-full bg-slate-100 overflow-hidden" role="meter" :aria-valuenow="shown.risk" aria-valuemin="0" aria-valuemax="100" aria-label="Mức rủi ro">
              <div class="h-full transition-all duration-500" :class="riskColor(shown.risk)" :style="{ width: `${shown.risk}%` }" />
              <div class="absolute top-0 bottom-0 w-0.5 bg-slate-700" :style="{ left: `${ALERT_AT}%` }" title="Ngưỡng cảnh báo" />
            </div>
          </div>

          <!-- alert -->
          <div v-if="shown.alertAt !== null" class="rounded-lg border border-red-200 bg-red-50 p-3 space-y-2">
            <div class="flex items-start gap-2 text-red-800">
              <AlertTriangle class="w-5 h-5 shrink-0 mt-0.5" />
              <div>
                <p class="font-semibold">Nguy cơ lừa đảo cao — chuyển quản trị viên xử lý</p>
                <p class="text-xs">Cảnh báo tại giây {{ shown.alertAt }}. TraceOn không tự chặn hay ngắt cuộc gọi; nhân viên quyết định.</p>
              </div>
            </div>
            <div v-if="!decision" class="flex gap-2">
              <button type="button" class="rounded-md bg-red-600 text-white text-sm px-3 py-1.5 cursor-pointer" @click="decide('escalated')">Chuyển xử lý</button>
              <button type="button" class="rounded-md border border-slate-300 bg-white text-sm px-3 py-1.5 cursor-pointer" @click="decide('reviewed')">Đánh dấu đã xem</button>
            </div>
            <p v-else class="flex items-center gap-1.5 text-sm text-slate-700">
              <CheckCircle2 class="w-4 h-4 text-emerald-600" />
              {{ decision === "escalated" ? "Đã chuyển quản trị viên xử lý" : "Đã xem, không xử lý thêm" }}
            </p>
          </div>

          <!-- transcript -->
          <div>
            <h3 class="text-xs text-slate-500 mb-2">Nội dung cuộc gọi (tự động chép lời, mỗi 2 giây)</h3>
            <div ref="transcriptEl" class="max-h-[420px] overflow-y-auto space-y-1.5 pr-1">
              <p v-if="!shown.windows.length" class="text-sm text-slate-400 py-6 text-center">
                Chọn tệp ghi âm và bắt đầu cuộc gọi, hoặc chọn một cuộc gọi trong hàng đợi.
              </p>
              <div v-for="w in shown.windows" :key="w.index" class="flex gap-3 text-sm leading-relaxed">
                <span class="text-xs text-slate-400 tabular-nums pt-0.5 w-10 shrink-0">{{ mmss(w.start_s) }}</span>
                <span v-if="w.status === 'silent'" class="text-slate-300">…</span>
                <span v-else-if="w.status === 'error'" class="text-xs text-red-600">Lỗi phân tích đoạn này</span>
                <span v-else>
                  <template v-for="(p, i) in highlight(w.transcript ?? '', w.flags)" :key="i">
                    <mark
                      v-if="p.hook && p.hook !== 'none'"
                      class="rounded px-0.5"
                      :class="hookColor[p.hook]"
                      :title="HOOK_LABELS[p.hook]"
                    >{{ p.text }}</mark>
                    <template v-else>{{ p.text }}</template>
                  </template>
                </span>
              </div>
            </div>
          </div>
        </section>
      </div>

      <!-- review queue -->
      <aside class="bg-white rounded-xl border border-slate-200 p-4 h-fit lg:sticky lg:top-20">
        <div class="flex items-center justify-between mb-3">
          <h2 class="text-sm font-semibold">Hàng đợi xem xét</h2>
          <label class="flex items-center gap-1.5 text-xs text-slate-500 cursor-pointer">
            <input v-model="onlyAlerts" type="checkbox" /> Chỉ cuộc gọi cảnh báo
          </label>
        </div>
        <p v-if="!queue.length" class="text-sm text-slate-400 py-6 text-center">Chưa có cuộc gọi nào.</p>
        <ul class="divide-y divide-slate-100">
          <li v-for="r in queue" :key="r.call_id">
            <button
              type="button"
              class="w-full text-left py-2.5 flex gap-3 hover:bg-slate-50 rounded-md px-1 cursor-pointer disabled:cursor-default"
              :class="selected?.call_id === r.call_id ? 'bg-slate-50' : ''"
              :disabled="live.running"
              @click="open(r)"
            >
              <span
                class="w-10 h-10 shrink-0 rounded-lg grid place-items-center text-sm font-bold text-white tabular-nums"
                :class="riskColor(r.max_call_risk)"
              >{{ r.max_call_risk }}</span>
              <span class="min-w-0 flex-1">
                <span class="flex justify-between gap-2 text-sm">
                  <span class="font-medium truncate">{{ r.caller || "Số ẩn" }} → {{ r.callee || "—" }}</span>
                  <span v-if="r.active" class="text-xs text-emerald-700 shrink-0">Đang gọi</span>
                </span>
                <span class="block text-xs text-slate-400">{{ formatTime(r.started_at) }} · {{ formatDuration(r.duration_s) }}</span>
                <span v-if="reasons(r.hooks).length" class="block text-xs text-slate-500 truncate">{{ reasons(r.hooks).join(" · ") }}</span>
                <span v-if="decided[r.call_id]" class="block text-xs text-emerald-700">
                  {{ decided[r.call_id] === "escalated" ? "Đã chuyển xử lý" : "Đã xem" }}
                </span>
              </span>
            </button>
          </li>
        </ul>
      </aside>
    </main>
  </div>
</template>
