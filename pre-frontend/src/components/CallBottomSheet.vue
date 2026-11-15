<script setup lang="ts">
import { ref, computed } from "vue";
import type { CallLog, CallStatus } from "../types/call";
import CallItem from "./CallItem.vue";
import { ChevronDown } from "lucide-vue-next";

const props = defineProps<{
  calls: CallLog[];
}>();

const emit = defineEmits<{
  (e: "select-call", call: CallLog): void;
}>();

// Sheet states: collapsed (covers bottom 50%) | expanded (extends up to burger icon)
const isExpanded = ref(false);
const activeFilter = ref<CallStatus | "all">("all");

// Element ref for dimension calculations
const sheetRef = ref<HTMLElement | null>(null);

// Drag tracking state
const startY = ref(0);
const currentDeltaY = ref(0);
const isDragging = ref(false);
const hasMoved = ref(false);

function getMaxTravel(): number {
  if (sheetRef.value && sheetRef.value.parentElement) {
    const parentHeight = sheetRef.value.parentElement.clientHeight;
    // Collapsed top is roughly 50% (0.50 * parentHeight), expanded top is ~54px
    return Math.max(160, parentHeight * 0.5 - 54);
  }
  return 360;
}

function handleTouchStart(e: TouchEvent) {
  startY.value = e.touches[0].clientY;
  isDragging.value = true;
  currentDeltaY.value = 0;
  hasMoved.value = false;
}

function handleTouchMove(e: TouchEvent) {
  if (!isDragging.value) return;
  const rawDelta = e.touches[0].clientY - startY.value;
  if (Math.abs(rawDelta) > 6) {
    hasMoved.value = true;
  }

  const maxTravel = getMaxTravel();

  if (!isExpanded.value) {
    // Collapsed: dragging up (negative delta) moves toward burger icon
    if (rawDelta < 0) {
      currentDeltaY.value = Math.max(rawDelta, -maxTravel);
    } else {
      // Dragging down: apply damping resistance
      currentDeltaY.value = Math.min(rawDelta * 0.2, 25);
    }
  } else {
    // Expanded: dragging down (positive delta) moves toward collapsed position
    if (rawDelta > 0) {
      currentDeltaY.value = Math.min(rawDelta, maxTravel);
    } else {
      // Dragging up past burger icon: apply damping resistance
      currentDeltaY.value = Math.max(rawDelta * 0.2, -15);
    }
  }
}

function handleTouchEnd() {
  if (!isDragging.value) return;
  isDragging.value = false;

  // Threshold to trigger state switch: 45px
  if (!isExpanded.value && currentDeltaY.value < -45) {
    isExpanded.value = true;
  } else if (isExpanded.value && currentDeltaY.value > 45) {
    isExpanded.value = false;
  }

  currentDeltaY.value = 0;

  // Reset hasMoved after a short delay so tap/click doesn't fire immediately
  setTimeout(() => {
    hasMoved.value = false;
  }, 100);
}

// Mouse events for desktop browser testing
function handleMouseDown(e: MouseEvent) {
  startY.value = e.clientY;
  isDragging.value = true;
  currentDeltaY.value = 0;
  hasMoved.value = false;

  const onMouseMove = (moveEvent: MouseEvent) => {
    if (!isDragging.value) return;
    const rawDelta = moveEvent.clientY - startY.value;
    if (Math.abs(rawDelta) > 6) {
      hasMoved.value = true;
    }

    const maxTravel = getMaxTravel();

    if (!isExpanded.value) {
      if (rawDelta < 0) {
        currentDeltaY.value = Math.max(rawDelta, -maxTravel);
      } else {
        currentDeltaY.value = Math.min(rawDelta * 0.2, 25);
      }
    } else {
      if (rawDelta > 0) {
        currentDeltaY.value = Math.min(rawDelta, maxTravel);
      } else {
        currentDeltaY.value = Math.max(rawDelta * 0.2, -15);
      }
    }
  };

  const onMouseUp = () => {
    if (!isDragging.value) return;
    isDragging.value = false;

    if (!isExpanded.value && currentDeltaY.value < -45) {
      isExpanded.value = true;
    } else if (isExpanded.value && currentDeltaY.value > 45) {
      isExpanded.value = false;
    }

    currentDeltaY.value = 0;
    setTimeout(() => {
      hasMoved.value = false;
    }, 100);

    window.removeEventListener("mousemove", onMouseMove);
    window.removeEventListener("mouseup", onMouseUp);
  };

  window.addEventListener("mousemove", onMouseMove);
  window.addEventListener("mouseup", onMouseUp);
}

function handleBarClick() {
  if (hasMoved.value) return;
  isExpanded.value = !isExpanded.value;
}

const sheetStyle = computed(() => {
  // Top anchor: when expanded, reaches right below burger icon header
  // When collapsed, stays in lower half (50%)
  const topPosition = isExpanded.value
    ? "calc(env(safe-area-inset-top, 16px) + 54px)"
    : "50%";

  if (isDragging.value && currentDeltaY.value !== 0) {
    return {
      top: topPosition,
      transform: `translate3d(0, ${currentDeltaY.value}px, 0)`,
    };
  }

  return {
    top: topPosition,
    transform: "translate3d(0, 0, 0)",
  };
});

const filteredCalls = computed(() => {
  if (activeFilter.value === "all") return props.calls;
  return props.calls.filter((c) => c.status === activeFilter.value);
});
</script>

<template>
  <section
    ref="sheetRef"
    class="absolute left-0 right-0 bottom-0 bg-white rounded-t-[36px] shadow-[0_-12px_40px_rgba(0,0,0,0.12)] border-t border-gray-100/80 flex flex-col z-30 overflow-hidden will-change-[top,transform]"
    :class="[
      isDragging ? 'transition-none select-none' : 'transition-[top,transform] duration-300 ease-out'
    ]"
    :style="sheetStyle"
  >
    <!-- Top Drag Handle & Bar -->
    <div
      class="pt-3 pb-2 cursor-grab active:cursor-grabbing flex flex-col items-center select-none shrink-0"
      @touchstart.passive="handleTouchStart"
      @touchmove="handleTouchMove"
      @touchend="handleTouchEnd"
      @touchcancel="handleTouchEnd"
      @mousedown="handleMouseDown"
      @click="handleBarClick"
    >
      <!-- Pill Handle -->
      <div class="w-12 h-1.5 bg-gray-400/90 rounded-full transition-transform duration-200 hover:scale-105" />

      <!-- Expanded state header / filters -->
      <div
        v-if="isExpanded"
        class="w-full px-6 pt-3 flex items-center justify-between animate-fadeIn"
      >
        <div class="flex items-center space-x-2">
          <h2 class="text-base font-semibold text-gray-900">Nhật ký phân tích</h2>
          <span class="text-xs px-2 py-0.5 bg-gray-100 text-gray-600 rounded-full font-medium">
            {{ filteredCalls.length }} cuộc gọi
          </span>
        </div>

        <button
          type="button"
          @click.stop="isExpanded = false"
          class="p-1.5 text-gray-400 hover:text-gray-700 rounded-full hover:bg-gray-100 active:bg-gray-200 transition-colors cursor-pointer"
          title="Thu gọn"
        >
          <ChevronDown class="w-5 h-5" />
        </button>
      </div>

      <!-- Quick Filter Pills when expanded -->
      <div
        v-if="isExpanded"
        class="w-full px-6 pt-2 pb-1 flex items-center space-x-2 overflow-x-auto no-scrollbar text-xs font-medium"
      >
        <button
          type="button"
          @click.stop="activeFilter = 'all'"
          class="px-3 py-1 rounded-full transition-colors whitespace-nowrap cursor-pointer"
          :class="activeFilter === 'all' ? 'bg-gray-900 text-white' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'"
        >
          Tất cả
        </button>
        <button
          type="button"
          @click.stop="activeFilter = 'warning'"
          class="px-3 py-1 rounded-full transition-colors whitespace-nowrap cursor-pointer"
          :class="activeFilter === 'warning' ? 'bg-orange-500 text-white' : 'bg-orange-50 text-orange-600 hover:bg-orange-100'"
        >
          Cảnh báo rủi ro
        </button>
        <button
          type="button"
          @click.stop="activeFilter = 'safe'"
          class="px-3 py-1 rounded-full transition-colors whitespace-nowrap cursor-pointer"
          :class="activeFilter === 'safe' ? 'bg-emerald-600 text-white' : 'bg-emerald-50 text-emerald-600 hover:bg-emerald-100'"
        >
          An toàn
        </button>
      </div>
    </div>

    <!-- Scrollable Call Log List -->
    <div
      class="flex-1 overflow-y-auto px-6 pb-8 no-scrollbar divide-y divide-gray-100/70"
    >
      <CallItem
        v-for="call in filteredCalls"
        :key="call.id"
        :call="call"
        @click="(item) => emit('select-call', item)"
      />

      <div
        v-if="filteredCalls.length === 0"
        class="py-12 text-center text-sm text-gray-400"
      >
        Không có cuộc gọi nào trong danh mục này.
      </div>
    </div>
  </section>
</template>
