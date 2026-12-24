<script setup lang="ts">
// Stands in for the operator's network: feeds a recording or the microphone to the server.
import { onUnmounted, ref, shallowRef } from "vue";
import { Mic, Play, Square } from "lucide-vue-next";
import { settings } from "../shared/api";
import { clock } from "../shared/format";
import { decode, streamFile, streamMic, type LiveCall, type Meta } from "../shared/stream";
import type { ServerMsg } from "../shared/types";

const emit = defineEmits<{ message: [m: ServerMsg, meta: Meta]; end: [] }>();

const audio = shallowRef<AudioBuffer>();
const fileName = ref("");
const caller = ref("0901234567");
const callee = ref(settings.myNumber);
const problem = ref("");
const call = shallowRef<LiveCall>();
const busy = ref(false);

async function pick(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0];
  if (!file) return;
  problem.value = "";
  audio.value = undefined;
  fileName.value = file.name;
  try {
    audio.value = await decode(file);
  } catch (err) {
    problem.value = (err as Error).message;
  }
}

async function start(source: "file" | "mic") {
  problem.value = "";
  busy.value = true;
  const meta = { caller: caller.value, callee: callee.value };
  const onMsg = (m: ServerMsg) => {
    if (m.type === "error") problem.value = explain(m.message);
    emit("message", m, meta);
  };
  try {
    call.value = await (source === "mic" ? streamMic(meta, onMsg) : streamFile(audio.value!, meta, onMsg));
    await call.value.done;
  } catch (e) {
    problem.value = (e as Error).message;
  }
  call.value = undefined;
  busy.value = false;
  emit("end");
}
onUnmounted(() => call.value?.stop());

function explain(message: string): string {
  if (message === "bad token") return "Sai mã truy cập. Nhập lại mã trong phần “Kết nối máy chủ”.";
  if (message === "origin not allowed") return "Máy chủ chưa cho phép địa chỉ này. Thêm nó vào ALLOWED_ORIGINS rồi khởi động lại.";
  if (message.startsWith("server busy")) return "Máy chủ đang phân tích đủ số cuộc gọi. Hãy đợi một cuộc kết thúc.";
  if (message.startsWith("call limit")) return "Cuộc gọi đã chạm giới hạn 15 phút nên dừng tại đây.";
  return message;
}
</script>

<template>
  <section class="border-b border-line px-6 py-4" aria-label="Nguồn âm thanh">
    <div class="flex flex-wrap items-end gap-3">
      <label class="btn-quiet max-w-64" :class="busy && 'pointer-events-none opacity-45'">
        <span class="truncate">{{ fileName || "Chọn tệp ghi âm" }}</span>
        <span v-if="audio" class="font-normal text-soft">{{ clock(audio.duration) }}</span>
        <input type="file" accept="audio/*,video/mp4,.m4a" class="sr-only" :disabled="busy" @change="pick" />
      </label>
      <label class="w-36 text-sm text-soft">Số gọi đến<input v-model.trim="caller" class="field" maxlength="64" :disabled="busy" /></label>
      <label class="w-36 text-sm text-soft">Thuê bao nhận<input v-model.trim="callee" class="field" maxlength="64" :disabled="busy" /></label>
      <button v-if="busy" class="btn" @click="call?.stop()"><Square class="size-4" aria-hidden="true" /> Kết thúc</button>
      <template v-else>
        <button class="btn" :disabled="!audio" @click="start('file')"><Play class="size-4" aria-hidden="true" /> Phát cuộc gọi</button>
        <button class="btn-quiet" @click="start('mic')"><Mic class="size-4" aria-hidden="true" /> Dùng micro</button>
      </template>
    </div>
    <p v-if="problem" role="alert" class="mt-2 text-alarm">{{ problem }}</p>
  </section>
</template>
