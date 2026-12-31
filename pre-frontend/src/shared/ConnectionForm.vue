<script setup lang="ts">
import { ref } from "vue";
import { health, listCalls, settings } from "./api";

const result = ref<{ ok: boolean; text: string }>();
const checking = ref(false);
async function check() {
  checking.value = true;
  try {
    const h = await health();
    await listCalls({ callee: settings.myNumber }); // /health answers without a token, so this checks it
    result.value = { ok: true, text: `Đã kết nối. Mô hình đang chạy: ${h.model}.` };
  } catch (e) {
    result.value = { ok: false, text: (e as Error).message };
  }
  checking.value = false;
}
</script>

<template>
  <form class="space-y-4" @submit.prevent="check">
    <label class="block">
      Địa chỉ máy chủ
      <input v-model.trim="settings.baseUrl" class="field" inputmode="url" autocapitalize="off" spellcheck="false" />
    </label>
    <label class="block">
      Mã truy cập
      <input v-model.trim="settings.token" class="field" type="password" autocomplete="off" />
    </label>
    <button class="btn-quiet" :disabled="checking">Kiểm tra kết nối</button>
    <p v-if="result" role="status" :class="result.ok ? 'text-calm' : 'text-alarm'">{{ result.text }}</p>
  </form>
</template>
