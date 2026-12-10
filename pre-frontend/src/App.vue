<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { Menu } from "lucide-vue-next";
import BigToggle from "./components/BigToggle.vue";
import CallBottomSheet from "./components/CallBottomSheet.vue";
import NavigationDrawer from "./components/NavigationDrawer.vue";
import DialProfileView from "./components/DialProfileView.vue";
import LiveWarning from "./components/LiveWarning.vue";
import { getCall, listCalls, settings } from "./api/client";
import { reasons, toCallLog, toDialProfile } from "./api/mapping";
import type { CallRow, CallSummary } from "./api/types";
import type { CallLog, DialProfile } from "./types/call";

const POLL_MS = 2000; // the server sends a result every 2 s window

// The subscriber's opt-in, remembered on the device.
// shortcut: the server analyses every call it is sent; opting out only hides results here.
// Upgrade: the operator's network sends audio only for subscribers who opted in.
const isProtectionActive = computed({
  get: () => settings.protection,
  set: (v: boolean) => (settings.protection = v),
});

const isDrawerOpen = ref(false);
const rows = ref<CallRow[]>([]); // this subscriber's calls, newest first
const offline = ref(false);

const callLogs = computed<CallLog[]>(() => (isProtectionActive.value ? rows.value.map(toCallLog) : []));
const activeDialProfile = ref<DialProfile | null>(null);
const selectedSummary = ref<CallSummary | null>(null);

// A call to this phone that is still going and has alerted: warn now, once per call.
const dismissed = ref(new Set<string>());
const warning = computed(() =>
  isProtectionActive.value
    ? rows.value.find((r) => r.active && r.alert_at_s !== null && !dismissed.value.has(r.call_id))
    : undefined,
);
watch(warning, (w) => {
  if (w) navigator.vibrate?.([300, 150, 300]);
});

async function poll() {
  if (!settings.protection) return;
  try {
    rows.value = await listCalls({ callee: settings.myNumber });
    offline.value = false;
  } catch {
    offline.value = true;
  }
}

let timer: ReturnType<typeof setInterval>;
onMounted(() => {
  poll();
  timer = setInterval(poll, POLL_MS);
});
onUnmounted(() => clearInterval(timer));

function openDrawer() {
  isDrawerOpen.value = true;
}

function closeDrawer() {
  isDrawerOpen.value = false;
}

async function handleSelectCall(call: CallLog) {
  activeDialProfile.value = toDialProfile(call.caller, rows.value);
  selectedSummary.value = null;
  try {
    selectedSummary.value = await getCall(call.id);
  } catch {
    /* keep summary from CallRow if offline */
  }
}

function handleBackToMainMenu() {
  activeDialProfile.value = null;
  selectedSummary.value = null;
}

function dismissWarning() {
  if (warning.value) dismissed.value = new Set([...dismissed.value, warning.value.call_id]);
}
</script>

<template>
  <!-- Main App Shell: Mobile-first container -->
  <div class="w-full h-full min-h-screen bg-[#eceff1] flex justify-center items-center font-sans antialiased">
    <div
      class="w-full h-full max-w-[440px] max-h-[920px] sm:h-[880px] sm:rounded-[44px] bg-[#fbfcfd] shadow-[0_20px_60px_rgba(0,0,0,0.12)] sm:border sm:border-gray-200/80 relative overflow-hidden flex flex-col"
    >
      <!-- DIAL PROFILE SCREEN (FULL SCREEN) -->
      <DialProfileView
        v-if="activeDialProfile"
        :profile="activeDialProfile"
        :summary="selectedSummary"
        @back="handleBackToMainMenu"
      />

      <!-- MAIN MENU SCREEN -->
      <template v-else>
        <!-- Top Navigation Bar with Hamburger Icon (Z-40 so it stays visible above extended sheet) -->
        <header class="flex items-center justify-between w-full h-10 px-6 pt-[calc(env(safe-area-inset-top,16px)+14px)] box-content z-40 relative">
          <button
            type="button"
            @click="openDrawer"
            class="p-2 -ml-2 rounded-xl text-gray-900 hover:bg-gray-100 active:bg-gray-200 transition-colors focus:outline-none cursor-pointer"
            aria-label="Mở danh mục menu"
          >
            <Menu class="w-6 h-6 stroke-[2.2]" />
          </button>

          <!-- Balance spacing -->
          <div class="w-8" />
        </header>

        <!-- Main Headline Text & Big Toggle Switch (Z-10 so bottom sheet slides over them) -->
        <div
          class="absolute top-[calc(env(safe-area-inset-top,16px)+54px)] left-0 right-0 bottom-[50%] flex flex-col items-center justify-center px-6 z-10 select-none"
        >
          <h1
            class="text-[24px] sm:text-[26px] font-bold text-center leading-[1.35] tracking-tight transition-colors duration-300 max-w-[310px]"
            :class="isProtectionActive ? 'text-gray-950' : 'text-gray-400'"
          >
            <template v-if="isProtectionActive">
              Cuộc gọi của bạn sẽ được<br />
              TraceOn phân tích và cảnh báo
            </template>
            <template v-else>
              Bật để đồng ý cho TraceOn<br />
              phân tích cuộc gọi đến
            </template>
          </h1>
          <p class="mt-2 text-[13px] text-center max-w-[300px]" :class="offline && isProtectionActive ? 'text-orange-600' : 'text-gray-400'">
            <template v-if="offline && isProtectionActive">Không kết nối được máy chủ TraceOn</template>
            <template v-else-if="isProtectionActive">Bạn có thể tắt bất cứ lúc nào.</template>
            <template v-else>TraceOn chỉ phân tích khi bạn đồng ý. Bạn có thể tắt bất cứ lúc nào.</template>
          </p>

          <!-- Big Toggle Switch -->
          <div class="mt-8 mb-4 flex flex-col items-center">
            <BigToggle v-model="isProtectionActive" />
          </div>
        </div>

        <!-- Bottom Sheet Component containing Call Logs -->
        <CallBottomSheet
          :calls="callLogs"
          @select-call="handleSelectCall"
        />

        <!-- Navigation Drawer (Side menu) -->
        <NavigationDrawer
          :open="isDrawerOpen"
          @close="closeDrawer"
        />
      </template>

      <LiveWarning
        v-if="warning"
        :caller="warning.caller ?? 'Số ẩn'"
        :reasons="reasons(warning.hooks)"
        @close="dismissWarning"
      />
    </div>
  </div>
</template>

<style scoped>
@keyframes fadeIn {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}

@keyframes slideUp {
  from {
    transform: translateY(100%);
  }
  to {
    transform: translateY(0);
  }
}

.animate-fadeIn {
  animation: fadeIn 0.2s cubic-bezier(0.16, 1, 0.3, 1) forwards;
}

.animate-slideUp {
  animation: slideUp 0.3s cubic-bezier(0.16, 1, 0.3, 1) forwards;
}
</style>

