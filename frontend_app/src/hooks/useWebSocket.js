import { computed, ref } from 'vue'

export function useWebSocket(urlFactory, options = {}) {
  const ws = ref(null)
  const status = ref('idle')
  const error = ref('')
  const reconnectAttempts = ref(0)
  const latency = ref(null)

  let heartbeatTimer = null
  let reconnectTimer = null
  let manuallyClosed = false
  let pingStartedAt = 0

  const isConnected = computed(() => status.value === 'connected')
  const url = () => (typeof urlFactory === 'function' ? urlFactory() : urlFactory)

  const clearTimers = () => {
    if (heartbeatTimer) window.clearInterval(heartbeatTimer)
    if (reconnectTimer) window.clearTimeout(reconnectTimer)
    heartbeatTimer = null
    reconnectTimer = null
  }

  const sendJson = (payload) => {
    if (!ws.value || ws.value.readyState !== WebSocket.OPEN) return false
    ws.value.send(JSON.stringify(payload))
    return true
  }

  const sendBinary = (payload) => {
    if (!ws.value || ws.value.readyState !== WebSocket.OPEN) return false
    ws.value.send(payload)
    return true
  }

  const connect = () => {
    clearTimers()
    manuallyClosed = false
    error.value = ''
    status.value = 'connecting'

    try {
      ws.value = new WebSocket(url())
      ws.value.binaryType = 'arraybuffer'
    } catch (err) {
      status.value = 'error'
      error.value = err.message
      return
    }

    ws.value.onopen = () => {
      status.value = 'connected'
      reconnectAttempts.value = 0
      options.onOpen?.()
      heartbeatTimer = window.setInterval(() => {
        pingStartedAt = performance.now()
        sendJson({ action: 'ping', timestamp: Date.now() })
      }, 15000)
    }

    ws.value.onmessage = (event) => {
      if (typeof event.data === 'string') {
        try {
          const payload = JSON.parse(event.data)
          if (payload.type === 'pong' && pingStartedAt) {
            latency.value = Math.round(performance.now() - pingStartedAt)
          }
        } catch {
          // Non-JSON text is passed through to the caller.
        }
      }
      options.onMessage?.(event)
    }

    ws.value.onerror = () => {
      error.value = 'WebSocket 连接异常'
      status.value = 'error'
      options.onError?.()
    }

    ws.value.onclose = () => {
      clearTimers()
      ws.value = null
      if (manuallyClosed) {
        status.value = 'closed'
        return
      }

      status.value = 'reconnecting'
      reconnectAttempts.value += 1
      const delay = Math.min(1000 * reconnectAttempts.value, 5000)
      reconnectTimer = window.setTimeout(connect, delay)
    }
  }

  const disconnect = () => {
    manuallyClosed = true
    clearTimers()
    if (ws.value) {
      ws.value.close()
    }
    ws.value = null
    status.value = 'closed'
  }

  return {
    ws,
    status,
    error,
    latency,
    reconnectAttempts,
    isConnected,
    connect,
    disconnect,
    sendJson,
    sendBinary
  }
}
