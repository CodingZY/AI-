<template>
  <div class="visualizer" :class="{ active }" aria-hidden="true">
    <span
      v-for="(bar, index) in normalizedBars"
      :key="index"
      class="visualizer-bar"
      :style="{ height: `${bar}%`, animationDelay: `${index * 22}ms` }"
    />
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  bars: {
    type: Array,
    default: () => []
  },
  active: {
    type: Boolean,
    default: false
  }
})

const normalizedBars = computed(() => {
  const source = props.bars.length ? props.bars : Array.from({ length: 32 }, () => 0.12)
  return source.map((value) => Math.round(Math.max(0.08, Math.min(1, value)) * 100))
})
</script>

<style scoped>
.visualizer {
  display: grid;
  grid-template-columns: repeat(32, minmax(3px, 1fr));
  align-items: center;
  width: 100%;
  height: 78px;
  gap: 5px;
  padding: 10px 12px;
  overflow: hidden;
}

.visualizer-bar {
  min-height: 8px;
  border-radius: 999px;
  background: linear-gradient(180deg, #176b87 0%, #d76f30 100%);
  opacity: 0.42;
  transition:
    height 120ms ease,
    opacity 160ms ease;
}

.visualizer.active .visualizer-bar {
  opacity: 0.9;
  animation: pulse 760ms ease-in-out infinite alternate;
}

@keyframes pulse {
  from {
    transform: scaleY(0.88);
  }
  to {
    transform: scaleY(1.08);
  }
}
</style>
