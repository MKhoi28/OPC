<script setup lang="ts">
// A message screenshot or QR photo, checked on the phone (Android app) or by POST /check/image. Used by both apps.
import { computed, onMounted, onUnmounted, ref } from "vue";
import { Camera, ImageUp, ScanQrCode } from "lucide-vue-next";
import { checkImage, imagesStayOnPhone, scanQr } from "./api";
import { flagText, imageVerdict, level } from "./format";
import LinkFinding from "./LinkFinding.vue";
import type { ImageResult, QrCode } from "./types";

const props = defineProps<{ operator?: boolean }>();

const preview = ref("");
const busy = ref(false);
const problem = ref("");
const result = ref<ImageResult>();
const dragging = ref(false);
let latest = 0; // a newer picture wins over a slower answer to an older one

const check = (file: Blob | null | undefined) => file && show(() => checkImage(file), URL.createObjectURL(file));
const scan = () => show(scanQr, "");
async function show(ask: () => Promise<ImageResult | undefined>, picture: string) {
  const mine = ++latest;
  URL.revokeObjectURL(preview.value);
  preview.value = picture;
  result.value = undefined;
  problem.value = "";
  busy.value = true;
  try {
    const r = await ask();
    if (mine === latest) result.value = r;
  } catch (e) {
    if (mine === latest) problem.value = (e as Error).message;
  }
  if (mine === latest) busy.value = false;
}
function pick(e: Event) {
  const input = e.target as HTMLInputElement;
  void check(input.files?.[0]);
  input.value = ""; // so the same file can be picked again
}
const paste = (e: ClipboardEvent) =>
  void check([...(e.clipboardData?.files ?? [])].find((f) => f.type.startsWith("image/")));
onMounted(() => addEventListener("paste", paste));
onUnmounted(() => {
  removeEventListener("paste", paste);
  URL.revokeObjectURL(preview.value);
});

const verdict = computed(() => result.value && imageVerdict(result.value, props.operator));
const TONE = {
  alarm: "bg-alarm text-deep",
  watch: "bg-watch text-deep",
  calm: "border border-calm bg-panel",
  plain: "border border-line bg-panel",
};
const QR_NAME = { vietqr: "Mã QR chuyển tiền", link: "Mã QR mở liên kết", other: "Mã QR khác" };
/** With several codes in one image, the coloured edge shows which one to worry about. */
const edge = (q: QrCode) =>
  q.alert || q.link?.alert ? "border-alarm" : q.flags.length || q.link?.flags.length ? "border-watch" : "border-line";
const money = (n: number, currency: string) => `${n.toLocaleString("vi-VN")} ${currency}`;
</script>

<template>
  <div class="space-y-5">
    <label
      class="relative flex items-center gap-4 rounded-xl border-2 border-dashed bg-panel p-5"
      :class="dragging ? 'border-white' : 'border-signal'"
      @dragover.prevent="dragging = true"
      @dragleave="dragging = false"
      @drop.prevent="(dragging = false), check($event.dataTransfer?.files[0])"
    >
      <img v-if="preview" :src="preview" alt="Ảnh đang kiểm tra" class="size-24 shrink-0 rounded-md object-cover object-top" />
      <ImageUp v-else class="size-10 shrink-0 text-signal" aria-hidden="true" />
      <span>
        <strong class="block">{{ preview ? "Chọn ảnh khác" : "Chọn ảnh tin nhắn hoặc mã QR" }}</strong>
        <span class="text-sm text-soft">
          <template v-if="operator">Kéo thả hoặc dán ảnh cũng được. </template>{{ imagesStayOnPhone ? "Ảnh được kiểm tra ngay trên máy, không gửi đi đâu." : "Ảnh không được lưu lại." }}
        </span>
      </span>
      <input type="file" accept="image/*" class="sr-only" @change="pick" />
    </label>

    <button v-if="!operator && imagesStayOnPhone" class="btn w-full py-3" @click="scan">
      <ScanQrCode class="size-5" aria-hidden="true" /> Quét mã QR
    </button>
    <label v-if="!operator" class="btn-quiet relative hidden w-full py-3 pointer-coarse:inline-flex">
      <Camera class="size-5" aria-hidden="true" /> Chụp ảnh
      <!-- Android's WebView opens the camera only for an input with "capture", and then nothing else -->
      <input type="file" accept="image/*" capture="environment" class="sr-only" @change="pick" />
    </label>

    <!-- always on the page: a screen reader misses a status that arrives together with its text -->
    <div role="status">
      <p v-if="busy">Đang đọc ảnh, mất khoảng 5 giây…</p>
      <div v-else-if="verdict" class="rounded-xl p-5" :class="TONE[verdict.tone]">
        <p class="text-xl font-bold">{{ verdict.title }}</p>
        <p class="mt-1">{{ verdict.advice }}</p>
      </div>
    </div>
    <p v-if="problem" role="alert" class="text-alarm">{{ problem }}</p>

    <div v-if="result" class="space-y-5 wrap-anywhere">
      <section v-for="(qr, i) in result.qr_codes" :key="i" class="border-l-4 pl-4" :class="edge(qr)">
        <h2 class="font-bold">
          {{ QR_NAME[qr.type] }}<template v-if="result.qr_codes.length > 1"> ({{ i + 1 }} trên {{ result.qr_codes.length }})</template>
        </h2>
        <p v-for="f in qr.flags" :key="f.code" :class="f.alert ? 'font-semibold text-alarm' : 'text-watch'">{{ flagText(f) }}</p>
        <dl v-if="qr.vietqr" class="mt-1 grid grid-cols-[auto_1fr] gap-x-4">
          <dt class="text-soft">Số tiền</dt>
          <dd class="font-bold">{{ qr.vietqr.amount === null ? "Người chuyển tự nhập" : money(qr.vietqr.amount, qr.vietqr.currency) }}</dd>
          <dt class="text-soft">Ngân hàng</dt>
          <dd>{{ qr.vietqr.bank === "?" ? `Không rõ (mã ${qr.vietqr.bin})` : qr.vietqr.bank }}</dd>
          <dt class="text-soft">Tài khoản</dt>
          <dd>{{ qr.vietqr.account }}<template v-if="qr.vietqr.name">, {{ qr.vietqr.name }}</template></dd>
          <template v-if="qr.vietqr.note">
            <dt class="text-soft">Nội dung</dt>
            <dd>{{ qr.vietqr.note }}</dd>
          </template>
        </dl>
        <LinkFinding v-else-if="qr.link" :link="qr.link" />
        <template v-else>
          <p class="text-soft">Không phải mã chuyển tiền hay liên kết, nên chưa được kiểm tra.</p>
          <p>{{ qr.data }}</p>
        </template>
      </section>

      <section v-if="result.text" class="border-l-4 border-line pl-4">
        <h2 class="font-bold">Chữ trong ảnh</h2>
        <p v-if="result.text_risk !== null" :class="level(result.text_risk) === 'high' && 'font-semibold text-alarm'">
          Mức rủi ro {{ result.text_risk }} trên 100
        </p>
        <p v-else class="text-watch">Chưa chấm được mức rủi ro của nội dung này.</p>
        <p v-if="result.reasons.length && level(result.text_risk ?? 0) !== 'low'" class="text-soft">
          Chủ yếu vì: {{ result.reasons.map((r) => `“${r.phrase}”`).join(", ") }}
        </p>
        <p class="mt-2 whitespace-pre-line">{{ result.text }}</p>
        <LinkFinding v-for="l in result.links" :key="l.url" :link="l" class="mt-3" />
      </section>
    </div>
  </div>
</template>
