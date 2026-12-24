<script setup lang="ts">
import {
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogOverlay,
  AlertDialogPortal,
  AlertDialogRoot,
  AlertDialogTitle,
} from "reka-ui";

import Button from "./Button.vue";

// Asks before an action that can't be undone, such as deleting files. It is a
// WAI-ARIA alert dialog (Reka UI's): modal, it keeps focus until it is
// answered, starts on Cancel, and Escape cancels. The page opens it
// (`v-model:open`) and acts on `confirm`; cancelling only closes it. The
// default slot says what the action does and why it can't be undone.
const { title, confirmLabel } = defineProps<{
  title: string;
  /** The confirming button's label: what the action does, such as "Replace it". */
  confirmLabel: string;
}>();
const emit = defineEmits<{ confirm: [] }>();
const open = defineModel<boolean>("open", { required: true });
defineSlots<{ default: () => unknown }>();

function confirm(): void {
  open.value = false;
  emit("confirm");
}
</script>

<template>
  <AlertDialogRoot v-model:open="open">
    <AlertDialogPortal>
      <!-- The theme has no zero offsets: centred and full size, it covers the window. -->
      <AlertDialogOverlay class="fixed top-1/2 left-1/2 z-10 size-full -translate-1/2 bg-text/40" />
      <AlertDialogContent
        class="fixed inset-x-md top-1/2 z-10 mx-auto flex max-w-dialog -translate-y-1/2 flex-col gap-md rounded-md border border-border bg-surface-raised p-lg text-md text-text shadow-raised"
      >
        <AlertDialogTitle class="text-lg font-bold">{{ title }}</AlertDialogTitle>
        <AlertDialogDescription as="div" class="flex flex-col gap-sm">
          <slot />
        </AlertDialogDescription>
        <div class="flex flex-wrap justify-end gap-sm">
          <Button variant="secondary" @click="open = false">Cancel</Button>
          <Button variant="danger" @click="confirm">{{ confirmLabel }}</Button>
        </div>
      </AlertDialogContent>
    </AlertDialogPortal>
  </AlertDialogRoot>
</template>
