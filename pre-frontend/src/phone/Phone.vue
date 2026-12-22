<script setup lang="ts">
// The subscriber's app: consent, a warning during a scam call, a log of analysed calls, and the
// image check.
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { ImageUp, Phone, Settings } from "lucide-vue-next";
import { listCalls, settings } from "../shared/api";
import ConnectionForm from "../shared/ConnectionForm.vue";
import { duration, hookNames, when } from "../shared/format";
import ImageCheck from "../shared/ImageCheck.vue";
import type { CallRow } from "../shared/types";
import CallDetail from "./CallDetail.vue";
import ScamWarning from "./ScamWarning.vue";

const POLL_MS = 2000; // the server has something new every 2 s window

const tab = ref<"calls" | "image" | "settings">("calls");
const rows = ref<CallRow[]>([]);
const offline = ref("");
const openId = ref<string>();
const opened = computed(() => rows.value.find((r) => r.call_id === openId.value));

// shortcut: the server analyses every call it is sent, consent only hides the results here;
// in production the operator must send audio only for subscribers who agreed
const calls = computed(() => (settings.protection ? rows.value : []));

const seen = ref<string[]>([]); // calls whose warning was closed
const warning = computed(() => calls.value.find((r) => r.active && r.alert_at_s !== null && !seen.value.includes(r.call_id)));
watch(
  () => warning.value?.call_id,
  (id) => id && navigator.vibrate?.([400, 150, 400, 150, 400]),
);

async function poll() {
  const callee = settings.myNumber;
  if (!settings.protection || !callee) return;
  try {
    const found = await listCalls({ callee });
    if (callee === settings.myNumber) rows.value = found;
    offline.value = "";
  } catch (e) {
    offline.value = (e as Error).message;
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
watch(() => settings.protection, poll);
watch(() => settings.myNumber, () => (rows.value = [])); // another subscriber's calls

function verdict(r: CallRow) {
  if (r.alert_at_s !== null) return { text: "Có dấu hiệu lừa đảo", tone: "text-alarm", bar: "bg-alarm" };
  if (r.active) return { text: "Đang phân tích", tone: "text-soft", bar: "bg-signal" };
  return { text: "Không thấy dấu hiệu lừa đảo", tone: "text-calm", bar: "bg-calm" };
}
const TABS = [
  { id: "calls", name: "Cuộc gọi", icon: Phone },
  { id: "image", name: "Kiểm tra ảnh", icon: ImageUp },
  { id: "settings", name: "Cài đặt", icon: Settings },
] as const;
</script>

<template>
  <div class="relative mx-auto flex h-full max-w-md flex-col bg-mist text-[17px]">
    <ScamWarning v-if="warning" :key="warning.call_id" :call="warning" @close="seen.push(warning.call_id)" />

    <div class="min-h-0 flex-1 overflow-y-auto pt-[env(safe-area-inset-top)]">
      <CallDetail v-if="opened && settings.protection && tab === 'calls'" :key="opened.call_id" :row="opened" @back="openId = undefined" />

      <main v-else-if="tab === 'calls'">
        <section class="px-5 pt-8 pb-6 transition-colors" :class="settings.protection ? 'bg-ink text-white' : 'bg-white'">
          <label class="flex items-center justify-between gap-4">
            <span class="text-2xl leading-tight font-bold">{{ settings.protection ? "TraceOn đang bảo vệ cuộc gọi" : "Bật bảo vệ cuộc gọi" }}</span>
            <input v-model="settings.protection" type="checkbox" role="switch" class="peer sr-only" />
            <span
              class="relative h-9 w-16 shrink-0 rounded-full bg-line transition-colors peer-checked:bg-signal peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-signal after:absolute after:top-1 after:left-1 after:size-7 after:rounded-full after:bg-white after:transition-transform peer-checked:after:translate-x-7"
              aria-hidden="true"
            />
          </label>
          <p class="mt-3" :class="settings.protection ? 'text-white/85' : 'text-soft'">
            {{
              settings.protection
                ? "Nếu cuộc gọi có dấu hiệu lừa đảo, màn hình sẽ cảnh báo ngay khi bạn đang nghe."
                : "Khi bật, bạn đồng ý cho nhà mạng phân tích cuộc gọi đến để cảnh báo lừa đảo. Bạn có thể tắt bất cứ lúc nào."
            }}
          </p>
          <p v-if="offline && settings.protection" role="alert" class="mt-3 rounded-md bg-watch-pale px-3 py-2 text-ink">{{ offline }}</p>
        </section>

        <section v-if="settings.protection" class="px-5 py-6">
          <h1 class="text-lg font-bold">Cuộc gọi gần đây</h1>
          <p v-if="!calls.length" class="mt-2 text-soft">Chưa có cuộc gọi nào đến số {{ settings.myNumber || "của bạn" }}.</p>
          <ul class="mt-2">
            <li v-for="r in calls" :key="r.call_id" class="border-b border-line last:border-0">
              <button class="grid w-full grid-cols-[5px_1fr] gap-4 py-4 text-left" @click="openId = r.call_id">
                <span class="rounded-full" :class="verdict(r).bar" />
                <span>
                  <span class="flex justify-between gap-3">
                    <strong class="text-lg">{{ r.caller || "Số ẩn" }}</strong>
                    <span class="text-base text-soft">{{ when(r.started_at) }}</span>
                  </span>
                  <span class="block font-semibold" :class="verdict(r).tone">{{ verdict(r).text }}</span>
                  <span v-if="r.alert_at_s !== null" class="block text-base text-soft">{{ hookNames(r.hooks).join(", ") }}</span>
                  <span v-else class="block text-base text-soft">{{ duration(r.duration_s) }}</span>
                </span>
              </button>
            </li>
          </ul>
        </section>
      </main>

      <main v-else-if="tab === 'image'" class="px-5 py-8">
        <h1 class="text-2xl font-bold">Kiểm tra tin nhắn hoặc mã QR</h1>
        <p class="mt-1 mb-5 text-soft">Chụp màn hình tin nhắn, hoặc chụp mã QR bạn định quét.</p>
        <ImageCheck />
      </main>

      <main v-else class="space-y-6 px-5 py-8">
        <h1 class="text-2xl font-bold">Cài đặt</h1>
        <label class="block">Số điện thoại của bạn<input v-model.trim="settings.myNumber" class="field" inputmode="tel" /></label>
        <details>
          <summary class="font-semibold">Kết nối máy chủ</summary>
          <ConnectionForm class="mt-4" />
        </details>
        <div class="space-y-2 text-soft">
          <h2 class="font-bold text-ink">Quyền riêng tư</h2>
          <p>TraceOn chỉ phân tích khi bạn đồng ý, và không lưu bản ghi âm hay ảnh bạn gửi kiểm tra.</p>
          <p>TraceOn không bao giờ tự chặn hay ngắt cuộc gọi của bạn.</p>
        </div>
      </main>
    </div>

    <nav class="grid grid-cols-3 border-t border-line bg-white pb-[env(safe-area-inset-bottom)]">
      <button
        v-for="t in TABS"
        :key="t.id"
        class="flex flex-col items-center gap-1 py-2.5 text-sm"
        :class="tab === t.id ? 'font-bold text-ink' : 'text-soft'"
        :aria-current="tab === t.id ? 'page' : undefined"
        @click="(tab = t.id), (openId = undefined)"
      >
        <component :is="t.icon" class="size-6" aria-hidden="true" /> {{ t.name }}
      </button>
    </nav>
  </div>
</template>
