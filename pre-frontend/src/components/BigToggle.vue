<script setup lang="ts">
const props = defineProps<{
  modelValue: boolean;
}>();

const emit = defineEmits<{
  (e: "update:modelValue", value: boolean): void;
}>();

function toggle() {
  emit("update:modelValue", !props.modelValue);
}
</script>

<template>
  <button
    type="button"
    role="switch"
    :aria-checked="modelValue"
    @click="toggle"
    class="relative inline-flex items-center w-[172px] h-[96px] rounded-full p-[8px] transition-colors duration-300 ease-in-out cursor-pointer focus:outline-none focus-visible:ring-4 focus-visible:ring-emerald-300 active:scale-[0.98] select-none"
    :class="modelValue ? 'bg-[#00c853]' : 'bg-[#d1d5db]'"
    aria-label="Bật tắt tính năng phân tích cuộc gọi TraceOn"
  >
    <!-- White Knob -->
    <span
      class="inline-block w-[80px] h-[80px] rounded-full bg-white shadow-[0_4px_12px_rgba(0,0,0,0.18)] transform transition-transform duration-300 ease-out will-change-transform"
      :class="modelValue ? 'translate-x-[76px]' : 'translate-x-0'"
    />
  </button>
</template>

