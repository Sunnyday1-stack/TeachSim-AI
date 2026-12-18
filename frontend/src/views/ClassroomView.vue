<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'

import { fetchCourse } from '@/api/courses'
import {
  endSession,
  fetchEvents,
  fetchSession,
  startSession,
  togglePause,
  updateSlide,
} from '@/api/sessions'
import { sendUtterance } from '@/api/teacher'
import { ApiError } from '@/api/client'
import { useSpeech } from '@/composables/useSpeech'
import BoardCanvas from '@/components/BoardCanvas.vue'
import type { ClassroomEvent, Course, LessonSession, UtteranceResult } from '@/types/api'
import {
  EVENT_TYPE_LABELS,
  SESSION_STATUS_LABELS,
  SESSION_STATUS_TAG,
  TRIGGER_LABELS,
  formatTime,
} from '@/utils/format'

// 课堂页（核心）：教师发言输入 → 调度器 → 学生回应气泡 + 事件时间线
// 状态控制：开始/暂停/结束按钮随 session.status 显隐（合法性后端状态机兜底）
const route = useRoute()
const router = useRouter()
const sessionId = Number(route.params.sessionId)

const session = ref<LessonSession | null>(null)
const course = ref<Course | null>(null)
const events = ref<ClassroomEvent[]>([])
const loading = ref(true)

// 最新一次发言的结果 → 学生回应气泡区；时间线是全量历史
const lastResult = ref<UtteranceResult | null>(null)
const text = ref('')
const sending = ref(false)

// ---------- S4 语音输入：浏览器 ASR（Chrome Web Speech API） ----------
// 听写结果填进输入框、老师确认后 Enter 发送——发言权始终在老师手里；
// 麦克风不可用/拒绝授权只提示不崩溃，打字输入兜底（S4 验收标准）
const {
  supported: speechSupported,
  listening: speechListening,
  transcribing: speechTranscribing,
  duration: speechDuration,
  interim: speechInterim,
  lastText: speechFinal,
  lastConfidence: speechConfidence,
  error: speechError,
  start: speechStart,
  stop: speechStop,
} = useSpeech()

/** 录音计时显示：秒 → m:ss */
function formatDuration(sec: number): string {
  const m = Math.floor(sec / 60)
  const s = sec % 60
  return `${m}:${String(s).padStart(2, '0')}`
}

// ---------- 学生语音朗读（浏览器内置 TTS，免费离线，不额外依赖） ----------
const ttsSupported = typeof window !== 'undefined' && 'speechSynthesis' in window
const ttsOn = ref(false)

function speak(text: string): void {
  if (!ttsSupported || !text) return
  window.speechSynthesis.cancel()
  const u = new SpeechSynthesisUtterance(text)
  u.lang = 'zh-CN'
  u.rate = 1
  u.pitch = 1.05
  window.speechSynthesis.speak(u)
}

function toggleTts(): void {
  if (!ttsSupported) return
  ttsOn.value = !ttsOn.value
  if (!ttsOn.value) {
    window.speechSynthesis.cancel()
  } else if (lastResult.value?.student_response?.reply) {
    speak(lastResult.value.student_response.reply)
  }
}

// 开启朗读后，每次新的学生回应自动读出来
watch(lastResult, (res) => {
  if (ttsOn.value && res?.student_response?.reply) speak(res.student_response.reply)
})

/** 学生头像色：按 student_id 稳定取色，同一学生每次同色 */
const AVATAR_COLORS = ['#E8B963', '#7FB4E6', '#6FBF8F', '#E57368', '#C39BD3', '#E39A5C']
function avatarColor(studentId: number): string {
  return AVATAR_COLORS[Math.abs(studentId) % AVATAR_COLORS.length]
}

// 最近一次听写的定稿原文：发送时若输入框内容与它一致就带上识别置信度（打字改过就不带）
const lastVoiceText = ref('')

// 听写定稿 → 追加进输入框（中间结果只做「正在听：…」实时预览，不进 textarea，避免光标跳动）
watch(speechFinal, (final) => {
  if (!final) return
  lastVoiceText.value = final
  text.value = text.value ? `${text.value} ${final}` : final
})

// 语音错误 → 警告弹窗（composable 只管采集，提示留给页面，便于统一风格）
watch(speechError, (msg) => {
  if (msg) ElMessage.warning(msg)
})

function toggleSpeech(): void {
  if (!isOngoing.value) return
  if (speechListening.value) {
    speechStop()
  } else {
    speechStart()
  }
}

const isOngoing = computed(() => session.value?.status === 'ongoing')

// ---------- 幻灯片（S3）：有课件显示图片轮播，无课件降级 S2 步骤卡；←/→ 或按钮翻页 ----------
const slides = computed(() => course.value?.slides ?? [])
const steps = computed(() => course.value?.lesson_steps ?? [])
// 页数上限取较大者没必要：有课件时以课件为准，没课件才用步骤卡兜底
const totalSlides = computed(() => slides.value.length || steps.value.length)
// 防越界：翻页接口存的 current_slide 可能超过当前课件张数（如中途删过课件），钳制到最后一页
const displayIndex = computed(() => Math.min(currentSlide.value, Math.max(totalSlides.value - 1, 0)))
const currentSlide = computed(() => session.value?.current_slide ?? 0)
const canFlip = computed(
  () =>
    totalSlides.value > 0 &&
    (session.value?.status ?? '') in { not_started: 1, ongoing: 1, paused: 1 },
)

/** 舞台下方的说明文字：放在舞台外，保证画布覆盖区＝幻灯片区（笔迹不会画到标题上） */
const stageCaption = computed(() => {
  if (boardMode.value === 'blackboard') return ''
  if (slides.value.length > 0) return slides.value[displayIndex.value]?.title ?? ''
  if (steps.value.length > 0) return `步骤 ${displayIndex.value + 1}`
  return ''
})

function goTo(delta: number): void {
  const target = currentSlide.value + delta
  if (!canFlip.value || target < 0 || target >= totalSlides.value) return
  updateSlide(sessionId, target)
    .then((s) => {
      session.value = s
      // not_started 预览不记事件，无需刷新时间线
      if (s.status === 'ongoing' || s.status === 'paused') return refreshAll()
    })
    .catch((e) => ElMessage.error(e instanceof Error ? e.message : '翻页失败'))
}

function onKeydown(e: KeyboardEvent): void {
  // 正在输入框打字时不响应翻页快捷键
  const tag = (e.target as HTMLElement | null)?.tagName
  if (tag === 'TEXTAREA' || tag === 'INPUT') return
  if (e.key === 'ArrowLeft') goTo(-1)
  if (e.key === 'ArrowRight') goTo(1)
}

// ---------- 全屏（S4 联调反馈）：幻灯片区太小，全屏后 16:9 区域自动铺满 ----------
const deckEl = ref<HTMLElement | null>(null)

async function toggleFullscreen(): Promise<void> {
  if (!deckEl.value) return
  if (document.fullscreenElement) {
    await document.exitFullscreen()
  } else {
    await deckEl.value.requestFullscreen()
  }
}

// ---------- 课堂画笔 / 黑板板书（S4） ----------
// 笔迹只存在浏览器内存里（BoardCanvas 内部按页存），后端还没加板书字段，刷新会丢
const boardMode = ref<'slide' | 'blackboard'>('slide')
const penOn = ref(false)
const eraser = ref(false)
const penColor = ref('#C63D2F')
const penWidth = ref(4)
const boardRef = ref<InstanceType<typeof BoardCanvas> | null>(null)

// 课件是白底：用深色高饱和「批注色」才看得清；黑板是深底：用粉笔浅色
const SLIDE_COLORS = ['#C63D2F', '#A9761F', '#1F6F54', '#2B5C8F', '#1C1A17']
const CHALK_COLORS = ['#F2EFE6', '#E8B963', '#9AD0FF', '#FF9C8A']
const palette = computed(() => (boardMode.value === 'blackboard' ? CHALK_COLORS : SLIDE_COLORS))

/** 舞台内容的 key：换页或切黑板都触发 Transition 动画 */
const stageKey = computed(() =>
  boardMode.value === 'blackboard' ? 'blackboard' : `slide-${displayIndex.value}`,
)

/** 画布分页 key：黑板是同一块（板书不分页），课件按页各存各的批注 */
const pageKey = computed(() =>
  boardMode.value === 'blackboard' ? 'blackboard' : `slide-${displayIndex.value}`,
)

function togglePen(): void {
  penOn.value = !penOn.value
  if (!penOn.value) eraser.value = false
}

function pickColor(c: string): void {
  penColor.value = c
  eraser.value = false
  penOn.value = true // 选颜色等于「我要开始画」
}

// 切模式换默认笔色：黑板默认粉笔白，课件默认批注红
watch(boardMode, (m) => {
  penColor.value = m === 'blackboard' ? '#F2EFE6' : '#C63D2F'
})

// ---------- 语言课堂（S4 前端演示级）：建课时把模式存在 localStorage，这里读出来 ----------
const lessonMode = ref<'normal' | 'language'>('normal')

const inputPlaceholder = computed(() =>
  lessonMode.value === 'language'
    ? '语言课堂：用目标语言说一句话，如 "Could you repeat that, please?"（未开课时不可用）'
    : '以教师身份说一句话，如：同学们，为什么光会沿直线传播？（未开课时不可用）',
)

/** 返回工作台：课堂进行中先确认——会话状态在后端，走了也能从「最近试讲」回来 */
async function leaveClassroom(): Promise<void> {
  const status = session.value?.status
  if (status === 'ongoing' || status === 'paused') {
    const ok = await ElMessageBox.confirm(
      '课堂还在进行中。离开后可以在工作台「最近试讲」里随时回来继续。',
      '离开课堂',
      { type: 'warning', confirmButtonText: '离开', cancelButtonText: '留在课堂' },
    ).catch(() => false)
    if (!ok) return
  }
  router.push({ name: 'workbench' })
}

// trigger 是 Record<string, unknown>（后端 dict 不定形），收口成强类型再给模板用
const triggerInfo = computed(() => {
  const t = (lastResult.value?.trigger ?? {}) as { type?: string; student_name?: string }
  return { type: t.type ?? '', studentName: t.student_name ?? '' }
})

onMounted(async () => {
  window.addEventListener('keydown', onKeydown)
  try {
    session.value = await fetchSession(sessionId)
    course.value = await fetchCourse(session.value.course_id)
    events.value = await fetchEvents(sessionId)
    // 课堂模式是前端演示级：建课时写进 localStorage，这里按课程 id 读
    lessonMode.value =
      localStorage.getItem(`teachsim:mode:${session.value.course_id}`) === 'language'
        ? 'language'
        : 'normal'
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '课堂数据加载失败')
  } finally {
    loading.value = false
  }
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
  if (ttsSupported) window.speechSynthesis.cancel()
})

async function refreshAll(): Promise<void> {
  const [s, evs] = await Promise.all([fetchSession(sessionId), fetchEvents(sessionId)])
  session.value = s
  events.value = evs
}

async function onStart(): Promise<void> {
  try {
    session.value = await startSession(sessionId)
    await refreshAll()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '开始失败')
  }
}

async function onTogglePause(): Promise<void> {
  try {
    session.value = await togglePause(sessionId)
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '操作失败')
  }
}

/** 结束试讲 → reporting → 跳报告页 */
async function onEnd(): Promise<void> {
  try {
    await endSession(sessionId)
    router.push({ name: 'report', params: { sessionId } })
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '结束失败')
  }
}

async function onSend(): Promise<void> {
  const value = text.value.trim()
  if (!value || sending.value || !isOngoing.value) return
  sending.value = true
  try {
    // 语音原句直接发送时带上 ASR 置信度（0-1）；打字改过就不带，转录可信度留证据链
    const confidence = value === lastVoiceText.value ? speechConfidence.value : null
    lastResult.value = await sendUtterance(sessionId, value, confidence)
    text.value = ''
    lastVoiceText.value = ''
    await refreshAll() // 发言后刷新状态 + 时间线（MVP 用手动刷新，不做轮询）
  } catch (e) {
    // 409（状态冲突）/422（内容非法）的中文 detail 已由 client 透传
    ElMessage.error(e instanceof ApiError ? e.message : '发送失败')
  } finally {
    sending.value = false
  }
}

/** 课件是否为 HTML 幻灯片：按后缀分流渲染（img / iframe） */
function isHtmlSlide(path: string): boolean {
  return /\.(html|htm)$/i.test(path)
}

function studentName(actorId: number | null): string {
  if (actorId === null || !course.value) return ''
  const found = course.value.students.find((s) => s.id === actorId)
  return found ? found.name : `学生 ${actorId}`
}

/** 事件副标题：不同事件类型从 content 里取不同字段 */
function describeEvent(e: ClassroomEvent): string {
  const c = e.content as { reply?: string; misconception?: string | null; slide?: number }
  if (e.event_type === 'student_response') {
    const base = c.reply ?? ''
    return c.misconception ? `${base}（暴露误解：${c.misconception}）` : base
  }
  if (e.event_type === 'session_start') return '课堂开始'
  if (e.event_type === 'session_end') return '课堂结束，进入报告生成'
  if (e.event_type === 'slide_change') return `跳转到第 ${c.slide ?? '?'} 页`
  return ''
}

function eventLabel(type: string): string {
  return EVENT_TYPE_LABELS[type] ?? type
}
</script>

<template>
  <div class="page page--room" v-loading="loading">
    <header class="room__head">
      <div>
        <h1 class="room__title">{{ course?.title ?? '课堂' }}</h1>
        <p class="room__meta">
          第 {{ sessionId }} 次试讲 · 幻灯片 {{ session?.current_slide ?? 0 }}
        </p>
      </div>
      <div class="room__controls">
        <!-- 退路：课堂页不再是死胡同（进行中会二次确认） -->
        <el-button text @click="leaveClassroom">← 返回</el-button>
        <el-tag v-if="lessonMode === 'language'" type="warning" effect="plain">语言课堂</el-tag>
        <el-button
          v-if="ttsSupported"
          size="small"
          :type="ttsOn ? 'primary' : ''"
          plain
          @click="toggleTts"
        >
          {{ ttsOn ? '🔊 学生朗读：开' : '🔇 学生朗读：关' }}
        </el-button>
        <el-tag :type="session ? SESSION_STATUS_TAG[session.status] : 'info'">
          {{ session ? SESSION_STATUS_LABELS[session.status] : '加载中' }}
        </el-tag>
        <el-button v-if="session?.status === 'not_started'" type="primary" @click="onStart">
          开始上课
        </el-button>
        <el-button v-if="session?.status === 'ongoing' || session?.status === 'paused'" @click="onTogglePause">
          {{ session?.status === 'ongoing' ? '暂停' : '恢复' }}
        </el-button>
        <el-button
          v-if="session?.status === 'ongoing' || session?.status === 'paused'"
          type="danger"
          plain
          @click="onEnd"
        >
          结束试讲
        </el-button>
      </div>
    </header>

    <div class="room__layout">
      <!-- 左：幻灯片（S2 步骤卡） + 发言输入 -->
      <section class="room__left">
        <div ref="deckEl" class="panel room__deck">
          <!-- 工具条：课件/黑板切换 + 画笔 + 颜色 + 粗细 + 撤销/清空 + 全屏 -->
          <div class="deck-tools">
            <el-button-group>
              <el-button
                size="small"
                :type="boardMode === 'slide' ? 'primary' : ''"
                @click="boardMode = 'slide'"
              >
                课件
              </el-button>
              <el-button
                size="small"
                :type="boardMode === 'blackboard' ? 'primary' : ''"
                @click="boardMode = 'blackboard'"
              >
                黑板
              </el-button>
            </el-button-group>

            <span class="deck-tools__divider" aria-hidden="true" />

            <el-button size="small" :type="penOn ? 'primary' : ''" @click="togglePen">
              ✎ 画笔
            </el-button>
            <el-button
              size="small"
              :type="eraser ? 'primary' : ''"
              :disabled="!penOn"
              @click="eraser = !eraser"
            >
              橡皮
            </el-button>

            <span class="deck-tools__colors">
              <button
                v-for="c in palette"
                :key="c"
                type="button"
                class="deck-tools__swatch"
                :class="{ 'is-active': c === penColor && !eraser }"
                :style="{ background: c }"
                :aria-label="`画笔颜色 ${c}`"
                @click="pickColor(c)"
              />
            </span>

            <el-select v-model="penWidth" size="small" class="deck-tools__width">
              <el-option :value="2" label="细" />
              <el-option :value="4" label="中" />
              <el-option :value="8" label="粗" />
            </el-select>

            <el-button size="small" text @click="boardRef?.undo()">撤销</el-button>
            <el-button size="small" text @click="boardRef?.clear()">清空</el-button>

            <el-button class="room__deck-full" size="small" text @click="toggleFullscreen">
              ⛶ 全屏
            </el-button>
          </div>

          <!-- 舞台：课件 / 步骤卡 / 黑板 三种内容共用，画布盖在最上层。
               锁 16:9：笔迹存的是归一化坐标，比例不变就不会因为换页而漂移 -->
          <div class="deck-stage" :class="{ 'is-blackboard': boardMode === 'blackboard' }">
            <div v-if="totalSlides === 0 && boardMode === 'slide'" class="deck-stage__empty">
              该课程未上传课件，也未配置教学步骤（可切到黑板直接板书）
            </div>
            <Transition v-else name="deck-slide" mode="out-in">
              <div :key="stageKey" class="deck-stage__card">
                <template v-if="boardMode === 'blackboard'">
                  <p class="blackboard__hint">板书模式 · 打开画笔即可在黑板上书写</p>
                </template>
                <template v-else-if="slides.length > 0">
                  <!-- HTML 幻灯片：iframe 渲染；sandbox 只开脚本、不开同源，
                       上传的 HTML 能跑动画但摸不到 /api（防 XSS 摸到教师数据） -->
                  <iframe
                    v-if="isHtmlSlide(slides[displayIndex].image_path)"
                    :src="slides[displayIndex].image_path"
                    :title="slides[displayIndex].title"
                    class="deck-stage__frame"
                    sandbox="allow-scripts"
                  />
                  <img
                    v-else
                    :src="slides[displayIndex].image_path"
                    :alt="slides[displayIndex].title"
                    class="deck-stage__img"
                  />
                </template>
                <template v-else>
                  <span class="deck-stage__index">步骤 {{ displayIndex + 1 }}</span>
                  <p class="deck-stage__text">{{ steps[displayIndex] }}</p>
                </template>
              </div>
            </Transition>

            <!-- 勾圈点画的画布：笔迹按页保存，画笔关闭时不拦截点击 -->
            <BoardCanvas
              ref="boardRef"
              :page-key="pageKey"
              :enabled="penOn"
              :color="penColor"
              :width="penWidth"
              :eraser="eraser"
            />
          </div>

          <!-- 课件标题放在舞台外：画布只覆盖幻灯片本身 -->
          <p v-if="stageCaption" class="deck-caption">{{ stageCaption }}</p>

          <div v-if="totalSlides > 0" class="deck-nav">
            <el-button size="small" :disabled="!canFlip || displayIndex === 0" @click="goTo(-1)">
              ◀ 上一页
            </el-button>
            <span class="deck-nav__page">第 {{ displayIndex + 1 }} / {{ totalSlides }} 页</span>
            <el-button
              size="small"
              :disabled="!canFlip || displayIndex >= totalSlides - 1"
              @click="goTo(1)"
            >
              下一页 ▶
            </el-button>
          </div>
        </div>

        <div class="panel room__input">
          <textarea
            v-model="text"
            class="room__textarea"
            :disabled="!isOngoing"
            rows="3"
            :placeholder="inputPlaceholder"
            @keydown.enter.exact.prevent="onSend"
          />
          <div class="room__input-foot">
            <div class="room__hint-wrap">
              <span class="room__hint">Enter 发送 · Shift+Enter 换行 · ←/→ 翻页 · 画笔可勾圈点画</span>
              <span v-if="speechListening" class="room__listening">
                <i class="room__rec-dot" aria-hidden="true" />
                录音中 {{ formatDuration(speechDuration) }} · 点「停止」后转文字…{{ speechInterim }}
              </span>
              <span v-else-if="speechTranscribing" class="room__listening">⏳ 正在识别语音…</span>
            </div>
            <div class="room__send-row">
              <!-- 不支持录音的浏览器直接隐藏麦克风，界面保持干净 -->
              <el-button
                v-if="speechSupported"
                size="small"
                :type="speechListening ? 'danger' : ''"
                :disabled="!isOngoing || speechTranscribing"
                :loading="speechTranscribing"
                @click="toggleSpeech"
              >
                {{ speechTranscribing ? '识别中…' : speechListening ? '■ 停止' : '🎤 说话' }}
              </el-button>
              <el-button type="primary" size="small" :loading="sending" :disabled="!isOngoing" @click="onSend">
                发言
              </el-button>
            </div>
          </div>
        </div>
      </section>

      <!-- 右：学生回应气泡 + 事件时间线 -->
      <section class="room__right">
        <!-- S5：LLM 生成回应需要几秒，等待时给「学生思考中」反馈，避免以为页面卡死 -->
        <div v-if="sending" class="panel room__response room__thinking">
          <span class="room__thinking-dots" aria-hidden="true"><i /><i /><i /></span>
          学生正在思考中…
        </div>

        <div v-if="lastResult" class="panel room__response">
          <div class="room__response-head">
            <span class="room__trigger">
              触发：{{ TRIGGER_LABELS[triggerInfo.type] ?? '发言' }}
              <template v-if="triggerInfo.studentName">
                · {{ triggerInfo.studentName }}
              </template>
            </span>
            <span v-if="lastResult.concepts.length" class="room__concepts">
              <el-tag v-for="c in lastResult.concepts" :key="c" size="small" type="info">
                {{ c }}
              </el-tag>
            </span>
          </div>

          <!-- key：每次发言的 teacher_segment_id 都不同 → DOM 重建 → 入场动画每次重放 -->
          <div v-if="lastResult.student_response" :key="lastResult.teacher_segment_id" class="room__bubble">
            <div class="room__bubble-head">
              <span
                class="room__avatar"
                :style="{ background: avatarColor(lastResult.student_response.student_id) }"
                aria-hidden="true"
              >
                {{ lastResult.student_response.student_name.slice(0, 1) }}
              </span>
              <span class="room__bubble-name">
                {{ lastResult.student_response.student_name }}
              </span>
              <el-tag
                size="small"
                effect="plain"
                :type="lastResult.student_response.understood ? 'success' : 'warning'"
              >
                {{ lastResult.student_response.understood ? '理解' : '未理解' }}
              </el-tag>
              <button
                v-if="ttsSupported"
                type="button"
                class="room__speak"
                @click="speak(lastResult.student_response.reply)"
              >
                🔊 再读一遍
              </button>
            </div>
            <p class="room__bubble-text">{{ lastResult.student_response.reply }}</p>
            <p v-if="lastResult.student_response.misconception" class="room__bubble-mis">
              暴露误解：{{ lastResult.student_response.misconception }}
            </p>
          </div>
          <p v-else class="room__no-response">这句话没有触发互动（陈述类发言学生不接话）</p>
        </div>

        <!-- 事件时间线 -->
        <section class="panel room__timeline">
          <div class="room__timeline-head">
            <h2>课堂事件</h2>
            <el-button size="small" text @click="refreshAll">刷新</el-button>
          </div>
          <p v-if="events.length === 0" class="room__timeline-empty">还没有事件，开始上课后这里会记录一切</p>
          <ol v-else class="room__timeline-list">
            <li v-for="e in events" :key="e.id" class="room__timeline-item">
              <span class="room__timeline-time">{{ formatTime(e.timestamp_ms) }}</span>
              <div class="room__timeline-body">
                <span class="room__timeline-type">{{ eventLabel(e.event_type) }}</span>
                <span v-if="studentName(e.actor_id)" class="room__timeline-actor">
                  {{ studentName(e.actor_id) }}
                </span>
                <p v-if="describeEvent(e)" class="room__timeline-desc">{{ describeEvent(e) }}</p>
              </div>
            </li>
          </ol>
        </section>
      </section>
    </div>
  </div>
</template>

<style scoped>
/* 页面骨架（.page / .page--room）已提升到 theme.css 全局 */

.room__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--sp-4);
  margin-bottom: var(--sp-6);
}

.room__title {
  font-size: 20px;
  font-weight: 500;
}

.room__meta {
  margin-top: var(--sp-1);
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.room__controls {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

.room__layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 380px; /* minmax(0,1fr)：允许左列收缩，防止 iframe 撑破 */
  gap: var(--sp-4);
  align-items: start;
}

.room__left,
.room__right {
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
}

/* ---------- 幻灯片（S2 步骤卡） ---------- */
.room__deck {
  position: relative;
  padding: var(--sp-4);
  display: flex;
  flex-direction: column;
}

/* ---------- 工具条：课件/黑板 + 画笔 ---------- */
.deck-tools {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--sp-2);
  margin-bottom: var(--sp-3);
}

.deck-tools__divider {
  width: 1px;
  height: 18px;
  background: var(--border-strong);
}

.deck-tools__colors {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.deck-tools__swatch {
  width: 18px;
  height: 18px;
  padding: 0;
  /* 半透明描边：白/金粉笔色在深底上才看得见，深色批注色在浅底上也能分清 */
  border: 1px solid rgba(255, 255, 255, 0.4);
  border-radius: 50%;
  cursor: pointer;
  transition:
    border-color var(--dur-hover) var(--ease-page),
    box-shadow var(--dur-hover) var(--ease-page);
}

.deck-tools__swatch:hover {
  border-color: var(--gold);
}

/* 选中色：外圈 2px 金环 */
.deck-tools__swatch.is-active {
  box-shadow: 0 0 0 2px var(--gold);
}

.deck-tools__width {
  width: 76px;
}

.room__deck-full {
  margin-left: auto; /* 全屏按钮推到工具条最右 */
}

/* ---------- 舞台：内容 + 画布叠放 ---------- */
.deck-stage {
  position: relative; /* 画布的定位锚：canvas 绝对定位铺满整个舞台 */
  aspect-ratio: 16 / 9;
  padding: 6px; /* 投影幕衬边 */
  background: var(--screen);
  border-radius: var(--radius-panel);
  overflow: hidden;
}

/* 黑板：墨绿板面 + 轻微暗角，和课件的「投影幕」一眼能区分 */
.deck-stage.is-blackboard {
  background: var(--board);
}

.deck-stage__card {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
}

.deck-stage__empty {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 0 var(--sp-4);
  color: var(--text-aux);
  font-size: var(--font-size-aux);
}

/* HTML 幻灯片按 16:9 铺满舞台内区；白底保留（课件配色不能动），靠描边 + 衬边做成投影幕 */
.deck-stage__frame {
  width: 100%;
  height: 100%;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control);
  background: #fff;
}

/* 图片课件：盒子贴着图片本身，描边才不会跑到图片外面 */
.deck-stage__img {
  max-width: 100%;
  max-height: 100%;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control);
  background: #fff;
}

.deck-stage__index {
  font-size: var(--font-size-aux);
  color: var(--gold);
}

.deck-stage__text {
  margin-top: var(--sp-4);
  font-size: 22px;
  font-weight: 500;
  line-height: var(--lh-body);
  max-width: 480px;
}

.blackboard__hint {
  color: rgba(242, 239, 230, 0.42);
  font-size: var(--font-size-aux);
  letter-spacing: 0.08em;
}

.deck-caption {
  margin-top: var(--sp-2);
  text-align: center;
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.deck-nav {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: var(--sp-3);
  padding-top: var(--sp-3);
  border-top: 1px solid var(--border);
}

.deck-nav__page {
  font-size: var(--font-size-aux);
  color: var(--text-aux);
  font-variant-numeric: tabular-nums;
}

/* 全屏：舞台居中，16:9 跟着视口高度走，不撑出屏幕 */
.room__deck:fullscreen {
  background: var(--screen);
  justify-content: center;
  border: none;
  border-radius: 0;
  padding: var(--sp-4);
}

.room__deck:fullscreen .deck-stage {
  width: min(100%, calc((100vh - 160px) * 16 / 9));
  margin: 0 auto;
}

/* 翻页动画：新页从右滑入、旧页向左滑出（方向感和「下一页」一致） */
.deck-slide-enter-active,
.deck-slide-leave-active {
  transition:
    opacity var(--dur-slide) var(--ease-page),
    transform var(--dur-slide) var(--ease-page);
}

.deck-slide-enter-from {
  opacity: 0;
  transform: translateX(32px);
}

.deck-slide-leave-to {
  opacity: 0;
  transform: translateX(-32px);
}

/* ---------- 发言区 ---------- */
.room__input {
  padding: var(--sp-4);
  transition: border-color var(--dur-hover) var(--ease-page);
}

.room__input:focus-within {
  border-color: var(--gold);
}

.room__textarea {
  width: 100%;
  min-height: 72px;
  border: none;
  resize: none;
  outline: none;
  background: transparent;
  font: inherit;
  color: var(--text-primary);
  line-height: var(--lh-body);
}

.room__textarea::placeholder {
  color: var(--text-placeholder);
}

.room__textarea:disabled {
  color: var(--text-placeholder);
}

.room__input-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  margin-top: var(--sp-2);
}

.room__hint-wrap {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.room__hint {
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

/* 听写中的实时预览：淡金底小条，一眼知道麦克风在工作 */
.room__listening {
  font-size: var(--font-size-aux);
  color: var(--gold);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.room__send-row {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-shrink: 0;
}

/* ---------- 学生回应气泡 ---------- */
.room__response {
  padding: var(--sp-4);
}

/* S5：等待 LLM 回应时的思考提示（克制脉动，避免以为页面卡死） */
.room__thinking {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  font-size: var(--font-size-aux);
  color: var(--text-secondary);
}

.room__thinking-dots {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.room__thinking-dots i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--gold);
  animation: thinking-dot 1.1s var(--ease-page) infinite;
}

.room__thinking-dots i:nth-child(2) {
  animation-delay: 0.15s;
}

.room__thinking-dots i:nth-child(3) {
  animation-delay: 0.3s;
}

@keyframes thinking-dot {
  0%,
  80%,
  100% {
    opacity: 0.25;
    transform: translateY(0);
  }
  40% {
    opacity: 1;
    transform: translateY(-3px);
  }
}

.room__response-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

.room__trigger {
  font-size: var(--font-size-aux);
  color: var(--text-secondary);
}

.room__concepts {
  display: inline-flex;
  gap: 6px;
}

/* 气泡：左 2px 金竖条 + 淡金底（每次新回应入场，配合模板里的 :key 重放） */
.room__bubble {
  margin-top: var(--sp-3);
  padding: var(--sp-3) var(--sp-4);
  background: var(--gold-tint);
  border-left: 2px solid var(--gold);
  border-radius: 0 var(--radius-panel) var(--radius-panel) 0;
  animation: bubble-in 350ms var(--ease-out);
}

@keyframes bubble-in {
  from {
    opacity: 0;
    transform: translateY(10px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}

.room__bubble-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

/* 学生头像：姓名首字 + 按 id 稳定的底色，气泡一眼能区分是谁在说话 */
.room__avatar {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-on-gold);
}

.room__bubble-name {
  font-size: var(--font-size-aux);
  color: var(--gold);
  font-weight: 500;
}

.room__speak {
  margin-left: auto;
  padding: 2px 6px;
  border: none;
  border-radius: var(--radius-control);
  background: transparent;
  color: var(--text-secondary);
  font-size: var(--font-size-aux);
  cursor: pointer;
  transition: color var(--dur-hover) var(--ease-page);
}

.room__speak:hover {
  color: var(--gold);
}

/* 录音指示红点：脉动，一眼知道麦克风在工作 */
.room__rec-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  margin-right: 6px;
  border-radius: 50%;
  background: var(--red);
  animation: rec-pulse 1.1s var(--ease-page) infinite;
}

@keyframes rec-pulse {
  0%,
  100% {
    opacity: 1;
    box-shadow: 0 0 0 0 rgba(229, 115, 104, 0.5);
  }
  50% {
    opacity: 0.55;
    box-shadow: 0 0 0 4px rgba(229, 115, 104, 0);
  }
}

.room__bubble-text {
  margin-top: var(--sp-1);
  color: var(--text-primary);
}

.room__bubble-mis {
  margin-top: 6px;
  font-size: var(--font-size-aux);
  color: var(--red);
}

.room__no-response {
  margin-top: var(--sp-3);
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

/* ---------- 事件时间线 ---------- */
.room__timeline {
  padding: var(--sp-4);
}

.room__timeline-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.room__timeline-head h2 {
  font-size: var(--font-size-h2);
  font-weight: 500;
}

.room__timeline-empty {
  margin-top: var(--sp-4);
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.room__timeline-list {
  list-style: none;
  margin: var(--sp-3) 0 0;
  padding: 0;
}

.room__timeline-item {
  display: flex;
  gap: var(--sp-3);
  padding: 10px 0;
  border-bottom: 1px solid var(--border);
  animation: bubble-in 300ms var(--ease-out); /* 新事件进时间线时轻入场 */
}

.room__timeline-item:last-child {
  border-bottom: none;
}

.room__timeline-time {
  flex-shrink: 0;
  width: 60px; /* 时间列等宽，列表纵向对齐 */
  font-size: var(--font-size-aux);
  color: var(--text-aux);
  font-variant-numeric: tabular-nums;
}

.room__timeline-type {
  font-size: var(--font-size-aux);
  color: var(--text-secondary);
  font-weight: 500;
}

.room__timeline-actor {
  margin-left: var(--sp-2);
  font-size: var(--font-size-aux);
  color: var(--gold);
}

.room__timeline-desc {
  margin-top: 2px;
  font-size: var(--font-size-aux);
  color: var(--text-secondary);
}

/* ---------- 响应式 ---------- */
@media (max-width: 1279px) {
  .room__layout {
    grid-template-columns: minmax(0, 1fr) 340px;
  }
}

@media (max-width: 1024px) {
  .room__layout {
    grid-template-columns: 1fr;
  }

  /* 窄屏下 16:9 舞台太扁，给个最小高度兜底 */
  .deck-stage {
    min-height: 280px;
  }
}

/* ---------- 手机适配：课堂页头部纵向、工具条换行、输入区整行 ---------- */
@media (max-width: 760px) {
  .room__head {
    flex-direction: column;
    align-items: stretch;
    gap: var(--sp-3);
    margin-bottom: var(--sp-4);
  }

  .room__title {
    font-size: 18px;
  }

  .room__controls {
    gap: 6px;
  }

  .room__layout {
    gap: var(--sp-3);
  }

  .room__left,
  .room__right {
    gap: var(--sp-3);
  }

  .room__deck {
    padding: var(--sp-3);
  }

  .deck-tools {
    gap: 6px;
    margin-bottom: var(--sp-2);
  }

  .deck-tools .el-button {
    height: 30px;
    padding: 4px 8px;
  }

  .deck-tools__width {
    width: 64px;
  }

  .deck-tools__swatch {
    width: 20px;
    height: 20px;
  }

  .deck-stage {
    min-height: 200px;
  }

  .deck-nav .el-button {
    height: 32px;
  }

  .room__input {
    padding: var(--sp-3);
  }

  .room__textarea {
    min-height: 64px;
  }

  .room__input-foot {
    flex-direction: column;
    align-items: stretch;
    gap: var(--sp-2);
  }

  .room__send-row {
    width: 100%;
  }

  .room__send-row .el-button {
    flex: 1;
    height: 36px;
  }

  .room__response,
  .room__timeline {
    padding: var(--sp-3);
  }
}
</style>
