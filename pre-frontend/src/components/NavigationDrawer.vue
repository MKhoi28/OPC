<script setup lang="ts">
import {
  X,
  ShieldCheck,
  HelpCircle,
  Info,
  ArrowLeft,
} from "lucide-vue-next";
import { ref } from "vue";
import { health, settings } from "../api/client";

// Developer menu: tap the version 5 times. Kept out of sight for the demo audience.
const taps = ref(0);
const status = ref("");
async function check() {
  status.value = "Đang kiểm tra…";
  try {
    const h = await health();
    status.value = `OK · ${h.model} · ${h.device}`;
  } catch (e) {
    status.value = `Lỗi: ${(e as Error).message}`;
  }
}

defineProps<{
  open: boolean;
}>();

const emit = defineEmits<{
  (e: "close"): void;
}>();

const activePage = ref<null | "guide" | "privacy" | "about">(null);

function closeAll() {
  activePage.value = null;
  emit("close");
}

const menuItems = [
  {
    id: "guide" as const,
    icon: HelpCircle,
    title: "Hướng dẫn sử dụng",
  },
  {
    id: "privacy" as const,
    icon: ShieldCheck,
    title: "Quyền riêng tư",
  },
  {
    id: "about" as const,
    icon: Info,
    title: "Giới thiệu TraceOn",
  },
];
</script>

<template>
  <Teleport to="body">
    <!-- Backdrop Overlay -->
    <div
      v-if="open"
      @click="emit('close')"
      class="fixed inset-0 bg-black/40 backdrop-blur-sm z-50 transition-opacity duration-300"
    />

    <!-- Slide-over Drawer Panel -->
    <div
      class="fixed top-0 left-0 bottom-0 w-[82%] max-w-[340px] bg-white z-50 shadow-2xl flex flex-col transform transition-transform duration-300 ease-in-out"
      :class="open ? 'translate-x-0' : '-translate-x-full'"
    >
      <!-- Top Bar with Safe-Area Padding & Close Button -->
      <div class="pt-[calc(env(safe-area-inset-top,16px)+16px)] px-5 pb-2 flex justify-between items-center">
        <button
          v-if="activePage"
          type="button"
          @click="activePage = null"
          class="p-2 -ml-1 rounded-xl text-gray-600 hover:bg-gray-100 cursor-pointer"
          aria-label="Quay lại menu"
        >
          <ArrowLeft class="w-5 h-5" />
        </button>
        <div v-else />
        <button
          type="button"
          @click="closeAll"
          class="p-2 -mr-1 rounded-xl text-gray-400 hover:text-gray-700 hover:bg-gray-100 active:bg-gray-200 transition-colors cursor-pointer"
          aria-label="Đóng menu"
        >
          <X class="w-6 h-6 stroke-[2]" />
        </button>
      </div>

      <!-- Menu Detail Subpage -->
      <div v-if="activePage" class="flex-1 overflow-y-auto px-6 py-3 space-y-3 text-sm text-gray-600 leading-relaxed">
        <template v-if="activePage === 'guide'">
          <h3 class="text-base font-bold text-gray-900">Hướng dẫn sử dụng</h3>
          <p>1. Bật công tắc lớn ở màn hình chính để đồng ý cho TraceOn phân tích cuộc gọi đến.</p>
          <p>2. Khi phát hiện dấu hiệu lừa đảo (mạo danh cơ quan, đòi mã OTP, yêu cầu chuyển tiền), màn hình sẽ rung và bật cảnh báo đỏ ngay trong cuộc gọi.</p>
          <p>3. Chạm vào từng cuộc gọi trong danh sách bên dưới để xem chi tiết mức rủi ro và nội dung đã phân tích.</p>
        </template>
        <template v-else-if="activePage === 'privacy'">
          <h3 class="text-base font-bold text-gray-900">Quyền riêng tư (Opt-in)</h3>
          <p>TraceOn chỉ phân tích cuộc gọi khi bạn bật đồng ý. Âm thanh được xử lý theo từng đoạn 2 giây bởi hệ thống của nhà mạng và không lưu trữ bản ghi âm trên máy.</p>
          <p>TraceOn không bao giờ tự động chặn hay ngắt cuộc gọi của bạn.</p>
        </template>
        <template v-else>
          <h3 class="text-base font-bold text-gray-900">Giới thiệu TraceOn</h3>
          <p>Giải pháp phát hiện cuộc gọi lừa đảo theo thời gian thực dành cho nhà mạng viễn thông (B2B) và thuê bao tại Việt Nam.</p>
        </template>
      </div>

      <!-- Menu Items List -->
      <div v-else class="flex-1 overflow-y-auto px-4 py-2 space-y-1">
        <button
          v-for="item in menuItems"
          :key="item.id"
          type="button"
          @click="activePage = item.id"
          class="w-full flex items-center space-x-4 px-4 py-3.5 rounded-2xl hover:bg-gray-100/70 active:bg-gray-200 text-left transition-colors cursor-pointer group"
        >
          <component
            :is="item.icon"
            class="w-7 h-7 stroke-[1.8] text-gray-700 group-hover:text-emerald-600 transition-colors shrink-0"
          />

          <span class="text-lg font-medium text-gray-900 group-hover:text-emerald-600 transition-colors">
            {{ item.title }}
          </span>
        </button>
      </div>

      <div class="px-6 pb-[calc(env(safe-area-inset-bottom,16px)+16px)] pt-2 space-y-2">
        <div v-if="taps >= 5" class="space-y-2 text-xs text-gray-500">
          <label class="block">
            Máy chủ
            <input v-model.trim="settings.baseUrl" class="mt-1 w-full rounded-lg border border-gray-300 px-2 py-1.5 text-sm text-gray-900 select-text" />
          </label>
          <label class="block">
            Token
            <input v-model.trim="settings.token" type="password" class="mt-1 w-full rounded-lg border border-gray-300 px-2 py-1.5 text-sm text-gray-900" />
          </label>
          <label class="block">
            Số thuê bao của máy này
            <input v-model.trim="settings.myNumber" inputmode="tel" class="mt-1 w-full rounded-lg border border-gray-300 px-2 py-1.5 text-sm text-gray-900" />
          </label>
          <button type="button" class="rounded-lg bg-gray-900 text-white px-3 py-1.5 cursor-pointer" @click="check">Kiểm tra kết nối</button>
          <p v-if="status">{{ status }}</p>
        </div>
        <button type="button" class="text-xs text-gray-300" @click="taps++">TraceOn 0.1</button>
      </div>
    </div>
  </Teleport>
</template>
