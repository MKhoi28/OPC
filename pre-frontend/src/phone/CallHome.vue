<script setup lang="ts">
// The first screen: one big consent switch, and the call log in a sheet that extends over it.
import { computed, onMounted, onUnmounted, ref } from "vue";
import { settings } from "../shared/api";
import { whenShort } from "../shared/format";
import type { CallRow } from "../shared/types";
import StatusShield, { type Shield } from "./StatusShield.vue";

const props = defineProps<{ calls: CallRow[]; offline: string }>();
const emit = defineEmits<{ open: [id: string] }>();
const extended = defineModel<boolean>("extended", { required: true });

function verdict(r: CallRow): { shield: Shield; text: string } {
  if (r.alert_at_s !== null) return { shield: "alert", text: "Có dấu hiệu bất thường" };
  if (r.active) return { shield: "running", text: "Đang phân tích" };
  if (r.duration_s === 0) return { shield: "none", text: "Chưa được phân tích" }; // too short
  return { shield: "safe", text: "Không có dấu hiệu bất thường" };
}

// The sheet starts right under the switch, wherever the text above it ends.
const LEAST_PX = 48; // on a very small screen or with large text: only the handle
const page = ref<HTMLElement>();
const intro = ref<HTMLElement>();
const list = ref<HTMLElement>();
const lowTop = ref(0);
const measure = () => (lowTop.value = Math.min(intro.value!.offsetHeight, page.value!.clientHeight - LEAST_PX));
const watcher = new ResizeObserver(measure);
onMounted(() => {
  measure();
  watcher.observe(page.value!);
  watcher.observe(intro.value!);
});
onUnmounted(() => watcher.disconnect());

// Low, the whole sheet can be dragged up; extended, its list scrolls and only the handle drags it.
const SLOP_PX = 6; // less than this is a tap
const FLIP_PX = 45;
const dragged = ref(0);
const dragging = ref(false);
let from: number | undefined;
let moved = false; // the last press was a drag, not a tap

function down(e: PointerEvent) {
  moved = false;
  from = !extended.value || (e.target as Element).closest("[data-handle]") ? e.clientY : undefined;
}
function move(e: PointerEvent) {
  if (from === undefined || !e.buttons) return;
  const by = e.clientY - from;
  if (!dragging.value && Math.abs(by) > SLOP_PX) {
    dragging.value = moved = true;
    (e.currentTarget as Element).setPointerCapture(e.pointerId);
  }
  if (dragging.value) dragged.value = by;
}
function up() {
  if (dragging.value && Math.abs(dragged.value) > FLIP_PX) setExtended(dragged.value < 0);
  dragged.value = 0;
  dragging.value = false;
  from = undefined;
}
function setExtended(to: boolean) {
  extended.value = to;
  if (!to) list.value?.scrollTo(0, 0);
}
/** The click that ends a drag must not open the call under the finger. */
function click(e: MouseEvent) {
  if (moved) e.stopPropagation();
  moved = false;
}
const top = computed(() => Math.max(0, Math.min(lowTop.value, (extended.value ? 0 : lowTop.value) + dragged.value)));
const empty = computed(() =>
  settings.protection
    ? `Chưa có cuộc gọi nào đến số ${settings.myNumber || "của bạn"}.`
    : "Khi bạn bật bảo vệ, các cuộc gọi đã phân tích sẽ hiện ở đây.",
);
</script>

<template>
  <main ref="page" class="relative h-full overflow-hidden">
    <!-- The logo and the switch never move: both headings keep their room, and text that comes and goes is below the switch. -->
    <section ref="intro" class="flex min-h-1/2 flex-col items-center gap-[4.5vh] px-4 pt-4 pb-7 text-center" :inert="extended">
      <img src="/logo.svg" alt="TraceOn" class="h-8" />
      <h1 class="grid text-xl leading-snug font-bold text-balance *:col-start-1 *:row-start-1">
        <span :class="!settings.protection && 'invisible'">Cuộc gọi của bạn sẽ được TraceOn phân tích và cảnh báo</span>
        <span :class="settings.protection && 'invisible'">Bật để đồng ý cho TraceOn phân tích cuộc gọi đến</span>
      </h1>
      <label class="relative">
        <input v-model="settings.protection" type="checkbox" role="switch" class="peer sr-only" aria-label="Bảo vệ cuộc gọi" aria-describedby="consent" />
        <span
          class="relative block h-24 w-44 rounded-full bg-line transition-colors duration-300 peer-checked:bg-calm peer-focus-visible:outline-3 peer-focus-visible:outline-offset-4 peer-focus-visible:outline-signal after:absolute after:top-2 after:left-2 after:size-20 after:rounded-full after:bg-white after:shadow-lg after:transition-transform after:duration-300 peer-checked:after:translate-x-20"
          aria-hidden="true"
        />
      </label>
      <p v-if="!settings.protection" id="consent" class="text-base text-soft">Nhà mạng chỉ phân tích khi bạn đồng ý. Bạn có thể tắt bất cứ lúc nào.</p>
      <p v-else-if="offline" role="alert" class="rounded-md bg-watch px-3 py-2 text-base text-deep">{{ offline }}</p>
    </section>

    <section
      class="absolute inset-x-0 bottom-0 flex flex-col rounded-t-[36px] border-t border-line bg-panel shadow-[0_-12px_40px_rgb(0_0_0/0.35)]"
      :class="[!dragging && 'transition-[top] duration-300 ease-out', !extended && 'touch-none']"
      :style="{ top: `${top}px` }"
      aria-labelledby="calls-title"
      @pointerdown="down"
      @pointermove="move"
      @pointerup="up"
      @pointercancel="up"
      @click.capture="click"
      @wheel.passive="!extended && $event.deltaY > 0 && setExtended(true)"
    >
      <button
        data-handle
        class="flex w-full shrink-0 touch-none justify-center rounded-t-[36px] pt-4 pb-5"
        :aria-expanded="extended"
        aria-controls="calls"
        :aria-label="extended ? 'Thu gọn danh sách cuộc gọi' : 'Mở rộng danh sách cuộc gọi'"
        @click="setExtended(!extended)"
      >
        <span class="h-1.5 w-12 rounded-full bg-soft" />
      </button>
      <h2 id="calls-title" class="sr-only">Cuộc gọi gần đây</h2>
      <p v-if="!props.calls.length" class="px-8 text-center text-soft">{{ empty }}</p>
      <ul id="calls" ref="list" class="min-h-0 flex-1 px-4 pb-4" :class="extended ? 'overflow-y-auto overscroll-contain' : 'overflow-hidden'">
        <li v-for="r in props.calls" :key="r.call_id">
          <button class="flex w-full flex-wrap items-center gap-x-3 rounded-xl px-1 py-2.5 text-left" @click="emit('open', r.call_id)">
            <StatusShield :status="verdict(r).shield" />
            <span class="min-w-30 flex-1">
              <span class="block text-lg wrap-anywhere">{{ r.caller || "Số ẩn" }}</span>
              <span class="block text-sm text-soft">{{ whenShort(r.started_at) }}</span>
            </span>
            <span class="ml-auto w-28 shrink-0 min-[400px]:w-36 text-right text-sm text-balance text-soft">{{ verdict(r).text }}</span>
          </button>
        </li>
      </ul>
    </section>
  </main>
</template>
