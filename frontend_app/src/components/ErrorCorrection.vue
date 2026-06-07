<template>
  <section class="correction-panel">
    <div class="panel-heading">
      <div>
        <p class="eyebrow">实时反馈</p>
        <h2>纠错与表达建议</h2>
      </div>
      <span class="count">{{ corrections.length }}</span>
    </div>

    <div v-if="feedbackStatus && corrections.length === 0" class="empty-state perfect-state">
      <CheckCircle2 :size="24" />
      <strong>{{ feedbackStatus }}</strong>
      <span>这句话语法和表达都可以，继续保持。</span>
    </div>

    <div v-else-if="corrections.length === 0" class="empty-state">
      <CheckCircle2 :size="24" />
      <strong>暂无纠错记录</strong>
      <span>开始对话后，语法、措辞和发音建议会显示在这里。</span>
    </div>

    <div v-else class="correction-list">
      <article v-for="item in corrections" :key="item.id" class="correction-item">
        <div class="correction-topline">
          <span class="tag">{{ labelMap[item.type] ?? '表达' }}</span>
          <span class="time">{{ item.createdAt }}</span>
        </div>

        <p v-if="item.original_text" class="original">
          <span>原句</span>
          {{ item.original_text }}
        </p>

        <p v-if="item.suggestion" class="suggestion">
          <span>建议</span>
          {{ item.suggestion }}
        </p>

        <p class="feedback">{{ item.feedback || '表达基本准确，可以继续保持自然语速。' }}</p>
      </article>
    </div>
  </section>
</template>

<script setup>
import { CheckCircle2 } from 'lucide-vue-next'

defineProps({
  corrections: {
    type: Array,
    required: true
  },
  feedbackStatus: {
    type: String,
    default: ''
  }
})

const labelMap = {
  grammar: '语法',
  pronunciation: '发音',
  vocabulary: '措辞',
  fluency: '流利度'
}
</script>

<style scoped>
.correction-panel {
  display: flex;
  flex-direction: column;
  min-height: 0;
  height: 100%;
  padding: 18px;
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 8px;
}

.panel-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 14px;
  border-bottom: 1px solid var(--line);
}

.eyebrow {
  margin: 0 0 5px;
  color: var(--accent);
  font-size: 0.76rem;
  font-weight: 850;
}

h2 {
  margin: 0;
  font-size: 1.08rem;
  letter-spacing: 0;
}

.count {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 8px;
  color: #ffffff;
  background: var(--primary);
  font-weight: 850;
}

.empty-state {
  display: grid;
  place-items: center;
  align-content: center;
  flex: 1;
  gap: 8px;
  min-height: 220px;
  color: var(--muted);
  text-align: center;
}

.empty-state strong {
  color: var(--text);
}

.perfect-state {
  color: var(--green);
}

.empty-state span {
  max-width: 230px;
  line-height: 1.55;
}

.correction-list {
  display: grid;
  gap: 12px;
  margin-top: 14px;
  overflow: auto;
}

.correction-item {
  padding: 14px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  border-left: 4px solid var(--accent);
  border-radius: 8px;
}

.correction-topline {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 10px;
}

.tag {
  padding: 3px 8px;
  color: var(--primary-strong);
  background: #dff0f3;
  border-radius: 999px;
  font-size: 0.74rem;
  font-weight: 850;
}

.time {
  color: var(--muted);
  font-size: 0.76rem;
}

.original,
.suggestion,
.feedback {
  margin: 0;
  line-height: 1.58;
}

.original,
.suggestion {
  display: grid;
  gap: 3px;
}

.original {
  color: #516078;
}

.suggestion {
  margin-top: 9px;
  color: var(--green);
  font-weight: 700;
}

.original span,
.suggestion span {
  color: var(--muted);
  font-size: 0.72rem;
  font-weight: 850;
}

.feedback {
  margin-top: 10px;
  color: var(--text);
}
</style>
