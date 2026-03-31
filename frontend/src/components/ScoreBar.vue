<template>
  <div class="score-bar" :title="`${score} 分`">
    <div class="score-value" :style="{ color: color }">{{ score ?? '-' }}</div>
    <div class="score-track">
      <div class="score-fill" :style="{ width: `${score ?? 0}%`, background: gradient }"></div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  score: { type: Number, default: null },
})

const color = computed(() => {
  if (props.score == null) return 'var(--text-muted)'
  if (props.score >= 80) return '#16a34a'
  if (props.score >= 60) return '#d97706'
  return '#dc2626'
})

const gradient = computed(() => {
  if (props.score == null) return '#e5e7eb'
  if (props.score >= 80) return 'linear-gradient(90deg, #16a34a, #22c55e)'
  if (props.score >= 60) return 'linear-gradient(90deg, #d97706, #f59e0b)'
  return 'linear-gradient(90deg, #dc2626, #ef4444)'
})
</script>

<style scoped>
.score-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 100px;
}
.score-value {
  font-size: 15px;
  font-weight: 700;
  min-width: 28px;
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.score-track {
  flex: 1;
  height: 6px;
  background: #f3f4f6;
  border-radius: 3px;
  overflow: hidden;
}
.score-fill {
  height: 100%;
  border-radius: 3px;
  transition: width 0.6s cubic-bezier(0.4, 0, 0.2, 1);
}
</style>
