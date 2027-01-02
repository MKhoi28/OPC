<script setup lang="ts">
// The subscriber's app: consent, a warning during a scam call, a log of analysed calls, the
// message guard (Android only) and the image check.
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { ImageUp, MessageSquareText, Phone, Settings } from "lucide-vue-next";
import { imagesStayOnPhone, listCalls, settings } from "../shared/api";
import ConnectionForm from "../shared/ConnectionForm.vue";
import ImageCheck from "../shared/ImageCheck.vue";
import type { CallRow } from "../shared/types";
import CallDetail from "./CallDetail.vue";
import CallHome from "./CallHome.vue";
import { guard, onWarningTapped } from "./messages";
import Messages from "./Messages.vue";
import ScamWarning from "./ScamWarning.vue";

const POLL_MS = 2000; // the server has something new every 2 s window

const tab = ref<"calls" | "messages" | "image" | "settings">("calls");
const rows = ref<CallRow[]>([]);
const offline = ref("");
const openId = ref<string>();
const openChat = ref<number>();
const logExtended = ref(false); // kept here so that it survives opening a call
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
onMounted(() =>
  onWarningTapped((id) => {
    tab.value = "messages";
    openChat.value = id;
  }),
);
onUnmounted(() => {
  gone = true;
  clearTimeout(timer);
});
watch(() => settings.protection, poll);
watch(() => settings.myNumber, () => (rows.value = [])); // another subscriber's calls

const TABS = [
  { id: "calls", name: "Cuộc gọi", icon: Phone },
  ...(guard ? [{ id: "messages", name: "Tin nhắn", icon: MessageSquareText } as const] : []),
  { id: "image", name: "Kiểm tra ảnh", icon: ImageUp },
  { id: "settings", name: "Cài đặt", icon: Settings },
] as const;
</script>

<template>
  <div class="relative mx-auto flex h-full max-w-md flex-col bg-navy text-[17px]">
    <ScamWarning v-if="warning" :key="warning.call_id" :call="warning" @close="seen.push(warning.call_id)" />

    <!-- under the phone's status bar; outside the scrolling part, so text never slides behind the clock -->
    <div class="h-[env(safe-area-inset-top)] shrink-0 bg-deep" />
    <div class="min-h-0 flex-1 overflow-y-auto">
      <CallDetail v-if="opened && settings.protection && tab === 'calls'" :key="opened.call_id" :row="opened" @back="openId = undefined" />

      <CallHome v-else-if="tab === 'calls'" v-model:extended="logExtended" :calls="calls" :offline="offline" @open="openId = $event" />

      <Messages v-else-if="tab === 'messages'" v-model:open="openChat" />

      <main v-else-if="tab === 'image'" class="px-5 py-8">
        <h1 class="text-2xl font-bold">Kiểm tra tin nhắn hoặc mã QR</h1>
        <p class="mt-1 mb-5 text-soft">Chụp màn hình tin nhắn, hoặc chụp mã QR bạn định quét.</p>
        <ImageCheck />
      </main>

      <main v-else class="space-y-6 px-5 py-8">
        <h1 class="text-2xl font-bold">Cài đặt</h1>
        <label class="block">Số điện thoại của bạn<input v-model.trim="settings.myNumber" class="field" inputmode="tel" /></label>
        <label class="flex items-center justify-between gap-4">
          <span>
            <strong class="block">Báo động lớn</strong>
            <span id="loud-alarm-note" class="block text-base text-soft">Cảnh báo kêu to qua loa ngoài. Người gọi có thể nghe thấy.</span>
          </span>
          <input v-model="settings.loudAlarm" type="checkbox" role="switch" aria-label="Báo động lớn" aria-describedby="loud-alarm-note" class="size-7 shrink-0 accent-signal" />
        </label>
        <details>
          <summary class="font-semibold">Kết nối máy chủ</summary>
          <ConnectionForm class="mt-4" />
        </details>
        <div class="space-y-2 text-soft">
          <h2 class="font-bold text-white">Quyền riêng tư</h2>
          <p>TraceOn chỉ phân tích khi bạn đồng ý, và không lưu bản ghi âm hay ảnh bạn gửi kiểm tra.</p>
          <p v-if="imagesStayOnPhone">Ảnh được kiểm tra ngay trên máy. Bộ đọc chữ ML Kit của Google có gửi cho Google số liệu về cách nó hoạt động, nhưng không gửi ảnh hay nội dung trong ảnh.</p>
          <p v-if="guard">Tin nhắn SMS, Zalo và Messenger được kiểm tra ngay trên máy, không gửi đi đâu, và tự xoá khỏi TraceOn sau 7 ngày.</p>
          <p>Khi bạn bấm “Mở thử an toàn”, chỉ địa chỉ liên kết được gửi tới máy chủ TraceOn.</p>
          <p>TraceOn không bao giờ tự chặn hay ngắt cuộc gọi của bạn.</p>
        </div>
      </main>
    </div>

    <nav class="grid auto-cols-fr grid-flow-col border-t border-line bg-deep pb-[env(safe-area-inset-bottom)]">
      <button
        v-for="t in TABS"
        :key="t.id"
        class="flex flex-col items-center gap-1 py-2.5 text-sm"
        :class="tab === t.id ? 'font-bold text-signal' : 'text-soft'"
        :aria-current="tab === t.id ? 'page' : undefined"
        @click="(tab = t.id), (openId = undefined), (openChat = undefined)"
      >
        <component :is="t.icon" class="size-6" aria-hidden="true" /> {{ t.name }}
      </button>
    </nav>
  </div>
</template>
