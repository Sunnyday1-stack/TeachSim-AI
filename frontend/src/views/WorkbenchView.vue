<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { fetchSessions } from '@/api/sessions'
import type { SessionStatus, SessionSummary } from '@/types/api'
import {
  SESSION_STATUS_LABELS,
  SESSION_STATUS_TAG,
  formatDateTime,
} from '@/utils/format'

// 工作台 = 沉浸式首屏：大标题 + 粉笔短线 + 金色主按钮 + 四步流程导览 + 最近试讲列表
const router = useRouter()

// 四步流程导览：第一次进来的人（或评委）扫一眼就知道产品怎么用
const FLOW_STEPS = [
  { no: '01', title: '建课备课', desc: '填课程信息，上传课件与教案，AI 给出步骤建议' },
  { no: '02', title: '配置学生', desc: '从预设库导入学生，写下性格标签与人设' },
  { no: '03', title: '模拟课堂', desc: '语音或打字授课，AI 学生按人设即时回应' },
  { no: '04', title: '复盘报告', desc: '课堂流程复现 + 每位学生表现明细，结论可追溯' },
] as const
const sessions = ref<SessionSummary[]>([])
const loading = ref(true)
const loadFailed = ref(false)

onMounted(load)

async function load(): Promise<void> {
  loading.value = true
  loadFailed.value = false
  try {
    sessions.value = await fetchSessions()
  } catch {
    loadFailed.value = true
  } finally {
    loading.value = false
  }
}

/** 卡片点击去向：已结束的去报告页，其余进课堂页 */
function open(s: SessionSummary): void {
  if (s.status === 'reporting' || s.status === 'completed' || s.status === 'failed') {
    router.push({ name: 'report', params: { sessionId: s.id } })
  } else {
    router.push({ name: 'classroom', params: { sessionId: s.id } })
  }
}

/** 再次开课：回到该课程的学生配置页（保存并开始试讲会创建新会话），不冒泡触发卡片跳转 */
function restart(s: SessionSummary): void {
  router.push({ name: 'student-config', params: { courseId: s.course_id } })
}

/** 左侧 3px 竖条的颜色：进行中金 / 完成绿 / 失败红 / 其余灰（比到处贴 tag 安静） */
function tone(status: SessionStatus): 'gold' | 'green' | 'red' | 'gray' {
  if (status === 'ongoing' || status === 'paused') return 'gold'
  if (status === 'completed') return 'green'
  if (status === 'failed') return 'red'
  return 'gray'
}
</script>

<template>
  <div class="page page--list workbench">
    <section class="workbench__hero">
      <h1 class="workbench__title">TeachSim AI</h1>
      <span class="workbench__rule" aria-hidden="true" />
      <p class="workbench__subtitle">师范生虚拟课堂试讲训练系统</p>
      <p class="workbench__desc">可复现的课堂情境 · 可追溯的报告结论 · 学生误解建模</p>
      <div class="workbench__cta-row">
        <el-button
          type="primary"
          size="large"
          class="workbench__cta"
          @click="router.push({ name: 'course-create' })"
        >
          新建试讲
        </el-button>
        <el-button size="large" @click="router.push({ name: 'course-list' })">课程管理</el-button>
      </div>
    </section>

    <!-- 四步流程导览：扫一眼就知道从哪开始、每一步做什么 -->
    <section class="workbench__flow" aria-label="使用流程">
      <div
        v-for="(step, i) in FLOW_STEPS"
        :key="step.no"
        class="panel workbench__flow-item"
        :style="{ '--i': i }"
      >
        <span class="workbench__flow-no">{{ step.no }}</span>
        <div>
          <h3 class="workbench__flow-title">{{ step.title }}</h3>
          <p class="workbench__flow-desc">{{ step.desc }}</p>
        </div>
      </div>
    </section>

    <section class="workbench__recent">
      <div class="workbench__recent-head">
        <h2 class="workbench__recent-title">最近试讲</h2>
        <span v-if="!loading && !loadFailed" class="workbench__recent-count">
          共 {{ sessions.length }} 次
        </span>
      </div>

      <!-- 加载中：3 条骨架占位，避免布局跳动 -->
      <div v-if="loading" class="workbench__cards">
        <div v-for="i in 3" :key="i" class="skeleton workbench__skeleton" />
      </div>

      <div v-else-if="loadFailed" class="empty-state workbench__state">
        <p class="empty-state__text">会话列表加载失败</p>
        <p class="empty-state__hint">请确认后端已启动（导航栏状态点应为在线）</p>
        <el-button class="empty-state__action" size="small" @click="load">重试</el-button>
      </div>

      <div v-else-if="sessions.length === 0" class="empty-state workbench__state">
        <p class="empty-state__text">还没有试讲记录</p>
        <p class="empty-state__hint">创建课程并开始第一次试讲后，记录会出现在这里</p>
        <el-button
          class="empty-state__action"
          size="small"
          type="primary"
          @click="router.push({ name: 'course-create' })"
        >
          新建试讲
        </el-button>
      </div>

      <!-- 列表错峰进场：--i 变量 × 60ms 延迟（见 theme.css 的 list-item 过渡） -->
      <TransitionGroup v-else name="list-item" appear tag="div" class="workbench__cards">
        <div
          v-for="(s, i) in sessions"
          :key="s.id"
          :style="{ '--i': i }"
          class="panel workbench__card"
          :class="`is-${tone(s.status)}`"
          @click="open(s)"
        >
          <div class="workbench__card-head">
            <h3 class="workbench__card-title">{{ s.course_title }}</h3>
            <div class="workbench__card-side">
              <el-tag size="small" effect="plain" :type="SESSION_STATUS_TAG[s.status]">
                {{ SESSION_STATUS_LABELS[s.status] }}
              </el-tag>
              <el-button
                v-if="s.status === 'completed' || s.status === 'failed'"
                size="small"
                text
                type="primary"
                @click.stop="restart(s)"
              >
                再次开课
              </el-button>
            </div>
          </div>
          <p class="workbench__card-meta">
            第 {{ s.id }} 次试讲 · 开始于 {{ formatDateTime(s.started_at) }}
          </p>
        </div>
      </TransitionGroup>
    </section>
  </div>
</template>

<style scoped>
.workbench {
  padding-top: 0; /* 首屏留白交给 hero 自己控制 */
}

/* ---------- 首屏 ---------- */
.workbench__hero {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 96px 0 72px;
}

.workbench__title {
  font-size: var(--font-size-display);
  font-weight: 500;
  letter-spacing: 0.02em;
}

/* 粉笔起笔的一小段金线：全页唯一装饰 */
.workbench__rule {
  width: 40px;
  height: 2px;
  margin-top: var(--sp-4);
  background: var(--gold);
}

.workbench__subtitle {
  margin-top: var(--sp-4);
  font-size: var(--font-size-h2);
  color: var(--text-secondary);
  font-weight: 400;
}

.workbench__desc {
  margin-top: var(--sp-2);
  font-size: var(--font-size-body);
  color: var(--text-aux);
}

.workbench__cta-row {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  margin-top: var(--sp-10);
}

.workbench__cta {
  min-width: 160px;
}

/* ---------- 四步流程导览 ---------- */
.workbench__flow {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--sp-3);
  margin-bottom: var(--sp-12);
}

.workbench__flow-item {
  display: flex;
  gap: var(--sp-3);
  padding: var(--sp-4);
  animation: fade-up 420ms var(--ease-out) both;
  animation-delay: calc(var(--i, 0) * 70ms);
  transition:
    border-color var(--dur-hover) var(--ease-page),
    background-color var(--dur-hover) var(--ease-page);
}

.workbench__flow-item:hover {
  border-color: var(--gold);
  background: var(--bg-hover);
}

.workbench__flow-no {
  flex-shrink: 0;
  font-size: var(--font-size-h2);
  font-weight: 500;
  line-height: 1.2;
  color: var(--gold);
  opacity: 0.85;
  font-variant-numeric: tabular-nums;
}

.workbench__flow-title {
  font-size: var(--font-size-body);
  font-weight: 500;
}

.workbench__flow-desc {
  margin-top: 4px;
  font-size: var(--font-size-aux);
  line-height: 1.6;
  color: var(--text-aux);
}

@media (max-width: 1024px) {
  .workbench__flow {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 560px) {
  .workbench__flow {
    grid-template-columns: 1fr;
  }
}

/* ---------- 最近试讲 ---------- */
.workbench__recent {
  padding-bottom: var(--sp-16);
}

.workbench__recent-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--sp-4);
  padding-bottom: var(--sp-3);
  border-bottom: 1px solid var(--border);
}

.workbench__recent-title {
  font-size: var(--font-size-h2);
  font-weight: 500;
}

.workbench__recent-count {
  font-size: var(--font-size-aux);
  color: var(--text-aux);
  font-variant-numeric: tabular-nums;
}

.workbench__cards {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  margin-top: var(--sp-6);
}

.workbench__state {
  margin-top: var(--sp-6);
}

.workbench__skeleton {
  height: 68px;
}

/* 行式条目：左侧 3px 状态色竖条代替到处贴 tag */
.workbench__card {
  position: relative;
  padding: 14px 16px 14px 19px;
  cursor: pointer;
  overflow: hidden;
  transition:
    border-color var(--dur-hover) var(--ease-page),
    background-color var(--dur-hover) var(--ease-page);
}

.workbench__card::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 3px;
  background: var(--text-placeholder); /* 其余：灰 */
}

.workbench__card.is-gold::before {
  background: var(--gold);
}

.workbench__card.is-green::before {
  background: var(--green);
}

.workbench__card.is-red::before {
  background: var(--red);
}

.workbench__card:hover {
  border-color: var(--gold); /* 零阴影原则：hover 只描边变色 */
}

.workbench__card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
}

.workbench__card-side {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-shrink: 0;
}

.workbench__card-title {
  font-size: var(--font-size-body);
  font-weight: 500;
}

.workbench__card-meta {
  margin-top: var(--sp-1);
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

/* 手机：首屏收紧留白，主按钮撑满一行，方便点按 */
@media (max-width: 760px) {
  .workbench__hero {
    padding: 48px 0 40px;
  }

  .workbench__title {
    font-size: 28px;
  }

  .workbench__subtitle {
    font-size: 16px;
  }

  .workbench__cta-row {
    width: 100%;
    max-width: 300px;
    flex-direction: column;
    margin-top: var(--sp-6);
    gap: var(--sp-2);
  }

  .workbench__cta-row .el-button {
    width: 100%;
    margin-left: 0;
  }

  .workbench__flow {
    margin-bottom: var(--sp-8);
  }

  .workbench__card-head {
    flex-wrap: wrap;
    gap: var(--sp-2);
  }
}
</style>
