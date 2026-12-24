<script setup lang="ts">
// Calls waiting for a person first, then the rest.
import { computed, ref } from "vue";
import { duration, hookNames, level, needsReview, sortQueue, when } from "../shared/format";
import type { CallRow } from "../shared/types";

const props = defineProps<{ rows: CallRow[]; current?: string }>();
const emit = defineEmits<{ open: [id: string] }>();
const search = defineModel<string>("search", { required: true });

const all = ref(false);
const waiting = computed(() => props.rows.filter(needsReview).length);
// searching a number looks at its whole history
const list = computed(() =>
  sortQueue(props.rows.filter((r) => (search.value ? r.caller?.includes(search.value) : all.value || needsReview(r)))),
);
const BOX = { high: "bg-alarm text-deep", watch: "bg-watch text-deep", low: "bg-line text-white" };

function state(r: CallRow): string {
  if (r.active) return "Đang gọi";
  if (r.decision) return r.decision === "escalated" ? "Đã chuyển xử lý" : "Đã xem";
  return r.reported ? "Thuê bao báo cáo" : "";
}
</script>

<template>
  <aside class="flex flex-col border-line max-lg:shrink-0 lg:min-h-0 lg:border-r" aria-label="Danh sách cuộc gọi">
    <div class="space-y-3 p-4">
      <input v-model.trim="search" type="search" class="field mt-0" placeholder="Tìm theo số gọi đến" aria-label="Tìm theo số gọi đến" />
      <div class="flex gap-1 text-sm">
        <button
          v-for="[value, name] in [[false, `Cần xem (${waiting})`], [true, `Tất cả (${rows.length})`]] as const"
          :key="name"
          class="rounded-md px-3 py-1.5"
          :class="all === value && !search ? 'bg-white font-semibold text-navy' : 'hover:bg-line'"
          :aria-pressed="all === value && !search"
          @click="(all = value), (search = '')"
        >
          {{ name }}
        </button>
      </div>
    </div>
    <p v-if="!list.length" class="px-4 text-soft">
      {{ search ? "Không có cuộc gọi nào từ số này." : all ? "Chưa có cuộc gọi nào." : "Không còn cuộc gọi nào cần xem." }}
    </p>
    <ul class="lg:min-h-0 lg:flex-1 lg:overflow-y-auto">
      <li v-for="r in list" :key="r.call_id">
        <button
          class="grid w-full grid-cols-[2.75rem_1fr] gap-3 px-4 py-3 text-left hover:bg-line/40"
          :class="r.call_id === current && 'bg-line/60'"
          :aria-current="r.call_id === current || undefined"
          @click="emit('open', r.call_id)"
        >
          <span class="grid h-11 place-items-center rounded-md text-lg font-bold" :class="BOX[level(r.max_call_risk)]">{{ r.max_call_risk }}</span>
          <span class="min-w-0">
            <span class="flex justify-between gap-2">
              <strong class="truncate">{{ r.caller || "Số ẩn" }}</strong>
              <span class="shrink-0 text-sm" :class="r.active ? 'text-beam' : r.reported && !r.decision ? 'text-alarm' : 'text-calm'">{{ state(r) }}</span>
            </span>
            <span class="block text-sm text-soft">{{ when(r.started_at) }}, {{ duration(r.duration_s) }}</span>
            <span class="block truncate text-sm text-soft">{{ hookNames(r.hooks).join(", ") }}</span>
          </span>
        </button>
      </li>
    </ul>
  </aside>
</template>
