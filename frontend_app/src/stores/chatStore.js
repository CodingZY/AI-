import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

const nowTime = () =>
  new Intl.DateTimeFormat('zh-CN', {
    hour: '2-digit',
    minute: '2-digit'
  }).format(new Date())

export const scenarios = [
  {
    id: 'interview',
    title: '面试',
    subtitle: 'Behavioral interview',
    level: 'B1-B2',
    target: '自我介绍、经历复盘、追问应答',
    prompt:
      'You are an interviewer for a product operations role. Ask concise follow-up questions and keep the conversation realistic.',
    opening:
      'Hi, welcome. Could you start by introducing yourself and one project you are proud of?'
  },
  {
    id: 'restaurant',
    title: '点餐',
    subtitle: 'Restaurant ordering',
    level: 'A2-B1',
    target: '偏好表达、礼貌请求、确认订单',
    prompt:
      'You are a restaurant server. Help the learner order food, ask preference questions, and correct unclear expressions gently.',
    opening:
      'Good evening. Do you already have something in mind, or would you like a recommendation?'
  },
  {
    id: 'meeting',
    title: '会议',
    subtitle: 'Business meeting',
    level: 'B1-C1',
    target: '观点陈述、异议回应、行动项确认',
    prompt:
      'You are a meeting host. Discuss project progress, blockers, next steps, and invite the learner to speak up naturally.',
    opening:
      "Let's begin with your update. What progress did your team make this week?"
  },
  {
    id: 'travel',
    title: '出行',
    subtitle: 'Airport and hotel',
    level: 'A2-B2',
    target: '问路、入住、问题协商',
    prompt:
      'You are a helpful airport and hotel staff member. Create practical travel situations and keep the exchange short.',
    opening:
      'Hello. Are you checking in for a flight or do you need help finding your gate?'
  }
]

const defaultScores = {
  pronunciation: 82,
  fluency: 76,
  grammar: 84,
  vocabulary: 79
}

const emptyScores = {
  pronunciation: 0,
  fluency: 0,
  grammar: 0,
  vocabulary: 0
}

export const useChatStore = defineStore('chat', () => {
  const currentUserId = ref(1)
  const currentSessionId = ref('')
  const currentScenarioId = ref('interview')
  const practicePrompt = ref('')
  const latestSummary = ref(null)
  const historySessions = ref([])
  const sessionStartedAt = ref(null)
  const messages = ref([])
  const corrections = ref([])
  const pronunciationNotes = ref([
    { label: '/th/ sound', value: 'think, thanks 中舌尖位置偏后', severity: 'medium' },
    { label: 'Sentence stress', value: '核心名词和动词可更突出', severity: 'low' }
  ])
  const scores = ref({ ...defaultScores })
  const transcriptDraft = ref('')
  const feedbackStatus = ref('')

  const currentScenario = computed(
    () => scenarios.find((item) => item.id === currentScenarioId.value) ?? scenarios[0]
  )

  const sessionMinutes = computed(() => {
    if (!sessionStartedAt.value) return 0
    return Math.max(1, Math.round((Date.now() - sessionStartedAt.value) / 60000))
  })

  const overallScore = computed(() => {
    const values = Object.values(scores.value)
    return Math.round(values.reduce((sum, value) => sum + value, 0) / values.length)
  })

  const selectScenario = (scenarioId) => {
    currentScenarioId.value = scenarioId
  }

  const resetSession = (sessionId = `session_${Date.now()}`) => {
    currentSessionId.value = sessionId
    sessionStartedAt.value = Date.now()
    corrections.value = []
    transcriptDraft.value = ''
    feedbackStatus.value = ''
    scores.value = { ...defaultScores }
    messages.value = [
      {
        id: crypto.randomUUID(),
        role: 'assistant',
        content: currentScenario.value.opening,
        time: nowTime(),
        streaming: false
      }
    ]
  }

  const ensureSession = () => {
    if (messages.value.length === 0) {
      resetSession()
    }
  }

  const addMessage = (role, content, extra = {}) => {
    messages.value.push({
      id: crypto.randomUUID(),
      role,
      content,
      time: nowTime(),
      streaming: false,
      ...extra
    })
  }

  const replaceLastPendingUserMessage = (content) => {
    const pending = [...messages.value].reverse().find((item) => item.role === 'user' && item.pending)
    if (pending) {
      pending.content = content
      pending.pending = false
      return
    }
    addMessage('user', content)
  }

  const appendAssistantStream = (chunk) => {
    if (!chunk) return
    const lastMsg = messages.value[messages.value.length - 1]
    if (lastMsg && lastMsg.role === 'assistant' && lastMsg.streaming) {
      lastMsg.content += chunk
    } else {
      addMessage('assistant', chunk, { streaming: true })
    }
  }

  const finishAssistantStream = () => {
    const lastMsg = messages.value[messages.value.length - 1]
    if (lastMsg && lastMsg.role === 'assistant') {
      lastMsg.streaming = false
    }
  }

  const addCorrection = (correctionData) => {
    feedbackStatus.value = ''
    corrections.value.unshift({
      id: crypto.randomUUID(),
      type: correctionData.category ?? 'grammar',
      original_text: correctionData.original_text ?? correctionData.original ?? '',
      suggestion: correctionData.suggestion ?? correctionData.corrected_text ?? '',
      feedback: correctionData.feedback ?? correctionData.reason ?? '',
      scoreImpact: correctionData.scoreImpact ?? '-',
      createdAt: nowTime()
    })
  }

  const updateScores = (nextScores = {}) => {
    scores.value = { ...scores.value, ...nextScores }
  }

  const setFeedbackStatus = (value) => {
    feedbackStatus.value = value
  }

  const setTranscriptDraft = (value) => {
    transcriptDraft.value = value
  }

  const setPracticePrompt = (value) => {
    practicePrompt.value = value
  }

  const setLatestSummary = (value) => {
    latestSummary.value = value
  }

  const setHistorySessions = (value) => {
    historySessions.value = Array.isArray(value) ? value : []
  }

  const clearPracticeState = () => {
    currentSessionId.value = ''
    messages.value = []
    corrections.value = []
    transcriptDraft.value = ''
    feedbackStatus.value = ''
    pronunciationNotes.value = []
    scores.value = { ...emptyScores }
    practicePrompt.value = ''
    sessionStartedAt.value = null
  }

  return {
    scenarios,
    currentUserId,
    currentSessionId,
    currentScenarioId,
    practicePrompt,
    latestSummary,
    historySessions,
    currentScenario,
    sessionStartedAt,
    sessionMinutes,
    messages,
    corrections,
    pronunciationNotes,
    scores,
    overallScore,
    transcriptDraft,
    feedbackStatus,
    selectScenario,
    resetSession,
    ensureSession,
    addMessage,
    replaceLastPendingUserMessage,
    appendAssistantStream,
    finishAssistantStream,
    addCorrection,
    updateScores,
    setFeedbackStatus,
    setTranscriptDraft,
    setPracticePrompt,
    setLatestSummary,
    setHistorySessions,
    clearPracticeState
  }
})
