<template>
  <div class="summary-view">
    <section class="summary-head">
      <div>
        <h1 class="section-title">练习总结</h1>
        <p class="section-subtitle">
          基于当前会话的对话记录、实时纠错和发音指标，生成可量化的复盘视图。
        </p>
      </div>

      <RouterLink class="button" to="/">
        <Mic :size="18" />
        <span>开始新练习</span>
      </RouterLink>
    </section>

    <section class="score-band panel">
      <div class="overall-score">
        <span>综合评分</span>
        <strong>{{ overallScore }}</strong>
      </div>
      <div class="metric-grid">
        <div v-for="metric in scoreMetrics" :key="metric.key" class="metric-tile">
          <span class="metric-label">{{ metric.label }}</span>
          <strong class="metric-value">{{ metric.value }}</strong>
        </div>
      </div>
    </section>

    <section class="summary-grid">
      <div class="panel radar-panel">
        <div class="panel-title">
          <h2>能力画像</h2>
          <ChartNoAxesColumnIncreasing :size="22" />
        </div>
        <div class="radar" aria-label="能力雷达图">
          <div class="radar-grid"></div>
          <div
            v-for="metric in scoreMetrics"
            :key="metric.key"
            class="radar-axis"
            :style="{ transform: `rotate(${metric.angle}deg)` }"
          >
            <span :style="{ transform: `rotate(${-metric.angle}deg)` }">{{ metric.label }}</span>
          </div>
          <div class="radar-shape" :style="{ clipPath: radarPolygon }"></div>
        </div>
      </div>

      <div class="panel recap-panel">
        <div class="panel-title">
          <h2>会话概览</h2>
          <Clock3 :size="22" />
        </div>

        <div class="recap-list">
          <div>
            <span>训练场景</span>
            <strong>{{ scenarioTitle }}</strong>
          </div>
          <div>
            <span>对话轮次</span>
            <strong>{{ dialogueTurns }}</strong>
          </div>
          <div>
            <span>练习时长</span>
            <strong>{{ practiceMinutes }} min</strong>
          </div>
          <div>
            <span>纠错数量</span>
            <strong>{{ correctionCount }}</strong>
          </div>
        </div>

        <div class="advice-box">
          <strong>本轮亮点</strong>
          <p v-for="item in strengthItems" :key="item.label">{{ item.value }}</p>
        </div>

        <div v-if="dialogueOverviewText" class="advice-box compact">
          <strong>对话摘要</strong>
          <p>{{ dialogueOverviewText }}</p>
        </div>

      </div>
    </section>

    <section class="summary-grid lower">
      <div class="panel list-panel">
        <div class="panel-title">
          <h2>重点纠错</h2>
          <BadgeAlert :size="22" />
        </div>
        <div v-if="correctionItems.length === 0" class="placeholder">
          暂无纠错记录。完成一次语音对话后，这里会展示原句、建议表达和原因。
        </div>
        <article v-for="item in correctionItems" :key="item.id" class="summary-item">
          <strong>{{ item.original_text || '未提供原句' }}</strong>
          <span>{{ item.suggestion || item.feedback }}</span>
        </article>

        <div v-if="improvementItems.length > 0" class="embedded-list">
          <article v-for="item in improvementItems" :key="item.label" class="summary-item">
            <strong>{{ item.label }}</strong>
            <span>{{ item.value }}</span>
          </article>
        </div>
      </div>

      <div class="panel list-panel">
        <div class="panel-title">
          <h2>练习计划</h2>
          <Volume2 :size="22" />
        </div>
        <article v-for="note in practicePlanItems" :key="note.label" class="summary-item">
          <strong>{{ note.label }}</strong>
          <span>{{ note.value }}</span>
        </article>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import {
  BadgeAlert,
  ChartNoAxesColumnIncreasing,
  Clock3,
  Mic,
  Volume2
} from 'lucide-vue-next'
import { useChatStore } from '@/stores/chatStore'

const chatStore = useChatStore()

const summary = computed(() => chatStore.latestSummary ?? {})
const summaryScores = computed(() => summary.value.scores ?? {})

const scoreMetrics = computed(() => [
  { key: 'pronunciation', label: '发音', value: scoreValue('pronunciation'), angle: 0 },
  { key: 'fluency', label: '流利度', value: scoreValue('fluency'), angle: 90 },
  { key: 'grammar', label: '语法', value: scoreValue('grammar'), angle: 180 },
  { key: 'vocabulary', label: '词汇', value: scoreValue('vocabulary'), angle: 270 }
])

const scoreValue = (key) => Number(summaryScores.value[key] ?? chatStore.scores[key] ?? 0)

const overallScore = computed(() => {
  const values = scoreMetrics.value.map((item) => item.value)
  return Math.round(values.reduce((sum, value) => sum + value, 0) / values.length)
})

const asArray = (value) => {
  if (Array.isArray(value)) return value
  if (typeof value === 'string' && value.trim()) return [value.trim()]
  return []
}

const asObject = (value) => (value && typeof value === 'object' && !Array.isArray(value) ? value : {})
const asText = (value) => (typeof value === 'string' ? value.trim() : '')

const dialogueOverview = computed(() => asObject(summary.value.dialogue_overview))
const correctionOverview = computed(() => asObject(summary.value.correction_overview))
const sessionMetrics = computed(() => asObject(summary.value.session_metrics))
const dialogueOverviewText = computed(() => {
  const raw = summary.value.dialogue_overview
  if (typeof raw === 'string') return raw
  return dialogueOverview.value.summary ?? dialogueOverview.value.compressed_content ?? ''
})

const summaryText = computed(() => {
  return summary.value.summary_text || dialogueOverviewText.value || '本次练习已完成，请结合纠错和练习计划继续复盘。'
})

const scenarioTitle = computed(() => {
  const scenario = sessionMetrics.value.scenario ?? dialogueOverview.value.scenario
  return chatStore.scenarios.find((item) => item.id === scenario)?.title ?? chatStore.currentScenario.title
})

const dialogueTurns = computed(() => {
  return (
    sessionMetrics.value.dialogue_turns ??
    sessionMetrics.value.user_turn_count ??
    dialogueOverview.value.turn_count ??
    dialogueOverview.value.user_turn_count ??
    chatStore.messages.filter((item) => item.role === 'user').length
  )
})

const practiceMinutes = computed(() => {
  return sessionMetrics.value.duration_minutes ?? dialogueOverview.value.duration_minutes ?? chatStore.sessionMinutes
})

const correctionCount = computed(() => {
  return (
    sessionMetrics.value.correction_count ??
    correctionOverview.value.total_count ??
    chatStore.corrections.length
  )
})

const correctionItems = computed(() => {
  if (chatStore.corrections.length > 0) return chatStore.corrections.slice(0, 5)
  const overviewText = asText(summary.value.correction_overview)
  if (overviewText) {
    return [
      {
        id: 'summary-correction-overview',
        original_text: '纠错概览',
        suggestion: overviewText,
        feedback: overviewText
      }
    ]
  }
  const items = correctionOverview.value.items ?? correctionOverview.value.examples ?? []
  if (!Array.isArray(items)) return []
  return items.slice(0, 5).map((item, index) => ({
    id: `summary-correction-${index}`,
    original_text: item.original_text ?? item.original ?? '',
    suggestion: item.corrected_text ?? item.suggestion ?? '',
    feedback: item.feedback ?? item.reason ?? ''
  }))
})

const improvementItems = computed(() => {
  if (chatStore.pronunciationNotes.length > 0) return chatStore.pronunciationNotes
  return asArray(summary.value.improvements).slice(0, 5).map((item, index) => ({
    label: `改进点 ${index + 1}`,
    value: item
  }))
})

const strengthItems = computed(() => {
  return asArray(summary.value.strengths).slice(0, 5).map((item, index) => ({
    label: `亮点 ${index + 1}`,
    value: item
  }))
})

const practicePlanItems = computed(() => {
  return asArray(summary.value.practice_plan).slice(0, 5).map((item, index) => ({
    label: `计划 ${index + 1}`,
    value: item
  }))
})

const radarPolygon = computed(() => {
  const center = 50
  const radius = 42
  const points = scoreMetrics.value.map((metric, index) => {
    const angle = (-90 + index * 90) * (Math.PI / 180)
    const scale = metric.value / 100
    const x = center + Math.cos(angle) * radius * scale
    const y = center + Math.sin(angle) * radius * scale
    return `${x}% ${y}%`
  })
  return `polygon(${points.join(', ')})`
})
</script>

<style scoped>
.summary-view {
  display: grid;
  gap: 20px;
}

.summary-head,
.score-band {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
}

.score-band {
  padding: 18px;
}

.overall-score {
  display: grid;
  place-items: center;
  width: 140px;
  height: 140px;
  flex: 0 0 auto;
  color: #ffffff;
  background: var(--primary);
  border-radius: 8px;
}

.overall-score span {
  font-size: 0.86rem;
  font-weight: 800;
}

.overall-score strong {
  font-size: 3.3rem;
  line-height: 1;
}

.score-band .metric-grid {
  flex: 1;
}

.summary-grid {
  display: grid;
  grid-template-columns: minmax(0, 0.95fr) minmax(360px, 1.05fr);
  gap: 18px;
}

.summary-grid.lower {
  grid-template-columns: minmax(0, 0.95fr) minmax(360px, 1.05fr);
}

.radar-panel,
.recap-panel,
.list-panel {
  padding: 20px;
}

.panel-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
}

.panel-title h2 {
  margin: 0;
  font-size: 1.16rem;
}

.radar {
  position: relative;
  width: min(360px, 100%);
  aspect-ratio: 1;
  margin: 0 auto;
}

.radar-grid {
  position: absolute;
  inset: 12%;
  border: 1px solid var(--line);
  border-radius: 50%;
  background:
    radial-gradient(circle, transparent 30%, var(--line) 31%, transparent 32%),
    radial-gradient(circle, transparent 58%, var(--line) 59%, transparent 60%),
    linear-gradient(90deg, transparent 49.5%, var(--line) 50%, transparent 50.5%),
    linear-gradient(0deg, transparent 49.5%, var(--line) 50%, transparent 50.5%);
}

.radar-axis {
  position: absolute;
  inset: 6%;
  transform-origin: 50% 50%;
}

.radar-axis span {
  position: absolute;
  top: 0;
  left: 50%;
  padding: 4px 7px;
  color: var(--muted);
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 999px;
  font-size: 0.76rem;
  font-weight: 850;
}

.radar-shape {
  position: absolute;
  inset: 12%;
  background: rgba(23, 107, 135, 0.32);
  border: 2px solid var(--primary);
}

.recap-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.recap-list div {
  padding: 14px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  border-radius: 8px;
}

.recap-list span {
  display: block;
  color: var(--muted);
  font-size: 0.8rem;
  font-weight: 850;
}

.recap-list strong {
  display: block;
  margin-top: 7px;
  font-size: 1.2rem;
}

.advice-box {
  margin-top: 14px;
  padding: 15px;
  color: #284258;
  background: #fff6e8;
  border: 1px solid #efd3a7;
  border-radius: 8px;
}

.advice-box p {
  margin: 7px 0 0;
  line-height: 1.62;
}

.embedded-list {
  display: grid;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
}

.embedded-list > strong {
  color: var(--text);
}

.summary-item {
  display: grid;
  gap: 7px;
  padding: 13px 0;
  border-top: 1px solid var(--line);
}

.summary-item strong {
  color: var(--text);
}

.summary-item span,
.placeholder {
  color: var(--muted);
  line-height: 1.55;
}

@media (max-width: 900px) {
  .summary-head,
  .score-band {
    align-items: flex-start;
    flex-direction: column;
  }

  .overall-score {
    width: 100%;
    height: auto;
    min-height: 100px;
  }

  .summary-grid,
  .summary-grid.lower {
    grid-template-columns: 1fr;
  }
}
</style>
