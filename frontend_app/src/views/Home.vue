<template>
  <div class="home-view">
    <section class="intro-row">
      <div>
        <h1 class="section-title">选择场景，开始英语口语陪练</h1>
        <p class="section-subtitle">
          面向真实对话训练：支持中英文混合识别、实时语音交互、发音评测、表达纠错和课后量化总结。
        </p>
      </div>

      <div class="quick-status panel">
        <div>
          <span class="metric-label">当前会话</span>
          <strong>{{ chatStore.currentSessionId }}</strong>
        </div>
        <RouterLink class="button secondary" to="/summary">
          <ClipboardList :size="18" />
          <span>查看总结</span>
        </RouterLink>
      </div>
    </section>

    <section class="scenario-grid" aria-label="训练场景">
      <button
        v-for="scenario in chatStore.scenarios"
        :key="scenario.id"
        class="scenario-card"
        :class="{ selected: scenario.id === chatStore.currentScenarioId }"
        type="button"
        @click="chatStore.selectScenario(scenario.id)"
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
            <h2>{{ chatStore.currentScenario.title }} · {{ chatStore.currentScenario.subtitle }}</h2>
          </div>
          <Settings2 :size="22" />
        </div>

        <div class="setting-list">
          <label>
            <span>对话目标</span>
            <textarea v-model="customGoal" rows="3" />
          </label>
          <label>
            <span>纠错节奏</span>
            <select v-model="correctionMode">
              <option value="balanced">自然对话中适度提示</option>
              <option value="strict">每轮结束后详细纠错</option>
              <option value="light">只提醒高影响错误</option>
            </select>
          </label>
          <label>
            <span>训练时长</span>
            <div class="segmented">
              <button
                v-for="option in durationOptions"
                :key="option"
                :class="{ active: duration === option }"
                type="button"
                @click="duration = option"
              >
                {{ option }} min
              </button>
            </div>
          </label>
        </div>

        <div class="action-row">
          <button class="button" type="button" @click="startPractice">
            <Play :size="18" />
            <span>开始练习</span>
          </button>
          <button class="button secondary" type="button" @click="chatStore.resetSession">
            <RefreshCw :size="18" />
            <span>重置会话</span>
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

        <div class="metric-grid">
          <div class="metric-tile">
            <span class="metric-label">发音</span>
            <strong class="metric-value">{{ chatStore.scores.pronunciation }}</strong>
          </div>
          <div class="metric-tile">
            <span class="metric-label">流利度</span>
            <strong class="metric-value">{{ chatStore.scores.fluency }}</strong>
          </div>
          <div class="metric-tile">
            <span class="metric-label">语法</span>
            <strong class="metric-value">{{ chatStore.scores.grammar }}</strong>
          </div>
          <div class="metric-tile">
            <span class="metric-label">互动</span>
            <strong class="metric-value">{{ chatStore.scores.interaction }}</strong>
          </div>
        </div>

        <div class="focus-list">
          <article>
            <span>语音端到端</span>
            <p>录音直接转换为 16k PCM，通过 WebSocket 流式发送到后端。</p>
          </article>
          <article>
            <span>双轨反馈</span>
            <p>主轨保持自然对话，副轨异步接收语法和表达建议。</p>
          </article>
          <article>
            <span>历史上下文</span>
            <p>会话 ID 会传入后端，用于关联 Redis 中的对话记忆。</p>
          </article>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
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

const durationOptions = [5, 10, 15]
const duration = ref(10)
const correctionMode = ref('balanced')
const customGoal = ref(chatStore.currentScenario.target)

const iconMap = {
  interview: BriefcaseBusiness,
  restaurant: Soup,
  meeting: UsersRound,
  travel: MapPinned
}

watch(
  () => chatStore.currentScenarioId,
  () => {
    customGoal.value = chatStore.currentScenario.target
  }
)

const startPractice = () => {
  chatStore.resetSession()
  chatStore.addMessage('system', `训练目标：${customGoal.value}；纠错节奏：${correctionMode.value}`)
  router.push('/practice')
}
</script>

<style scoped>
.home-view {
  display: grid;
  gap: 22px;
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
  min-height: 154px;
  gap: 13px;
  padding: 18px;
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
  grid-template-columns: minmax(0, 1.05fr) minmax(380px, 0.95fr);
  gap: 18px;
}

.setup-panel,
.insight-panel {
  padding: 20px;
}

.panel-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 18px;
}

.panel-title h2 {
  margin: 0;
  font-size: 1.2rem;
}

.panel-title.compact {
  margin-bottom: 14px;
}

.eyebrow {
  margin: 0 0 5px;
  color: var(--accent);
  font-size: 0.76rem;
  font-weight: 850;
}

.setting-list {
  display: grid;
  gap: 15px;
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

textarea,
select {
  width: 100%;
  color: var(--text);
  background: var(--surface-soft);
  border: 1px solid var(--line);
  border-radius: 8px;
  outline: 0;
}

textarea {
  min-height: 88px;
  resize: vertical;
  padding: 12px;
  line-height: 1.6;
}

select {
  height: 44px;
  padding: 0 12px;
}

.segmented {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
}

.segmented button {
  height: 40px;
  color: var(--muted);
  background: var(--surface-soft);
  border: 1px solid var(--line);
  border-radius: 8px;
  cursor: pointer;
  font-weight: 800;
}

.segmented button.active {
  color: #ffffff;
  background: var(--primary);
  border-color: var(--primary);
}

.action-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 18px;
}

.focus-list {
  display: grid;
  gap: 10px;
  margin-top: 15px;
}

.focus-list article {
  padding: 13px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  border-radius: 8px;
}

.focus-list span {
  display: block;
  font-weight: 850;
}

.focus-list p {
  margin: 6px 0 0;
  color: var(--muted);
  line-height: 1.55;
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
  .intro-row {
    grid-template-columns: 1fr;
  }

  .quick-status {
    align-items: stretch;
    flex-direction: column;
  }
}
</style>
