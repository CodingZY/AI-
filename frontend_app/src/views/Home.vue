<template>
  <div class="home-view">
    <section class="intro-row">
      <div>
        <h1 class="section-title">选择场景，开始练习</h1>
        <p class="section-subtitle">选择练习场景，填写对话目标；不填写时使用默认目标。</p>
      </div>

      <div class="quick-status panel">
        <div>
          <span class="metric-label">当前用户</span>
          <strong>user_id: {{ chatStore.currentUserId }}</strong>
        </div>
        <button class="button secondary" type="button" @click="loadHistorySessions" :disabled="historyLoading">
          <ClipboardList :size="18" />
          <span>{{ historyLoading ? '加载中' : '查看历史总结' }}</span>
        </button>
      </div>
    </section>

    <section class="scenario-grid" aria-label="训练场景">
      <button
        v-for="scenario in homeScenarios"
        :key="scenario.id"
        class="scenario-card"
        :class="{ selected: scenario.id === chatStore.currentScenarioId }"
        type="button"
        @click="selectScenario(scenario.id)"
      >
        <span class="scenario-icon">
          <component :is="iconMap[scenario.id]" :size="24" />
        </span>
        <span class="scenario-content">
          <strong>{{ scenario.title }}</strong>
          <small>{{ scenario.subtitle }}</small>
          <span>{{ scenario.target }}</span>
        </span>
        <span class="level">{{ scenario.level }}</span>
      </button>
    </section>

    <section class="workspace-row">
      <div class="panel setup-panel">
        <div class="panel-title">
          <div>
            <p class="eyebrow">练习设置</p>
            <h2>{{ selectedScenario.title }} · {{ selectedScenario.subtitle }}</h2>
          </div>
          <Settings2 :size="22" />
        </div>

        <label>
          <span>对话目标</span>
          <textarea v-model="customGoal" :placeholder="selectedScenario.target" rows="4" />
        </label>

        <div class="action-row">
          <button class="button" type="button" @click="startPractice">
            <Play :size="18" />
            <span>开始练习</span>
          </button>
          <button class="button secondary" type="button" @click="resetGoal">
            <RefreshCw :size="18" />
            <span>恢复默认</span>
          </button>
        </div>
      </div>

      <div class="panel insight-panel">
        <div class="panel-title compact">
          <div>
            <p class="eyebrow">能力快照</p>
            <h2>本次训练关注点</h2>
          </div>
          <Gauge :size="22" />
        </div>

        <div class="ability-list">
          <article v-for="item in abilityItems" :key="item.key">
            <span>{{ item.label }}</span>
            <p>{{ item.description }}</p>
          </article>
        </div>
      </div>
  </section>

    <section v-if="showHistory" class="panel history-panel">
      <div class="panel-title compact">
        <div>
          <p class="eyebrow">历史总结</p>
          <h2>最近 {{ chatStore.historySessions.length }} 次练习</h2>
        </div>
        <ClipboardList :size="22" />
      </div>

      <div v-if="historyError" class="history-empty">{{ historyError }}</div>
      <div v-else-if="chatStore.historySessions.length === 0" class="history-empty">
        暂无历史总结。完成一次练习后会在这里展示记录。
      </div>
      <div v-else class="history-list">
        <button
          v-for="session in chatStore.historySessions"
          :key="session.session_id"
          class="history-item"
          type="button"
          @click="openHistorySummary(session.session_id)"
        >
          <span>
            <strong>{{ session.summary_txt || session.summary_text || '暂无总结文本' }}</strong>
            <small>{{ formatDate(session.create_time || session.created_at) }}</small>
          </span>
          <span class="history-status">{{ scenarioName(session.scenario) }}</span>
        </button>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  BriefcaseBusiness,
  ClipboardList,
  Gauge,
  MapPinned,
  Play,
  RefreshCw,
  Settings2,
  Soup,
  UsersRound
} from 'lucide-vue-next'
import { useChatStore } from '@/stores/chatStore'

const router = useRouter()
const chatStore = useChatStore()
const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000'

const homeScenarios = [
  {
    id: 'interview',
    title: '面试',
    subtitle: 'Behavioral interview',
    level: 'B1-B2',
    target: '自我介绍、经历复盘、追问应答',
    prompt:
      'You are an interviewer for a product operations role. Ask concise follow-up questions and keep the conversation realistic.'
  },
  {
    id: 'restaurant',
    title: '点餐',
    subtitle: 'Restaurant ordering',
    level: 'A2-B1',
    target: '偏好表达、礼貌请求、确认订单',
    prompt:
      'You are a restaurant server. Help the learner order food, ask preference questions, and correct unclear expressions gently.'
  },
  {
    id: 'meeting',
    title: '会议',
    subtitle: 'Business meeting',
    level: 'B1-C1',
    target: '观点陈述、异议回应、行动项确认',
    prompt:
      'You are a meeting host. Discuss project progress, blockers, next steps, and invite the learner to speak up naturally.'
  },
  {
    id: 'travel',
    title: '出行',
    subtitle: 'Airport and hotel',
    level: 'A2-B2',
    target: '问路、入住、问题协商',
    prompt:
      'You are a helpful airport and hotel staff member. Create practical travel situations and keep the exchange short.'
  }
]

const iconMap = {
  interview: BriefcaseBusiness,
  restaurant: Soup,
  meeting: UsersRound,
  travel: MapPinned
}

const selectedScenario = computed(
  () => homeScenarios.find((item) => item.id === chatStore.currentScenarioId) ?? homeScenarios[0]
)

const customGoal = ref(selectedScenario.value.target)
const showHistory = ref(false)
const historyLoading = ref(false)
const historyError = ref('')

const abilityItems = computed(() => [
  {
    key: 'pronunciation',
    label: '发音准确',
    description: '发音标准度和清晰度'
  },
  {
    key: 'fluency',
    label: '流利程度',
    description: '语速、停顿和表达连贯性'
  },
  {
    key: 'grammar',
    label: '语法表达',
    description: '句式结构和语法准确性'
  },
  {
    key: 'vocabulary',
    label: '词汇表达',
    description: '采用高级词汇或亮点词汇'
  }
])

watch(
  () => chatStore.currentScenarioId,
  () => {
    customGoal.value = selectedScenario.value.target
  }
)

const selectScenario = (scenarioId) => {
  chatStore.selectScenario(scenarioId)
}

const resetGoal = () => {
  customGoal.value = selectedScenario.value.target
}

const startPractice = async () => {
  const response = await fetch(`${apiBaseUrl}/api/sessions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      scenario: selectedScenario.value.id,
      user_id: chatStore.currentUserId
    })
  })
  const session = await response.json()
  const goal = customGoal.value.trim() || selectedScenario.value.target
  const prompt = `${selectedScenario.value.prompt}\nTraining goal: ${goal}`

  chatStore.resetSession(session.session_id)
  chatStore.setPracticePrompt(prompt)
  chatStore.addMessage('system', prompt)
  router.push('/practice')
}

const loadHistorySessions = async () => {
  showHistory.value = true
  historyLoading.value = true
  historyError.value = ''
  const response = await fetch(`${apiBaseUrl}/api/sessions?limit=10&user_id=${chatStore.currentUserId}`)
  if (response.ok) {
    chatStore.setHistorySessions(await response.json())
  } else {
    historyError.value = '历史总结加载失败，请稍后重试。'
  }
  historyLoading.value = false
}

const openHistorySummary = async (sessionId) => {
  const response = await fetch(`${apiBaseUrl}/api/sessions/${sessionId}/summary?user_id=${chatStore.currentUserId}`)
  if (!response.ok) return
  const payload = await response.json()
  chatStore.setLatestSummary(payload.summary)
  router.push('/summary')
}

const scenarioName = (scenarioId) => {
  return homeScenarios.find((item) => item.id === scenarioId)?.title ?? scenarioId ?? '练习'
}

const formatDate = (value) => {
  if (!value) return '未知时间'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit'
  }).format(date)
}
</script>

<style scoped>
.home-view {
  display: grid;
  gap: 18px;
}

.intro-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(280px, 390px);
  align-items: end;
  gap: 18px;
}

.quick-status {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 16px;
}

.quick-status strong {
  display: block;
  margin-top: 5px;
  overflow-wrap: anywhere;
  font-size: 0.95rem;
}

.scenario-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

.scenario-card {
  position: relative;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  min-height: 140px;
  gap: 13px;
  padding: 16px;
  text-align: left;
  color: var(--text);
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 8px;
  cursor: pointer;
  box-shadow: 0 10px 24px rgba(23, 44, 70, 0.07);
}

.scenario-card:hover,
.scenario-card.selected {
  border-color: var(--primary);
}

.scenario-card.selected {
  box-shadow: 0 16px 34px rgba(23, 107, 135, 0.18);
}

.scenario-icon {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  color: var(--primary);
  background: #e3f2f5;
  border-radius: 8px;
}

.scenario-content {
  display: grid;
  align-content: start;
  gap: 6px;
  min-width: 0;
}

.scenario-content strong {
  font-size: 1.08rem;
}

.scenario-content small {
  color: var(--muted);
  font-weight: 700;
}

.scenario-content span {
  color: #42516a;
  line-height: 1.45;
}

.level {
  position: absolute;
  right: 14px;
  bottom: 12px;
  color: var(--accent);
  font-size: 0.8rem;
  font-weight: 850;
}

.workspace-row {
  display: grid;
  grid-template-columns: minmax(0, 0.95fr) minmax(380px, 1.05fr);
  gap: 18px;
}

.setup-panel,
.insight-panel {
  padding: 18px;
}

.panel-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 16px;
}

.panel-title h2 {
  margin: 0;
  font-size: 1.15rem;
}

.panel-title.compact {
  margin-bottom: 12px;
}

.eyebrow {
  margin: 0 0 5px;
  color: var(--accent);
  font-size: 0.76rem;
  font-weight: 850;
}

label {
  display: grid;
  gap: 8px;
}

label span {
  color: var(--muted);
  font-size: 0.84rem;
  font-weight: 850;
}

textarea {
  width: 100%;
  min-height: 104px;
  resize: vertical;
  padding: 12px;
  color: var(--text);
  line-height: 1.6;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  border-radius: 8px;
  outline: 0;
}

.action-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 16px;
}

.ability-list {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.ability-list article {
  display: grid;
  gap: 7px;
  min-height: 118px;
  padding: 14px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  border-radius: 8px;
}

.ability-list span {
  color: var(--muted);
  font-size: 0.84rem;
  font-weight: 850;
}

.ability-list strong {
  font-size: 1.9rem;
}

.ability-list p {
  margin: 0;
  color: var(--muted);
  line-height: 1.45;
}

.history-panel {
  padding: 18px;
}

.history-list {
  display: grid;
  gap: 10px;
}

.history-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 13px 14px;
  color: var(--text);
  text-align: left;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  border-radius: 8px;
  cursor: pointer;
}

.history-item:hover {
  border-color: var(--primary);
}

.history-item strong,
.history-item small {
  display: block;
}

.history-item strong {
  display: -webkit-box;
  overflow: hidden;
  line-height: 1.45;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.history-item small {
  margin-top: 4px;
  color: var(--muted);
}

.history-status {
  color: var(--green);
  font-size: 0.8rem;
  font-weight: 850;
}

.history-empty {
  padding: 16px;
  color: var(--muted);
  background: var(--surface-soft);
  border: 1px solid var(--line);
  border-radius: 8px;
}

@media (max-width: 1120px) {
  .scenario-grid,
  .workspace-row,
  .intro-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 760px) {
  .scenario-grid,
  .workspace-row,
  .intro-row,
  .ability-list {
    grid-template-columns: 1fr;
  }

  .quick-status {
    align-items: stretch;
    flex-direction: column;
  }
}
</style>
