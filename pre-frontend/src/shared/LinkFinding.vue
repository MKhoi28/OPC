<script setup lang="ts">
// Never a clickable link: opening it is exactly what the scammer wants. The server can open it instead.
import { ref } from "vue";
import { ShieldCheck } from "lucide-vue-next";
import { openLink } from "./api";
import { flagText } from "./format";
import type { LinkCheck } from "./types";

const props = defineProps<{ link: LinkCheck }>();
const busy = ref(false);
const problem = ref("");

async function open() {
  busy.value = true;
  problem.value = "";
  try {
    await openLink(props.link);
  } catch (e) {
    problem.value = (e as Error).message;
  }
  busy.value = false;
}
</script>

<template>
  <div>
    <p>Dẫn tới trang <strong class="break-all">{{ link.host || link.url }}</strong></p>
    <p class="text-sm break-all text-soft">{{ link.url }}</p>
    <div role="status">
      <p v-for="f in link.flags" :key="f.code" class="mt-1" :class="f.alert ? 'font-semibold text-alarm' : 'text-watch'">
        {{ flagText(f) }}
      </p>
      <p v-if="link.opened && !link.flags.length" class="mt-1">Đã mở thử: trang không đòi mật khẩu và không tải ứng dụng.</p>
    </div>
    <template v-if="!link.opened && !link.alert">
      <button class="btn-quiet mt-3 w-full py-3" :disabled="busy" @click="open">
        <ShieldCheck class="size-5" aria-hidden="true" /> {{ busy ? "Đang mở thử…" : "Mở thử an toàn" }}
      </button>
      <p class="mt-1 text-sm text-soft">Máy chủ TraceOn mở trang này thay bạn rồi báo lại. Chỉ địa chỉ được gửi đi.</p>
    </template>
    <p v-if="problem" role="alert" class="mt-1 text-alarm">{{ problem }}</p>
  </div>
</template>
