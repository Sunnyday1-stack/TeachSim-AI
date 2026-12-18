/**
 * S5 语音输入：浏览器 MediaRecorder 录音 + 后端本地 Whisper 转写
 *
 * 为什么不用 Web Speech API：Chrome 会把录音上传到 Google 服务器，
 * 国内网络不可达（报 network 错误）——改成浏览器只负责录音，
 * 音频 blob 上传 /api/asr/transcribe 由后端本地模型转写，免费、可离线
 *
 * 交互约定与之前一致：
 * - 识别结果只填进输入框，不自动发送——发言权始终在老师手里
 * - 麦克风不支持/拒绝授权/没听清 → 置 error 文案，课堂页弹警告，绝不崩溃
 * - 打字输入永远可用兜底
 */
import { onUnmounted, ref } from 'vue'

import { ApiError } from '@/api/client'
import { transcribeAudio } from '@/api/asr'

export function useSpeech() {
  const supported = ref(false) // 当前浏览器是否支持录音（Chrome / Edge / Firefox 都行）
  const listening = ref(false) // 正在录音
  const transcribing = ref(false) // 录音结束、后端正在转写
  const duration = ref(0) // 本次录音已持续秒数（界面显示计时）
  const interim = ref('') // 录音阶段没有实时文字，保留字段兼容旧接口
  const lastText = ref('') // 最近一次转写成功的文字
  const lastConfidence = ref<number | null>(null) // 本地 Whisper 不返回置信度，恒为 null
  const error = ref('') // 最近一次错误的中文提示（空串 = 无错误）

  supported.value =
    typeof navigator !== 'undefined' &&
    !!navigator.mediaDevices?.getUserMedia &&
    typeof MediaRecorder !== 'undefined'

  let recorder: MediaRecorder | null = null
  let stream: MediaStream | null = null
  let chunks: Blob[] = []
  let timer: number | null = null
  let disposed = false

  function clearTimer(): void {
    if (timer !== null) {
      window.clearInterval(timer)
      timer = null
    }
  }

  function cleanup(): void {
    clearTimer()
    // 关掉麦克风轨道（浏览器地址栏的录音红点会消失）
    stream?.getTracks().forEach((t) => t.stop())
    stream = null
    recorder = null
    chunks = []
  }

  async function start(): Promise<void> {
    if (!supported.value || listening.value || transcribing.value) return
    error.value = '' // 复位错误，保证同一条错误重复出现时 watch 也能再次触发
    lastText.value = ''
    lastConfidence.value = null
    interim.value = ''

    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch (e) {
      const name = (e as DOMException)?.name
      if (name === 'NotAllowedError') {
        error.value = '麦克风权限被拒绝，请在地址栏允许麦克风后重试'
      } else if (name === 'NotFoundError') {
        error.value = '没有检测到麦克风设备，请改用打字输入'
      } else {
        error.value = '无法打开麦克风，请改用打字输入'
      }
      return
    }

    try {
      const mime = MediaRecorder.isTypeSupported('audio/webm') ? 'audio/webm' : ''
      recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream)
      chunks = []
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunks.push(e.data)
      }
      recorder.onstop = async () => {
        listening.value = false
        const mimeType = recorder?.mimeType || 'audio/webm'
        const blob = new Blob(chunks, { type: mimeType })
        cleanup()
        if (disposed) return // 组件已卸载：不再发请求、不再改状态

        if (blob.size === 0) {
          error.value = '没有录到声音，请再试一次'
          return
        }
        transcribing.value = true
        try {
          const { text } = await transcribeAudio(blob)
          if (text.trim()) {
            lastText.value = text.trim()
            lastConfidence.value = null
          } else {
            error.value = '没听清你说的话，请靠近麦克风再试一次'
          }
        } catch (e) {
          error.value = e instanceof ApiError ? e.message : '语音识别服务异常，请改用打字输入'
        } finally {
          transcribing.value = false
        }
      }
      duration.value = 0
      timer = window.setInterval(() => {
        duration.value += 1
      }, 1000)
      recorder.start()
      listening.value = true
    } catch {
      cleanup()
      listening.value = false
      error.value = '无法开始录音，请改用打字输入'
    }
  }

  function stop(): void {
    if (recorder && recorder.state !== 'inactive') recorder.stop()
  }

  // 组件卸载时直接停掉录音并释放麦克风，防止识别会话/设备泄漏
  onUnmounted(() => {
    disposed = true
    if (recorder && recorder.state !== 'inactive') recorder.stop()
    cleanup()
  })

  return {
    supported,
    listening,
    transcribing,
    duration,
    interim,
    lastText,
    lastConfidence,
    error,
    start,
    stop,
  }
}
