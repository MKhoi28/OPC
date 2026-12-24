<script setup lang="ts">
// Operator Console tab for POST /check/image (SPEC-msg-check.md).
// Supports real PNG/JPEG upload/paste plus built-in spec mock examples when T24/T25 is offline.
import { ref } from "vue";
import { AlertTriangle, CheckCircle2, ImageUp, Link2, QrCode, ShieldCheck, Upload } from "lucide-vue-next";
import { checkImage } from "../api/client";
import type { ImageCheckResponse } from "../api/types";

const loading = ref(false);
const error = ref("");
const previewUrl = ref<string | null>(null);
const result = ref<ImageCheckResponse | null>(null);
const mockLabel = ref("");

const MOCK_EXAMPLES: { id: string; label: string; data: ImageCheckResponse }[] = [
  {
    id: "vietqr",
    label: "Mẫu 1: VietQR bị sửa checksum",
    data: {
      alert: true,
      qr_codes: [
        {
          type: "vietqr",
          data: "00020101021238540010A00000072701240006970436011001234567890208QRIBFTTA5303704540790000005802VN62120808nop phat63047C40",
          link: null,
          vietqr: {
            bank: "Vietcombank",
            bin: "970436",
            account: "0123456789",
            name: null,
            amount: 9000000,
            currency: "VND",
            note: "nop phat",
            checksum_ok: false,
          },
          flags: [
            {
              code: "vietqr_bad_checksum",
              message: "The checksum is wrong: this payment code was edited by hand.",
              alert: true,
            },
          ],
          alert: true,
        },
      ],
      text: null,
      text_risk: null,
      reasons: [],
      links: [],
    },
  },
  {
    id: "shortener",
    label: "Mẫu 2: QR link rút gọn",
    data: {
      alert: false,
      qr_codes: [
        {
          type: "link",
          data: "https://bit.ly/3xYzAbc",
          link: {
            url: "https://bit.ly/3xYzAbc",
            host: "bit.ly",
            flags: [
              {
                code: "shortener",
                message: "A link shortener hides the real address.",
                alert: false,
              },
            ],
            alert: false,
          },
          vietqr: null,
          flags: [],
          alert: false,
        },
      ],
      text: null,
      text_risk: null,
      reasons: [],
      links: [],
    },
  },
  {
    id: "sms",
    label: "Mẫu 3: Ảnh chụp tin nhắn giả ngân hàng",
    data: {
      alert: true,
      qr_codes: [],
      text: "Vietcombank: Tai khoan cua quy khach bi tam khoa.\nXac thuc ngay tai vietcombank-xacthuc.example de tranh bi phong toa.",
      text_risk: 93,
      reasons: [
        { phrase: "tam khoa", score: 0.41 },
        { phrase: "xac thuc ngay", score: 0.33 },
      ],
      links: [
        {
          url: "http://vietcombank-xacthuc.example",
          host: "vietcombank-xacthuc.example",
          flags: [
            {
              code: "brand_mismatch",
              message: "Uses the name Vietcombank, but this is not Vietcombank's website.",
              alert: false,
            },
          ],
          alert: false,
        },
      ],
    },
  },
];

async function analyzeFile(file: File) {
  error.value = "";
  mockLabel.value = "";
  result.value = null;
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value);
  previewUrl.value = URL.createObjectURL(file);
  loading.value = true;
  try {
    result.value = await checkImage(file);
  } catch (e) {
    error.value = (e as Error).message;
  } finally {
    loading.value = false;
  }
}

function onFileChange(e: Event) {
  const file = (e.target as HTMLInputElement).files?.[0];
  if (file) void analyzeFile(file);
}

function onPaste(e: ClipboardEvent) {
  const item = [...(e.clipboardData?.items ?? [])].find((i) => i.type.startsWith("image/"));
  const file = item?.getAsFile();
  if (file) void analyzeFile(file);
}

function loadMock(ex: (typeof MOCK_EXAMPLES)[number]) {
  error.value = "";
  if (previewUrl.value) {
    URL.revokeObjectURL(previewUrl.value);
    previewUrl.value = null;
  }
  mockLabel.value = ex.label;
  result.value = ex.data;
}

const formatVnd = (n: number | null) =>
  n === null ? "Người gửi tự nhập" : `${n.toLocaleString("vi-VN")} VND`;
</script>

<template>
  <div class="grid gap-5 lg:grid-cols-[1fr_420px]" @paste="onPaste">
    <div class="space-y-5 min-w-0">
      <section class="bg-white rounded-xl border border-slate-200 p-4 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h2 class="text-sm font-semibold flex items-center gap-2">
            <ImageUp class="w-4 h-4 text-slate-400" />
            Kiểm tra ảnh tin nhắn &amp; mã QR (POST /check/image)
          </h2>
          <span class="text-xs px-2 py-0.5 rounded-full bg-slate-100 text-slate-600">PNG / JPEG · tối đa 5 MiB</span>
        </div>

        <label
          class="flex flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-slate-200 bg-slate-50/60 p-6 text-center hover:border-emerald-400 hover:bg-emerald-50/30 transition-colors cursor-pointer"
        >
          <Upload class="w-6 h-6 text-slate-400" />
          <span class="text-sm font-medium text-slate-700">Chọn ảnh chụp màn hình hoặc dán (Ctrl+V)</span>
          <span class="text-xs text-slate-400">Máy chủ không lưu ảnh và không tự truy cập liên kết bên trong</span>
          <input type="file" accept="image/png,image/jpeg" class="sr-only" @change="onFileChange" />
        </label>

        <div class="flex flex-wrap items-center gap-2">
          <span class="text-xs text-slate-500">Dữ liệu mẫu minh hoạ:</span>
          <button
            v-for="ex in MOCK_EXAMPLES"
            :key="ex.id"
            type="button"
            class="text-xs px-2.5 py-1 rounded-lg border border-slate-200 hover:bg-slate-50 cursor-pointer"
            :class="mockLabel === ex.label ? 'bg-emerald-50 border-emerald-300 text-emerald-800 font-medium' : 'text-slate-600'"
            @click="loadMock(ex)"
          >
            {{ ex.label }}
          </button>
        </div>

        <p v-if="loading" class="text-sm text-slate-500">Đang giải mã QR và đọc văn bản (OCR)…</p>
        <p v-if="error" class="text-sm text-red-600">{{ error }}</p>
      </section>

      <section v-if="result" class="bg-white rounded-xl border border-slate-200 p-4 space-y-4">
        <div
          v-if="result.alert"
          class="rounded-lg border border-red-200 bg-red-50 p-3 flex items-start gap-2.5 text-red-800"
        >
          <AlertTriangle class="w-5 h-5 shrink-0 mt-0.5" />
          <div>
            <p class="font-semibold">Nguy cơ lừa đảo cao — chuyển quản trị viên xử lý</p>
            <p class="text-xs text-red-700">High scam risk — escalate to administrator · Nhân viên quyết định bước tiếp theo.</p>
          </div>
        </div>
        <div
          v-else
          class="rounded-lg border border-emerald-200 bg-emerald-50 p-3 flex items-center gap-2 text-emerald-800 text-sm font-medium"
        >
          <ShieldCheck class="w-5 h-5 shrink-0" />
          Không vượt ngưỡng cảnh báo tự động (vẫn hiển thị các lưu ý bên dưới nếu có).
        </div>

        <!-- QR codes -->
        <div v-if="result.qr_codes.length" class="space-y-2.5">
          <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
            <QrCode class="w-3.5 h-3.5" /> Mã QR phát hiện ({{ result.qr_codes.length }})
          </h3>
          <div
            v-for="(qr, idx) in result.qr_codes"
            :key="idx"
            class="rounded-lg border border-slate-200 p-3 space-y-2 text-sm"
          >
            <div class="flex items-center justify-between gap-2">
              <span class="font-semibold uppercase text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-700">
                {{ qr.type }}
              </span>
              <span
                class="text-xs font-medium px-2 py-0.5 rounded-full"
                :class="qr.alert ? 'bg-red-100 text-red-800' : 'bg-emerald-100 text-emerald-800'"
              >
                {{ qr.alert ? "Cảnh báo" : "Không cảnh báo" }}
              </span>
            </div>

            <div v-if="qr.vietqr" class="grid sm:grid-cols-2 gap-1.5 text-xs bg-slate-50 rounded-md p-2.5">
              <div><span class="text-slate-400">Ngân hàng:</span> <strong>{{ qr.vietqr.bank }}</strong> ({{ qr.vietqr.bin }})</div>
              <div><span class="text-slate-400">Số tài khoản:</span> <strong>{{ qr.vietqr.account }}</strong></div>
              <div><span class="text-slate-400">Số tiền:</span> <strong>{{ formatVnd(qr.vietqr.amount) }}</strong></div>
              <div>
                <span class="text-slate-400">Checksum CRC:</span>
                <strong :class="qr.vietqr.checksum_ok ? 'text-emerald-700' : 'text-red-600'">
                  {{ qr.vietqr.checksum_ok ? "Hợp lệ" : "Sai (có thể bị chỉnh sửa)" }}
                </strong>
              </div>
              <div v-if="qr.vietqr.note" class="sm:col-span-2">
                <span class="text-slate-400">Nội dung:</span> {{ qr.vietqr.note }}
              </div>
            </div>

            <div v-if="qr.link" class="text-xs space-y-1">
              <p class="font-mono break-all text-slate-700">{{ qr.link.url }}</p>
              <div v-for="f in qr.link.flags" :key="f.code" class="flex items-center gap-1.5 text-amber-800 bg-amber-50 px-2 py-1 rounded">
                <span class="font-semibold">{{ f.code }}:</span> {{ f.message }}
              </div>
            </div>

            <div v-for="f in qr.flags" :key="f.code" class="text-xs px-2.5 py-1.5 rounded" :class="f.alert ? 'bg-red-50 text-red-800' : 'bg-amber-50 text-amber-800'">
              <span class="font-semibold">{{ f.code }}:</span> {{ f.message }}
            </div>
          </div>
        </div>

        <!-- OCR Text & Risk -->
        <div v-if="result.text !== null" class="space-y-2.5">
          <div class="flex items-center justify-between">
            <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-400">Văn bản đọc từ ảnh (OCR)</h3>
            <span v-if="result.text_risk !== null" class="text-sm font-bold tabular-nums" :class="result.text_risk >= 75 ? 'text-red-600' : 'text-slate-700'">
              Rủi ro văn bản: {{ result.text_risk }}/100
            </span>
          </div>
          <pre class="whitespace-pre-wrap rounded-lg bg-slate-50 border border-slate-200 p-3 text-sm text-slate-800 font-sans">{{ result.text }}</pre>
          <div v-if="result.reasons.length" class="flex flex-wrap gap-1.5">
            <span
              v-for="r in result.reasons"
              :key="r.phrase"
              class="text-xs px-2 py-1 rounded-full bg-red-100 text-red-800"
            >
              "{{ r.phrase }}" · {{ r.score.toFixed(2) }}
            </span>
          </div>
        </div>

        <!-- Links in text -->
        <div v-if="result.links.length" class="space-y-2">
          <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
            <Link2 class="w-3.5 h-3.5" /> Liên kết trong tin nhắn
          </h3>
          <div v-for="l in result.links" :key="l.url" class="rounded-lg border border-slate-200 p-3 text-xs space-y-1.5">
            <p class="font-mono text-slate-800 break-all">{{ l.url }}</p>
            <div v-for="f in l.flags" :key="f.code" class="px-2 py-1 rounded" :class="f.alert ? 'bg-red-50 text-red-800' : 'bg-amber-50 text-amber-800'">
              <span class="font-semibold">{{ f.code }}:</span> {{ f.message }}
            </div>
          </div>
        </div>

        <p v-if="!result.qr_codes.length && result.text === null" class="text-sm text-slate-500 flex items-center gap-1.5">
          <CheckCircle2 class="w-4 h-4 text-emerald-600" /> Không tìm thấy mã QR hoặc văn bản trong ảnh.
        </p>
      </section>
    </div>

    <aside class="bg-white rounded-xl border border-slate-200 p-4 h-fit space-y-3">
      <h3 class="text-sm font-semibold">Xem trước ảnh gửi kiểm tra</h3>
      <img v-if="previewUrl" :src="previewUrl" alt="Ảnh xem trước" class="w-full rounded-lg border border-slate-200 object-contain max-h-[420px]" />
      <div v-else class="rounded-lg bg-slate-50 border border-slate-200 p-6 text-center text-xs text-slate-400">
        {{ mockLabel ? `Đang hiển thị dữ liệu mẫu: ${mockLabel}` : "Chưa có ảnh nào được chọn." }}
      </div>
    </aside>
  </div>
</template>
