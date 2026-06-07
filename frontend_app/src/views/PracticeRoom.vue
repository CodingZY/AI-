<template>
  <div class="practice-view">
    <section class="room-header">
      <div>
        <p class="eyebrow">实时练习</p>
        <h1>{{ chatStore.currentScenario.title }} · {{ chatStore.currentScenario.subtitle }}</h1>
        <span>{{ chatStore.currentScenario.target }}</span>
      </div>

      <div class="header-actions">
        <div class="connection-pill" :class="wsStatus">
          <span class="dot"></span>
          <strong>{{ connectionText }}</strong>
          <small v-if="latency">{{ latency }} ms</small>
        </div>
        <button class="button secondary" type="button" :disabled="isSummarizing" @click="finishAndSummarize">
          <ChartNoAxesColumnIncreasing :size="18" />
          <span>{{ isSummarizing ? '总结中' : '结束并总结' }}</span>
        </button>
      </div>
    </section>

    <section class="practice-layout">
      <div class="conversation-panel panel">
        <div class="message-list" ref="messagesContainer">
          <article
            v-for="message in visibleMessages"
            :key="message.id"
            class="message-row"
            :class="message.role"
          >
            <div class="avatar">
              <component :is="message.role === 'user' ? UserRound : Bot" :size="18" />
            </div>
            <div class="message-bubble">
              <p>{{ message.content }}</p>
              <span>{{ message.time }}</span>
            </div>
          </article>
        </div>

        <div class="draft-bar" v-if="chatStore.transcriptDraft">
          <Languages :size="17" />
          <span>{{ chatStore.transcriptDraft }}</span>
        </div>

        <div class="control-panel">
          <AudioVisualizer :bars="waveform" :active="isRecording" />

          <div class="control-row">
            <button
              class="record-button"
              :class="{ active: isRecording }"
              :disabled="!isConnected"
              type="button"
              title="按住说话"
              @mousedown="startSpeaking"
              @mouseup="stopSpeaking"
              @mouseleave="stopSpeaking"
              @touchstart.prevent="startSpeaking"
              @touchend.prevent="stopSpeaking"
            >
              <Mic v-if="!isRecording" :size="26" />
              <Square v-else :size="24" />
            </button>

            <div class="control-copy">
              <strong>{{ isRecording ? '正在录音，说完后松开' : '按住麦克风开始说话' }}</strong>
              <span>{{ controlHint }}</span>
            </div>

            <button
              class="icon-button"
              type="button"
              title="重新连接"
              @click="reconnect"
            >
              <RefreshCw :size="19" />
            </button>
          </div>

          <p v-if="audioError || wsError || ttsError" class="error-line">
            {{ audioError || wsError || ttsError }}
          </p>
        </div>
      </div>

      <aside class="side-stack">
        <ErrorCorrection :corrections="chatStore.corrections" :feedback-status="chatStore.feedbackStatus" />

        <section class="panel pronunciation-panel">
          <div class="panel-heading">
            <div>
              <p class="eyebrow">发音评测</p>
              <h2>本轮指标</h2>
            </div>
            <Volume2 :size="22" />
          </div>

          <div class="score-list">
            <div v-for="item in scoreItems" :key="item.key" class="score-row">
              <span>{{ item.label }}</span>
              <div class="score-track">
                <i :style="{ width: `${item.value}%` }"></i>
              </div>
              <strong>{{ item.value }}</strong>
            </div>
          </div>

          <div class="note-list">
            <article v-for="note in chatStore.pronunciationNotes" :key="note.label">
              <span>{{ note.label }}</span>
              <p>{{ note.value }}</p>
            </article>
          </div>
        </section>
      </aside>
    </section>
  </div>

  <div v-if="retryPrompt" class="retry-toast" role="alert">
    {{ retryPrompt }}
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  Bot,
  ChartNoAxesColumnIncreasing,
  Languages,
  Mic,
  RefreshCw,
  Square,
  UserRound,
  Volume2
} from 'lucide-vue-next'
import AudioVisualizer from '@/components/AudioVisualizer.vue'
import ErrorCorrection from '@/components/ErrorCorrection.vue'
import { useAudioRecord } from '@/hooks/useAudioRecord'
import { useWebSocket } from '@/hooks/useWebSocket'
import { useChatStore } from '@/stores/chatStore'

const chatStore = useChatStore()
const router = useRouter()
const messagesContainer = ref(null)
const audioQueue = []
const apiBaseUrl = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000'
const MAX_RECORDING_SECONDS = 60
let isPlaying = false
let playbackAudioContext = null
let activeAudioSource = null
let activeHtmlAudio = null
let currentAudioFormat = {
  format: 'pcm_s16le',
  sampleRate: 16000,
  channels: 1
}
let isReceivingTtsAudio = false
let ttsAudioChunks = []
let recordingLimitTimer = null
let retryPromptTimer = null

const wsBaseUrl = import.meta.env.VITE_WS_BASE_URL ?? 'ws://127.0.0.1:8000'

const visibleMessages = computed(() => chatStore.messages.filter((item) => item.role !== 'system'))

const scoreItems = computed(() => [
  { key: 'pronunciation', label: '发音准确', value: chatStore.scores.pronunciation },
  { key: 'fluency', label: '流利程度', value: chatStore.scores.fluency },
  { key: 'grammar', label: '语法表达', value: chatStore.scores.grammar },
  { key: 'vocabulary', label: '词汇表达', value: chatStore.scores.vocabulary }
])

const isSummarizing = ref(false)
const ttsError = ref('')
const retryPrompt = ref('')

const scrollToBottom = async () => {
  await nextTick()
  if (messagesContainer.value) {
    messagesContainer.value.scrollTop = messagesContainer.value.scrollHeight
  }
}

const playNextAudio = async () => {
  if (audioQueue.length === 0 || isPlaying) return
  isPlaying = true

  const item = audioQueue.shift()
  const cleanup = () => {
    isPlaying = false
    playNextAudio()
  }

  try {
    if (item.format === 'pcm_s16le') {
      await playPcm16(item.arrayBuffer, item)
    } else {
      await playEncodedAudio(item.arrayBuffer, item.mimeType ?? 'audio/mpeg')
    }
    cleanup()
  } catch {
    cleanup()
  }
}

const stopAudioPlayback = async () => {
  audioQueue.length = 0
  ttsAudioChunks = []
  isReceivingTtsAudio = false
  if (activeAudioSource) {
    try {
      activeAudioSource.stop()
    } catch {
      // Source may already have ended.
    }
    activeAudioSource.disconnect()
    activeAudioSource = null
  }
  if (activeHtmlAudio) {
    activeHtmlAudio.pause()
    activeHtmlAudio.src = ''
    activeHtmlAudio = null
  }
  isPlaying = false
  if (playbackAudioContext && playbackAudioContext.state === 'running') {
    await playbackAudioContext.suspend()
  }
}

const enqueueBufferedTtsAudio = () => {
  if (ttsAudioChunks.length === 0) return
  audioQueue.push({
    arrayBuffer: mergeArrayBuffers(ttsAudioChunks),
    ...currentAudioFormat
  })
  ttsAudioChunks = []
  playNextAudio()
}

const mergeArrayBuffers = (chunks) => {
  const totalBytes = chunks.reduce((sum, chunk) => sum + chunk.byteLength, 0)
  const merged = new Uint8Array(totalBytes)
  let offset = 0

  chunks.forEach((chunk) => {
    const bytes = new Uint8Array(chunk)
    merged.set(bytes, offset)
    offset += bytes.byteLength
  })

  return merged.buffer
}

const getPlaybackAudioContext = async () => {
  if (!playbackAudioContext || playbackAudioContext.state === 'closed') {
    playbackAudioContext = new (window.AudioContext || window.webkitAudioContext)()
  }
  if (playbackAudioContext.state === 'suspended') {
    await playbackAudioContext.resume()
  }
  return playbackAudioContext
}

const playPcm16 = async (arrayBuffer, format) => {
  const audioContext = await getPlaybackAudioContext()
  const channels = format.channels ?? 1
  const sampleRate = format.sampleRate ?? 16000
  const samples = new Int16Array(arrayBuffer)
  const frameCount = Math.floor(samples.length / channels)
  const audioBuffer = audioContext.createBuffer(channels, frameCount, sampleRate)

  for (let channel = 0; channel < channels; channel += 1) {
    const channelData = audioBuffer.getChannelData(channel)
    for (let index = 0; index < frameCount; index += 1) {
      channelData[index] = samples[index * channels + channel] / 32768
    }
  }

  await new Promise((resolve, reject) => {
    const source = audioContext.createBufferSource()
    activeAudioSource = source
    source.buffer = audioBuffer
    source.connect(audioContext.destination)
    source.onended = () => {
      if (activeAudioSource === source) activeAudioSource = null
      resolve()
    }
    try {
      source.start()
    } catch (err) {
      reject(err)
    }
  })
}

const playEncodedAudio = async (arrayBuffer, mimeType) => {
  const blob = new Blob([arrayBuffer], { type: mimeType })
  const url = URL.createObjectURL(blob)
  const audio = new Audio(url)
  activeHtmlAudio = audio

  await new Promise((resolve, reject) => {
    const cleanup = () => URL.revokeObjectURL(url)
    audio.onended = () => {
      if (activeHtmlAudio === audio) activeHtmlAudio = null
      cleanup()
      resolve()
    }
    audio.onerror = () => {
      if (activeHtmlAudio === audio) activeHtmlAudio = null
      cleanup()
      reject(new Error('Audio playback failed'))
    }
    audio.play().catch((err) => {
      cleanup()
      reject(err)
    })
  })
}

const handleTextMessage = (data) => {
  let payload
  try {
    payload = JSON.parse(data)
  } catch {
    chatStore.appendAssistantStream(data)
    scrollToBottom()
    return
  }

  if (payload.type === 'asr_temp') {
    chatStore.setTranscriptDraft(payload.text ?? '')
    return
  }

  if (payload.type === 'asr_final') {
    chatStore.setTranscriptDraft('')
    chatStore.replaceLastPendingUserMessage(payload.text ?? '已完成语音输入')
    scrollToBottom()
    return
  }

  if (payload.type === 'asr_empty') {
    chatStore.setTranscriptDraft('')
    chatStore.replaceLastPendingUserMessage(payload.message ?? '没有识别到有效语音，请重新说一遍。')
    showRetryPrompt(payload.message ?? '没有识别到有效语音，请重新说一遍。')
    scrollToBottom()
    return
  }

  if (payload.type === 'asr_timeout') {
    chatStore.setTranscriptDraft('')
    chatStore.replaceLastPendingUserMessage(payload.message ?? '没听清，请重试。')
    showRetryPrompt(payload.message ?? '没听清，请重试。')
    scrollToBottom()
    return
  }

  if (payload.type === 'llm_text_chunk') {
    chatStore.appendAssistantStream(payload.text ?? '')
    scrollToBottom()
    return
  }

  if (payload.type === 'llm_done') {
    chatStore.finishAssistantStream()
    return
  }

  if (payload.type === 'tts_audio_start') {
    currentAudioFormat = {
      format: payload.format ?? 'pcm_s16le',
      sampleRate: payload.sample_rate ?? 16000,
      channels: payload.channels ?? 1,
      mimeType: payload.mime_type
    }
    ttsAudioChunks = []
    isReceivingTtsAudio = true
    return
  }

  if (payload.type === 'tts_audio_end') {
    isReceivingTtsAudio = false
    enqueueBufferedTtsAudio()
    return
  }

  if (payload.type === 'tts_error') {
    ttsError.value = payload.message ?? '语音合成失败，请检查讯飞 TTS 音色配置。'
    ttsAudioChunks = []
    isReceivingTtsAudio = false
    return
  }

  if (payload.type === 'assistant_text') {
    chatStore.finishAssistantStream()
    chatStore.addMessage('assistant', payload.text ?? '')
    scrollToBottom()
    return
  }

  if (payload.type === 'correction') {
    chatStore.addCorrection(payload)
    return
  }

  if (payload.type === 'correction_perfect') {
    chatStore.setFeedbackStatus('Perfect')
    return
  }

  if (payload.type === 'pronunciation_score' || payload.type === 'scores') {
    chatStore.updateScores(payload.scores ?? payload)
  }
}

const {
  status: wsStatus,
  error: wsError,
  latency,
  isConnected,
  connect,
  disconnect,
  sendJson,
  sendBinary
} = useWebSocket(
  () => `${wsBaseUrl}/ws/practice/${chatStore.currentSessionId}`,
  {
    onOpen: () => {
      sendJson({
        action: 'start_session',
        scenario: chatStore.currentScenario.id,
        prompt: chatStore.practicePrompt || chatStore.currentScenario.prompt
      })
    },
    onMessage: (event) => {
      if (event.data instanceof ArrayBuffer) {
        if (isReceivingTtsAudio) {
          ttsAudioChunks.push(event.data)
        } else {
          audioQueue.push({
            arrayBuffer: event.data,
            ...currentAudioFormat
          })
          playNextAudio()
        }
      } else if (typeof event.data === 'string') {
        handleTextMessage(event.data)
      }
    }
  }
)

const { isRecording, error: audioError, waveform, start, stop } = useAudioRecord((pcmBuffer) => {
  sendBinary(pcmBuffer)
})

const connectionText = computed(() => {
  const map = {
    idle: '未连接',
    connecting: '连接中',
    connected: '已连接',
    reconnecting: '重连中',
    error: '连接异常',
    closed: '已关闭'
  }
  return map[wsStatus.value] ?? '未知状态'
})

const controlHint = computed(() => {
  if (!isConnected.value) return '请先确认后端服务运行在 127.0.0.1:8000'
  if (isRecording.value) return '音频会以 16k PCM 分片流式发送'
  return '主轨对话和副轨纠错会分别展示'
})

const startSpeaking = async () => {
  if (!isConnected.value || isRecording.value) return
  ttsError.value = ''
  await stopAudioPlayback()
  await getPlaybackAudioContext()
  const ok = await start()
  if (!ok) return

  chatStore.setTranscriptDraft('')
  sendJson({ action: 'start_speaking' })
  recordingLimitTimer = window.setTimeout(stopSpeaking, MAX_RECORDING_SECONDS * 1000)
}

const stopSpeaking = () => {
  if (!isRecording.value) return
  if (recordingLimitTimer) window.clearTimeout(recordingLimitTimer)
  recordingLimitTimer = null
  stop()
  sendJson({ action: 'stop_speaking' })
  chatStore.addMessage('user', '正在识别语音...', { pending: true })
  scrollToBottom()
}

const showRetryPrompt = (message) => {
  retryPrompt.value = message || '没听清，请重试。'
  if (retryPromptTimer) window.clearTimeout(retryPromptTimer)
  retryPromptTimer = window.setTimeout(() => {
    retryPrompt.value = ''
    retryPromptTimer = null
  }, 2600)
}

const reconnect = () => {
  disconnect()
  window.setTimeout(connect, 100)
}

const finishAndSummarize = async () => {
  if (!chatStore.currentSessionId || isSummarizing.value) return
  isSummarizing.value = true
  if (recordingLimitTimer) window.clearTimeout(recordingLimitTimer)
  recordingLimitTimer = null
  stop()
  disconnect()

  try {
    const response = await fetch(`${apiBaseUrl}/api/sessions/${chatStore.currentSessionId}/summary`, {
      method: 'POST'
    })
    if (response.ok) {
      const payload = await response.json()
      chatStore.setLatestSummary(payload.summary)
    }
  } finally {
    chatStore.clearPracticeState()
    isSummarizing.value = false
    router.push('/summary')
  }
}

onMounted(() => {
  if (!chatStore.currentSessionId) {
    router.replace('/')
    return
  }
  connect()
  scrollToBottom()
})

onUnmounted(() => {
  if (recordingLimitTimer) window.clearTimeout(recordingLimitTimer)
  if (retryPromptTimer) window.clearTimeout(retryPromptTimer)
  stop()
  disconnect()
  stopAudioPlayback()
  if (playbackAudioContext && playbackAudioContext.state !== 'closed') {
    playbackAudioContext.close().catch(() => {})
  }
  playbackAudioContext = null
})
</script>

<style scoped>
.practice-view {
  display: grid;
  gap: 18px;
  min-height: calc(100vh - 106px);
}

.room-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 18px;
}

.eyebrow {
  margin: 0 0 5px;
  color: var(--accent);
  font-size: 0.76rem;
  font-weight: 850;
}

.room-header h1 {
  margin: 0;
  font-size: clamp(1.55rem, 2.7vw, 2.25rem);
  letter-spacing: 0;
}

.room-header span {
  display: block;
  margin-top: 7px;
  color: var(--muted);
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.connection-pill {
  display: inline-flex;
  align-items: center;
  min-height: 42px;
  gap: 8px;
  padding: 0 12px;
  color: var(--muted);
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 8px;
  font-size: 0.86rem;
}

.connection-pill small {
  color: var(--muted);
}

.connection-pill .dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: #9aa7b7;
}

.connection-pill.connected {
  color: var(--green);
  border-color: #9fd8bf;
}

.connection-pill.connected .dot {
  background: var(--green);
}

.connection-pill.error,
.connection-pill.reconnecting {
  color: var(--red);
  border-color: #efb1b1;
}

.connection-pill.error .dot,
.connection-pill.reconnecting .dot {
  background: var(--red);
}

.practice-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(340px, 420px);
  gap: 18px;
  min-height: 0;
}

.conversation-panel {
  display: grid;
  grid-template-rows: minmax(360px, 1fr) auto auto;
  min-height: 0;
  overflow: hidden;
}

.message-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-height: 0;
  padding: 20px;
  overflow-y: auto;
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.82), rgba(247, 250, 252, 0.94)),
    var(--surface-soft);
}

.message-row {
  display: grid;
  grid-template-columns: 38px minmax(0, 1fr);
  gap: 10px;
  max-width: 78%;
}

.message-row.user {
  align-self: flex-end;
  grid-template-columns: minmax(0, 1fr) 38px;
}

.message-row.user .avatar {
  grid-column: 2;
  grid-row: 1;
  color: #ffffff;
  background: var(--primary);
}

.message-row.user .message-bubble {
  grid-column: 1;
  grid-row: 1;
  color: #ffffff;
  background: var(--primary);
}

.avatar {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  color: var(--primary);
  background: #e3f2f5;
  border-radius: 8px;
}

.message-bubble {
  min-width: 0;
  padding: 12px 14px;
  background: #ffffff;
  border: 1px solid var(--line);
  border-radius: 8px;
  box-shadow: 0 8px 18px rgba(23, 44, 70, 0.06);
}

.message-bubble p {
  margin: 0;
  overflow-wrap: anywhere;
  line-height: 1.62;
}

.message-bubble span {
  display: block;
  margin-top: 8px;
  color: inherit;
  font-size: 0.72rem;
  opacity: 0.68;
}

.draft-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 18px;
  color: var(--primary-strong);
  background: #e7f2f5;
  border-top: 1px solid var(--line);
}

.draft-bar span {
  overflow-wrap: anywhere;
}

.control-panel {
  padding: 14px 18px 18px;
  background: #ffffff;
  border-top: 1px solid var(--line);
}

.control-row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 14px;
}

.record-button {
  display: grid;
  place-items: center;
  width: 68px;
  height: 68px;
  color: #ffffff;
  background: var(--primary);
  border-radius: 50%;
  cursor: pointer;
  box-shadow: 0 14px 24px rgba(23, 107, 135, 0.28);
}

.record-button.active {
  background: var(--red);
}

.record-button:disabled {
  background: #aeb8c5;
  cursor: not-allowed;
  box-shadow: none;
}

.control-copy {
  display: grid;
  gap: 4px;
  min-width: 0;
}

.control-copy strong {
  overflow-wrap: anywhere;
}

.control-copy span {
  color: var(--muted);
  line-height: 1.45;
}

.error-line {
  margin: 10px 0 0;
  color: var(--red);
  font-weight: 700;
}

.retry-toast {
  position: fixed;
  left: 50%;
  bottom: 28px;
  z-index: 40;
  max-width: min(420px, calc(100vw - 32px));
  padding: 12px 16px;
  color: #fff;
  font-size: 0.95rem;
  font-weight: 850;
  text-align: center;
  background: rgba(17, 24, 39, 0.92);
  border-radius: 8px;
  box-shadow: 0 16px 36px rgba(15, 23, 42, 0.24);
  transform: translateX(-50%);
}

.side-stack {
  display: grid;
  grid-template-rows: minmax(320px, 1fr) auto;
  gap: 18px;
  min-height: 0;
}

.pronunciation-panel {
  padding: 18px;
}

.panel-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.panel-heading h2 {
  margin: 0;
  font-size: 1.08rem;
}

.score-list {
  display: grid;
  gap: 12px;
}

.score-row {
  display: grid;
  grid-template-columns: 76px minmax(0, 1fr) 36px;
  align-items: center;
  gap: 10px;
}

.score-row span {
  color: var(--muted);
  font-size: 0.82rem;
  font-weight: 850;
}

.score-row strong {
  text-align: right;
}

.score-track {
  height: 9px;
  overflow: hidden;
  background: #e4ebf3;
  border-radius: 999px;
}

.score-track i {
  display: block;
  height: 100%;
  background: linear-gradient(90deg, var(--primary), var(--accent));
  border-radius: inherit;
}

.note-list {
  display: grid;
  gap: 10px;
  margin-top: 14px;
}

.note-list article {
  padding: 12px;
  background: var(--surface-soft);
  border: 1px solid var(--line);
  border-radius: 8px;
}

.note-list span {
  font-weight: 850;
}

.note-list p {
  margin: 5px 0 0;
  color: var(--muted);
  line-height: 1.5;
}

@media (max-width: 1080px) {
  .practice-layout {
    grid-template-columns: 1fr;
  }

  .side-stack {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 720px) {
  .room-header,
  .header-actions {
    align-items: stretch;
    flex-direction: column;
  }

  .message-row,
  .message-row.user {
    max-width: 100%;
  }

  .control-row {
    grid-template-columns: auto minmax(0, 1fr);
  }

  .control-row .icon-button {
    grid-column: 1 / -1;
    width: 100%;
  }
}
</style>
