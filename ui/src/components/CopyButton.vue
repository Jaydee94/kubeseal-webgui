<template>
  <v-btn
    v-if="clipboardAvailable"
    :prepend-icon="currentIcon"
    :variant="copied ? 'flat' : variant"
    :color="copied ? 'success' : 'primary'"
    size="small"
    class="copy-btn text-none result-action"
    :aria-label="copied ? undefined : accessibleName || undefined"
    @click="copy"
  >
    {{ copied ? 'Copied!' : caption }}
  </v-btn>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { COPIED_FEEDBACK_MS } from '@/constants'
import { copyToClipboard, isClipboardSupported } from '@/utils/clipboard'

const props = defineProps({
  // The text that is copied to the clipboard.
  text: {
    type: String,
    required: true
  },
  // Accessible name of the button, if the caption alone is ambiguous (it
  // must start with the caption, so that the visible label is in the name).
  accessibleName: {
    type: String,
    default: ''
  },
  // The text of the button, e.g. "Copy".
  caption: {
    type: String,
    required: true
  },
  variant: {
    type: String,
    default: 'text'
  }
})

const emit = defineEmits(['copied', 'copy-failed'])

const clipboardAvailable = isClipboardSupported()
const copied = ref(false)
const currentIcon = computed(() => (copied.value ? 'mdi-check' : 'mdi-content-copy'))
let resetTimer = null

async function copy() {
  if (!(await copyToClipboard(props.text))) {
    emit('copy-failed')
    return
  }
  copied.value = true
  emit('copied')
  clearTimeout(resetTimer)
  resetTimer = setTimeout(() => {
    copied.value = false
  }, COPIED_FEEDBACK_MS)
}

onBeforeUnmount(() => clearTimeout(resetTimer))
</script>
