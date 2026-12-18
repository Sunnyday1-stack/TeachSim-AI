import { request } from './client'

/** 语音转文字（S5）：上传一段录音 → 返回识别文字。
 *  走后端本地 faster-whisper，不依赖 Chrome 那套要连 Google 的 Web Speech API */
export function transcribeAudio(audio: Blob): Promise<{ text: string }> {
  const form = new FormData()
  // 文件名必须带音频扩展名：后端按扩展名白名单校验
  form.append('file', audio, 'speech.webm')
  return request<{ text: string }>('/asr/transcribe', {
    method: 'POST',
    body: form,
  })
}
