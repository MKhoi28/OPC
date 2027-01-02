<script setup lang="ts">
// The message guard: consent, what Android still has to allow, and the chats of the last 7 days.
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from "vue";
import { ArrowLeft } from "lucide-vue-next";
import { recallOpened } from "../shared/api";
import { level, messageVerdict, when, whenShort, type Tone } from "../shared/format";
import LinkFinding from "../shared/LinkFinding.vue";
import { guard, guardState, listChats, listMessages, type Chat, type Message } from "./messages";
import StatusShield, { type Shield } from "./StatusShield.vue";

const POLL_MS = 2000;

const openId = defineModel<number>("open");
const state = ref(guardState());
const chats = ref<Chat[]>([]);
const messages = ref<Message[]>([]);
const confirming = ref(false);
const question = ref<HTMLElement>();
const stopped = ref(0); // polls in a row without a running guard
const opened = computed(() => chats.value.find((c) => c.id === openId.value));

function refresh() {
  if (document.hidden) return;
  state.value = guardState();
  const { enabled, canRead, running } = state.value;
  stopped.value = enabled && canRead && !running ? stopped.value + 1 : 0; // it takes a moment to start
  if (stopped.value === 2) guard!.restart();
  chats.value = listChats();
  for (const c of chats.value) recallOpened(c.result?.links);
  messages.value = opened.value ? listMessages(opened.value.id) : [];
}
watch(openId, refresh); // also when a tapped warning opens a chat
function setEnabled(e: Event) {
  const on = (e.target as HTMLInputElement).checked;
  guard!.setEnabled(on);
  refresh();
  if (on && !state.value.canRead) guard!.askToRead();
}
async function askToClear() {
  confirming.value = true;
  await nextTick();
  question.value?.scrollIntoView({ block: "end" }); // it opens at the end of a long list
}
function clear() {
  guard!.clear();
  confirming.value = false;
  refresh();
}

let timer: ReturnType<typeof setInterval>;
onMounted(() => {
  refresh();
  timer = setInterval(refresh, POLL_MS);
  document.addEventListener("visibilitychange", refresh); // back from Android's settings
});
onUnmounted(() => {
  clearInterval(timer);
  document.removeEventListener("visibilitychange", refresh);
});

const SHIELD: Record<Tone, Shield> = { alarm: "alert", watch: "watch", calm: "safe", plain: "none" };
const CARD: Record<Tone, string> = { alarm: "border-alarm", watch: "border-watch", calm: "border-calm", plain: "border-line" };
</script>

<template>
  <main v-if="opened" class="space-y-6 px-5 py-5 text-pretty wrap-anywhere">
    <button class="-ml-2 flex items-center gap-2 rounded-md p-2 font-semibold" @click="openId = undefined">
      <ArrowLeft class="size-6" aria-hidden="true" /> Tin nhắn gần đây
    </button>
    <div>
      <h1 class="text-3xl font-bold">{{ opened.name }}</h1>
      <p class="text-soft">{{ opened.app }}</p>
    </div>
    <div class="rounded-xl border bg-panel p-5" :class="CARD[messageVerdict(opened.result).tone]">
      <p class="text-xl font-bold" :class="messageVerdict(opened.result).tone === 'alarm' && 'text-alarm'">{{ messageVerdict(opened.result).title }}</p>
      <p class="mt-1">{{ messageVerdict(opened.result).advice }}</p>
      <p v-if="opened.result?.reasons.length && level(opened.result.risk) !== 'low'" class="mt-3 text-soft">
        Chủ yếu vì: {{ opened.result.reasons.map((r) => `“${r.phrase}”`).join(", ") }}
      </p>
      <LinkFinding v-for="l in opened.result?.links" :key="l.url" :link="l" class="mt-3" />
    </div>
    <section>
      <h2 class="mb-3 font-bold">Tin nhắn đã nhận</h2>
      <ul class="space-y-3">
        <li v-for="(m, i) in messages" :key="i" class="rounded-xl bg-panel px-4 py-3">
          <p class="whitespace-pre-line">{{ m.text }}</p>
          <p class="mt-1 text-sm text-soft">{{ when(m.at) }}</p>
        </li>
      </ul>
    </section>
  </main>

  <main v-else class="space-y-6 px-5 py-8 text-pretty">
    <h1 class="text-2xl font-bold">Kiểm tra tin nhắn</h1>
    <!-- only the switch itself can be tapped: it is the consent to read messages -->
    <div class="flex items-center justify-between gap-4">
      <span>
        <strong class="block">Bảo vệ tin nhắn</strong>
        <span id="guard-note" class="block text-base text-soft">Cảnh báo tin nhắn lừa đảo trong SMS, Zalo và Messenger.</span>
      </span>
      <label class="relative -m-2 p-2">
        <input :checked="state.enabled" type="checkbox" role="switch" class="peer sr-only" aria-label="Bảo vệ tin nhắn" aria-describedby="guard-note" @change="setEnabled" />
        <!-- a small version of the switch on the first screen -->
        <span
          class="relative block h-9 w-16 shrink-0 rounded-full bg-line transition-colors duration-300 peer-checked:bg-calm peer-focus-visible:outline-3 peer-focus-visible:outline-offset-4 peer-focus-visible:outline-signal after:absolute after:top-1 after:left-1 after:size-7 after:rounded-full after:bg-white after:transition-transform after:duration-300 peer-checked:after:translate-x-7"
          aria-hidden="true"
        />
      </label>
    </div>

    <ul v-if="!state.enabled" class="list-disc space-y-1 pl-5 text-soft">
      <li>Tin nhắn được kiểm tra ngay trên máy, không gửi đi đâu.</li>
      <li>Nhật ký tự xoá sau 7 ngày. Bạn có thể xoá bất cứ lúc nào.</li>
      <li>TraceOn chỉ cảnh báo, không chặn hay xoá tin nhắn của bạn.</li>
      <li>Android sẽ hỏi quyền đọc thông báo. Quyền này cho phép đọc mọi thông báo, nhưng TraceOn bỏ qua các ứng dụng khác.</li>
    </ul>

    <div v-else-if="!state.canRead" role="status" class="space-y-3 rounded-xl border border-watch bg-panel p-5">
      <p class="font-bold">Chưa đọc được tin nhắn</p>
      <p>Hãy bật TraceOn trong mục quyền đọc thông báo của Android.</p>
      <button class="btn w-full py-3" @click="guard!.askToRead()">Mở cài đặt thông báo</button>
      <template v-if="state.mayBeRestricted">
        <p class="text-base text-soft">Nếu Android không cho bật: mở thông tin ứng dụng, bấm dấu ba chấm, chọn “Cho phép cài đặt bị hạn chế”, rồi thử lại.</p>
        <button class="btn-quiet w-full py-3" @click="guard!.openAppInfo()">Mở thông tin ứng dụng</button>
      </template>
    </div>

    <div v-else-if="stopped > 4" role="status" class="space-y-3 rounded-xl border border-watch bg-panel p-5">
      <p class="font-bold">Bảo vệ tin nhắn chưa chạy</p>
      <p>Điện thoại đang chặn TraceOn chạy nền, nên tin nhắn mới không được kiểm tra. Hãy mở thông tin ứng dụng và bật “Tự khởi chạy” (Autostart).</p>
      <button class="btn w-full py-3" @click="guard!.openAppInfo()">Mở thông tin ứng dụng</button>
    </div>

    <div v-else-if="!state.canWarn" role="status" class="space-y-3 rounded-xl border border-watch bg-panel p-5">
      <p class="font-bold">Chưa hiện được cảnh báo</p>
      <p>Hãy cho phép TraceOn gửi thông báo để được báo ngay khi có tin lừa đảo.</p>
      <button class="btn w-full py-3" @click="guard!.askToWarn()">Cho phép thông báo</button>
    </div>

    <section v-if="chats.length" aria-labelledby="chats-title">
      <h2 id="chats-title" class="mb-1 font-bold">Tin nhắn gần đây</h2>
      <ul>
        <li v-for="c in chats" :key="c.id">
          <button class="flex w-full items-center gap-x-3 rounded-xl py-2.5 text-left" @click="openId = c.id">
            <StatusShield :status="SHIELD[messageVerdict(c.result).tone]" />
            <span class="min-w-0 flex-1">
              <span class="block truncate text-lg">{{ c.name }}</span>
              <span class="block truncate text-base text-soft">{{ c.last }}</span>
              <span class="block text-sm text-soft">{{ whenShort(c.at) }} qua {{ c.app }}</span>
            </span>
            <span class="w-26 shrink-0 text-right text-sm text-balance text-soft">{{ messageVerdict(c.result).short }}</span>
          </button>
        </li>
      </ul>
      <div v-if="confirming" ref="question" class="mt-4 scroll-mb-5 space-y-3 rounded-xl border border-line bg-panel p-5">
        <p>Xoá mọi tin nhắn TraceOn đã lưu? Tin nhắn trong SMS, Zalo và Messenger vẫn còn.</p>
        <div class="grid grid-cols-2 gap-3">
          <button class="btn-quiet py-3" @click="confirming = false">Giữ lại</button>
          <button class="btn py-3" @click="clear">Xoá hết</button>
        </div>
      </div>
      <button v-else class="btn-quiet mt-4 w-full py-3" @click="askToClear">Xoá toàn bộ nhật ký</button>
    </section>
    <p v-else-if="state.enabled && state.canRead" class="text-soft">Chưa có tin nhắn nào. TraceOn chỉ đọc tin đến sau khi bạn bật.</p>
  </main>
</template>
