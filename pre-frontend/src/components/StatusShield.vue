<script setup lang="ts">
import type { CallStatus } from "../types/call";

defineProps<{
  status: CallStatus;
}>();
</script>

<template>
  <div class="relative flex-shrink-0 w-6 h-6 flex items-center justify-center">
    <!-- Safe: Green shield with checkmark -->
    <svg
      v-if="status === 'safe'"
      class="w-5 h-6 text-[#00c853]"
      viewBox="0 0 24 28"
      fill="currentColor"
      xmlns="http://www.w3.org/2000/svg"
    >
      <path
        d="M12 0L2 4.5V11.8C2 19.3 6.3 26.2 12 28C17.7 26.2 22 19.3 22 11.8V4.5L12 0Z"
      />
      <!-- White Checkmark -->
      <path
        d="M9.5 14.5L6.8 11.8L5.5 13.1L9.5 17.1L18.5 8.1L17.2 6.8L9.5 14.5Z"
        fill="white"
      />
    </svg>

    <!-- Warning / Danger: Orange/Red shield with exclamation mark -->
    <svg
      v-else-if="status === 'warning'"
      class="w-5 h-6 text-[#f97316]"
      viewBox="0 0 24 28"
      fill="currentColor"
      xmlns="http://www.w3.org/2000/svg"
    >
      <path
        d="M12 0L2 4.5V11.8C2 19.3 6.3 26.2 12 28C17.7 26.2 22 19.3 22 11.8V4.5L12 0Z"
      />
      <!-- White Exclamation Mark -->
      <path
        d="M10.8 6.5H13.2V14.5H10.8V6.5ZM10.8 16.5H13.2V19H10.8V16.5Z"
        fill="white"
      />
    </svg>

    <!-- Unanalyzed: Gray shield with minus bar -->
    <svg
      v-else
      class="w-5 h-6 text-[#6b7280]"
      viewBox="0 0 24 28"
      fill="currentColor"
      xmlns="http://www.w3.org/2000/svg"
    >
      <path
        d="M12 0L2 4.5V11.8C2 19.3 6.3 26.2 12 28C17.7 26.2 22 19.3 22 11.8V4.5L12 0Z"
      />
      <!-- White Minus Bar -->
      <path
        d="M6.5 13H17.5V15.5H6.5V13Z"
        fill="white"
      />
    </svg>
  </div>
</template>

