<script setup lang="ts">
// A message screenshot or QR photo, checked by POST /check/image. Used by both apps.
import { computed, onMounted, onUnmounted, ref } from "vue";
import { ImageUp } from "lucide-vue-next";
import { checkImage } from "./api";
import { flagText, level } from "./format";
import LinkFinding from "./LinkFinding.vue";
import type { ImageResult } from "./types";

const props = defineProps<{ operator?: boolean }>();

const preview = ref("");
const busy = ref(false);
const problem = ref("");
const result = ref<ImageResult>();
const dragging = ref(false);
let latest = 0; // a newer picture wins over a slower answer to an older one

async function check(file: Blob | null | undefined) {
  if (!file) return;
  const mine = ++latest;
  URL.revokeObjectURL(preview.value);
  preview.value = URL.createObjectURL(file);
  result.value = undefined;
  problem.value = "";
  busy.value = true;
  try {
    const r = await checkImage(file);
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

const verdict = computed(() => {
  const r = result.value;
  if (!r) return null;
  if (r.alert)
    return {
      tone: "bg-alarm text-white",
      title: props.operator ? "Nguy cơ lừa đảo cao, chuyển quản trị viên xử lý" : "Ảnh này có dấu hiệu lừa đảo",
      advice: props.operator
        ? "TraceOn không tự chặn. Nhân viên quyết định bước tiếp theo."
        : "Đừng chuyển tiền, đừng mở liên kết và đừng đọc mã OTP cho ai.",
    };
  if (!r.text && !r.qr_codes.length)
    return {
      tone: "bg-white text-ink",
      title: "Không đọc được chữ hay mã QR nào",
      advice: "Hãy chụp lại rõ hơn, để cả mã QR nằm trong ảnh.",
    };
  const flagged = [...r.links, ...r.qr_codes, ...r.qr_codes.flatMap((q) => q.link ?? [])].some((x) => x.flags.length);
  const unscored = r.text !== null && r.text_risk === null;
  if (flagged || unscored || level(r.text_risk ?? 0) !== "low")
    return {
      tone: "bg-watch-pale text-ink",
      title: "Cần xem kỹ trước khi tin",
      advice: unscored && !flagged ? "Máy chủ đọc được chữ nhưng chưa chấm được mức rủi ro." : "Có vài điểm đáng ngờ bên dưới.",
    };
  return {
    tone: "bg-calm-pale text-ink",
    title: "Chưa thấy dấu hiệu lừa đảo",
    advice: "Kết quả này có thể sót. Nếu vẫn nghi ngờ, hãy gọi số chính thức để hỏi lại.",
  };
});
const money = (n: number, currency: string) => `${n.toLocaleString("vi-VN")} ${currency}`;
</script>

<template>
  <div class="space-y-5">
    <label
      class="flex items-center gap-4 rounded-xl border-2 border-dashed bg-white p-5"
      :class="dragging ? 'border-ink' : 'border-signal'"
      @dragover.prevent="dragging = true"
      @dragleave="dragging = false"
      @drop.prevent="(dragging = false), check($event.dataTransfer?.files[0])"
    >
      <img v-if="preview" :src="preview" alt="Ảnh đang kiểm tra" class="size-24 shrink-0 rounded-md object-cover object-top" />
      <ImageUp v-else class="size-10 shrink-0 text-soft" aria-hidden="true" />
      <span>
        <strong class="block">{{ preview ? "Chọn ảnh khác" : "Chọn ảnh tin nhắn hoặc mã QR" }}</strong>
        <span class="text-sm text-soft">
          <template v-if="operator">Kéo thả hoặc dán ảnh cũng được. </template>Ảnh không được lưu lại.
        </span>
      </span>
      <input type="file" accept="image/*" class="sr-only" @change="pick" />
    </label>

    <p v-if="busy" role="status">Đang đọc ảnh, mất khoảng 5 giây…</p>
    <p v-if="problem" role="alert" class="text-alarm">{{ problem }}</p>

    <div v-if="result && verdict" class="space-y-5">
      <div role="status" class="rounded-xl p-5" :class="verdict.tone">
        <p class="text-xl font-bold">{{ verdict.title }}</p>
        <p class="mt-1">{{ verdict.advice }}</p>
      </div>

      <section v-for="qr in result.qr_codes" :key="qr.data" class="border-l-4 border-signal pl-4">
        <h3 class="font-bold">{{ { vietqr: "Mã QR chuyển tiền", link: "Mã QR mở liên kết", other: "Mã QR khác" }[qr.type] }}</h3>
        <p v-for="f in qr.flags" :key="f.code" :class="f.alert ? 'font-semibold text-alarm' : 'text-watch'">{{ flagText(f) }}</p>
        <dl v-if="qr.vietqr" class="mt-1 grid grid-cols-[auto_1fr] gap-x-4">
          <dt class="text-soft">Số tiền</dt>
          <dd class="font-bold">{{ qr.vietqr.amount === null ? "Người chuyển tự nhập" : money(qr.vietqr.amount, qr.vietqr.currency) }}</dd>
          <dt class="text-soft">Ngân hàng</dt>
          <dd>{{ qr.vietqr.bank === "?" ? `Không rõ (mã ${qr.vietqr.bin})` : qr.vietqr.bank }}</dd>
          <dt class="text-soft">Tài khoản</dt>
          <dd class="break-all">{{ qr.vietqr.account }}<template v-if="qr.vietqr.name">, {{ qr.vietqr.name }}</template></dd>
          <template v-if="qr.vietqr.note">
            <dt class="text-soft">Nội dung</dt>
            <dd>{{ qr.vietqr.note }}</dd>
          </template>
        </dl>
        <LinkFinding v-else-if="qr.link" :link="qr.link" />
        <p v-else class="break-all">{{ qr.data }}</p>
      </section>

      <section v-if="result.text" class="border-l-4 border-signal pl-4">
        <h3 class="font-bold">Chữ trong ảnh</h3>
        <p v-if="result.text_risk !== null" :class="level(result.text_risk) === 'high' && 'font-semibold text-alarm'">
          Mức rủi ro {{ result.text_risk }} trên 100
        </p>
        <p v-if="result.reasons.length && level(result.text_risk ?? 0) !== 'low'" class="text-soft">
          Chủ yếu vì: {{ result.reasons.map((r) => `“${r.phrase}”`).join(", ") }}
        </p>
        <p class="mt-2 whitespace-pre-line">{{ result.text }}</p>
        <LinkFinding v-for="l in result.links" :key="l.url" :link="l" class="mt-3" />
      </section>
    </div>
  </div>
</template>
