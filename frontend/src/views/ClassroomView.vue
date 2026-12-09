<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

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
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '课堂数据加载失败')
  } finally {
    loading.value = false
  }
})

onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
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
    lastResult.value = await sendUtterance(sessionId, value)
    text.value = ''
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
  <div class="room" v-loading="loading">
    <header class="room__head">
      <div>
        <h1 class="room__title">{{ course?.title ?? '课堂' }}</h1>
        <p class="room__meta">
          第 {{ sessionId }} 次试讲 · 幻灯片 {{ session?.current_slide ?? 0 }}
        </p>
      </div>
      <div class="room__controls">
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
        <div class="panel room__deck">
          <div v-if="totalSlides === 0" class="room__deck-empty">
            该课程未上传课件，也未配置教学步骤
          </div>
          <template v-else>
            <Transition name="page" mode="out-in">
              <div :key="displayIndex" class="room__deck-card">
                <template v-if="slides.length > 0">
                  <!-- HTML 幻灯片：iframe 渲染；sandbox 只开脚本、不开同源，
                       上传的 HTML 能跑动画但摸不到 /api（防 XSS 摸到教师数据） -->
                  <iframe
                    v-if="isHtmlSlide(slides[displayIndex].image_path)"
                    :src="slides[displayIndex].image_path"
                    :title="slides[displayIndex].title"
                    class="room__deck-frame"
                    sandbox="allow-scripts"
                  />
                  <img
                    v-else
                    :src="slides[displayIndex].image_path"
                    :alt="slides[displayIndex].title"
                    class="room__deck-img"
                  />
                  <p class="room__deck-caption">{{ slides[displayIndex].title }}</p>
                </template>
                <template v-else>
                  <span class="room__deck-index">步骤 {{ displayIndex + 1 }}</span>
                  <p class="room__deck-text">{{ steps[displayIndex] }}</p>
                </template>
              </div>
            </Transition>
            <div class="room__deck-nav">
              <el-button size="small" :disabled="!canFlip || displayIndex === 0" @click="goTo(-1)">
                ◀ 上一页
              </el-button>
              <span class="room__deck-page">第 {{ displayIndex + 1 }} / {{ totalSlides }} 页</span>
              <el-button
                size="small"
                :disabled="!canFlip || displayIndex >= totalSlides - 1"
                @click="goTo(1)"
              >
                下一页 ▶
              </el-button>
            </div>
          </template>
        </div>

        <div class="panel room__input">
          <textarea
            v-model="text"
            class="room__textarea"
            :disabled="!isOngoing"
            rows="3"
            placeholder="以教师身份说一句话，如：同学们，为什么光会沿直线传播？（未开课时不可用）"
            @keydown.enter.exact.prevent="onSend"
          />
          <div class="room__input-foot">
            <span class="room__hint">Enter 发送 · Shift+Enter 换行 · ←/→ 翻页</span>
            <el-button type="primary" size="small" :loading="sending" :disabled="!isOngoing" @click="onSend">
              发言
            </el-button>
          </div>
        </div>
      </section>

      <!-- 右：学生回应气泡 + 事件时间线 -->
      <section class="room__right">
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

          <div v-if="lastResult.student_response" class="room__bubble">
            <span class="room__bubble-name">
              {{ lastResult.student_response.student_name }}
            </span>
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
.room {
  max-width: 1080px;
  margin: 0 auto;
  padding: 32px 24px 64px;
}

.room__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 24px;
}

.room__title {
  font-size: var(--font-size-h1);
  font-weight: 500;
}

.room__meta {
  margin-top: 4px;
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

.room__controls {
  display: flex;
  align-items: center;
  gap: 12px;
}

.room__layout {
  display: grid;
  grid-template-columns: 1fr 360px;
  gap: 20px;
  align-items: start;
}

.room__left {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.room__right {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

/* ---------- 幻灯片（S2 步骤卡） ---------- */
.room__deck {
  padding: 24px;
  min-height: 280px;
  display: flex;
  flex-direction: column;
}

.room__deck-empty {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--ink-400);
  font-size: var(--font-size-aux);
}

.room__deck-card {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 24px 16px;
}

.room__deck-index {
  font-size: var(--font-size-aux);
  color: var(--gold-700);
}

.room__deck-text {
  margin-top: 16px;
  font-size: 22px;
  font-weight: 500;
  line-height: 1.7;
  max-width: 480px;
}

.room__deck-img {
  max-width: 100%;
  max-height: 340px;
  object-fit: contain;
}

.room__deck-frame {
  width: 100%;
  height: 340px;
  border: 1px solid var(--border);
  border-radius: var(--radius-panel);
  background: #fff; /* HTML 幻灯片通常自带白底，兜底避免透明底和纸墨主题混色 */
}

.room__deck-caption {
  margin-top: 8px;
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

.room__deck-nav {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 16px;
  padding-top: 12px;
  border-top: 1px solid var(--border);
}

.room__deck-page {
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

.room__input {
  padding: 16px;
}

.room__textarea {
  width: 100%;
  border: none;
  resize: none;
  outline: none;
  background: transparent;
  font: inherit;
  color: var(--ink-900);
  line-height: 1.7;
}

.room__textarea:disabled {
  color: var(--ink-400);
}

.room__input-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 8px;
}

.room__hint {
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

.room__response {
  padding: 16px;
}

.room__response-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.room__trigger {
  font-size: var(--font-size-aux);
  color: var(--ink-600);
}

.room__concepts {
  display: inline-flex;
  gap: 6px;
}

.room__bubble {
  margin-top: 12px;
  padding: 12px 16px;
  background: var(--bg-subtle);
  border-radius: var(--radius-panel);
}

.room__bubble-name {
  font-size: var(--font-size-aux);
  color: var(--gold-700);
  font-weight: 500;
}

.room__bubble-text {
  margin-top: 4px;
  color: var(--ink-900);
}

.room__bubble-mis {
  margin-top: 6px;
  font-size: var(--font-size-aux);
  color: var(--gold-700);
}

.room__no-response {
  margin-top: 12px;
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

.room__timeline {
  padding: 16px;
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
  margin-top: 16px;
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

.room__timeline-list {
  list-style: none;
  margin: 12px 0 0;
  padding: 0;
}

.room__timeline-item {
  display: flex;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--border);
}

.room__timeline-item:last-child {
  border-bottom: none;
}

.room__timeline-time {
  flex-shrink: 0;
  width: 60px;
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

.room__timeline-type {
  font-size: var(--font-size-aux);
  color: var(--ink-600);
  font-weight: 500;
}

.room__timeline-actor {
  margin-left: 8px;
  font-size: var(--font-size-aux);
  color: var(--gold-700);
}

.room__timeline-desc {
  margin-top: 2px;
  font-size: var(--font-size-aux);
  color: var(--ink-600);
}

@media (max-width: 900px) {
  .room__layout {
    grid-template-columns: 1fr;
  }
}
</style>
