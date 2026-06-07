import { onUnmounted, ref } from 'vue'

export function useAudioRecord(onAudioData) {
  const isRecording = ref(false)
  const error = ref('')
  const level = ref(0)
  const waveform = ref(Array.from({ length: 32 }, () => 0.12))

  let audioContext = null
  let mediaStream = null
  let source = null
  let processor = null
  let analyser = null
  let animationFrame = null

  const encodePCM = (samples) => {
    const buffer = new ArrayBuffer(samples.length * 2)
    const view = new DataView(buffer)
    let offset = 0

    for (let index = 0; index < samples.length; index += 1, offset += 2) {
      const sample = Math.max(-1, Math.min(1, samples[index]))
      view.setInt16(offset, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true)
    }

    return buffer
  }

  const updateMeter = () => {
    if (!analyser || !isRecording.value) return
    const bins = new Uint8Array(analyser.frequencyBinCount)
    analyser.getByteFrequencyData(bins)

    const bucketSize = Math.max(1, Math.floor(bins.length / 32))
    const bars = Array.from({ length: 32 }, (_, index) => {
      const start = index * bucketSize
      const slice = bins.slice(start, start + bucketSize)
      const average = slice.reduce((sum, value) => sum + value, 0) / slice.length
      return Math.max(0.08, Math.min(1, average / 180))
    })

    waveform.value = bars
    level.value = bars.reduce((sum, value) => sum + value, 0) / bars.length
    animationFrame = window.requestAnimationFrame(updateMeter)
  }

  const start = async () => {
    if (isRecording.value) return true
    error.value = ''

    if (!navigator.mediaDevices?.getUserMedia) {
      error.value = '当前浏览器不支持麦克风录音'
      return false
    }

    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true
        }
      })

      audioContext = new (window.AudioContext || window.webkitAudioContext)({
        sampleRate: 16000
      })
      source = audioContext.createMediaStreamSource(mediaStream)
      analyser = audioContext.createAnalyser()
      analyser.fftSize = 256
      processor = audioContext.createScriptProcessor(4096, 1, 1)
      const silentGain = audioContext.createGain()
      silentGain.gain.value = 0

      source.connect(analyser)
      source.connect(processor)
      processor.connect(silentGain)
      silentGain.connect(audioContext.destination)

      processor.onaudioprocess = (event) => {
        if (!isRecording.value) return
        const samples = event.inputBuffer.getChannelData(0)
        onAudioData?.(encodePCM(samples))
      }

      isRecording.value = true
      updateMeter()
      return true
    } catch (err) {
      error.value = err?.message || '无法获取麦克风权限'
      stop()
      return false
    }
  }

  const stop = () => {
    isRecording.value = false
    if (animationFrame) window.cancelAnimationFrame(animationFrame)
    animationFrame = null

    if (processor) processor.disconnect()
    if (source) source.disconnect()
    if (mediaStream) mediaStream.getTracks().forEach((track) => track.stop())
    if (audioContext && audioContext.state !== 'closed') audioContext.close()

    processor = null
    source = null
    analyser = null
    mediaStream = null
    audioContext = null
    level.value = 0
    waveform.value = Array.from({ length: 32 }, () => 0.12)
  }

  onUnmounted(stop)

  return { isRecording, error, level, waveform, start, stop }
}
