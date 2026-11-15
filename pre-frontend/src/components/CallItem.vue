<script setup lang="ts">
import type { CallLog } from "../types/call";
import StatusShield from "./StatusShield.vue";

const props = defineProps<{
  call: CallLog;
}>();

const emit = defineEmits<{
  (e: "click", call: CallLog): void;
}>();
</script>

<template>
  <div
    role="button"
    tabindex="0"
    @click="emit('click', props.call)"
    class="flex items-center justify-between py-3.5 px-2 rounded-2xl active:bg-gray-100 transition-colors duration-150 cursor-pointer select-none"
  >
    <!-- Left: Shield + Info -->
    <div class="flex items-center space-x-3.5 min-w-0 pr-3">
      <StatusShield :status="call.status" />

      <div class="flex flex-col min-w-0">
        <span class="text-[15px] font-semibold text-gray-900 truncate tracking-tight">
          {{ call.caller }}
        </span>
        <span class="text-[13px] text-gray-400 mt-0.5 font-normal">
          {{ call.timestamp }}
        </span>
      </div>
    </div>

    <!-- Right: Multi-line Status Text -->
    <div class="flex-shrink-0 text-right">
      <p class="text-[12.5px] leading-[1.3] text-gray-500 whitespace-pre-line font-normal">
        {{ call.statusText }}
      </p>
    </div>
  </div>
</template>

