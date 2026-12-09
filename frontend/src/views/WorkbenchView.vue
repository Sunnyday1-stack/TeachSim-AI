<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { fetchSessions } from '@/api/sessions'
import type { SessionSummary } from '@/types/api'
import {
  SESSION_STATUS_LABELS,
  SESSION_STATUS_TAG,
  formatDateTime,
} from '@/utils/format'

// 工作台 = 沉浸式首屏：大标题 + 金色主按钮 + 最近试讲列表
const router = useRouter()
const sessions = ref<SessionSummary[]>([])
const loading = ref(true)
const loadFailed = ref(false)

onMounted(async () => {
  try {
    sessions.value = await fetchSessions()
  } catch {
    loadFailed.value = true
  } finally {
    loading.value = false
  }
})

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
</script>

<template>
  <div class="workbench">
    <section class="workbench__hero">
      <h1 class="workbench__title">TeachSim AI</h1>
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

    <section class="workbench__recent">
      <h2 class="workbench__recent-title">最近试讲</h2>

      <div v-if="loadFailed" class="panel workbench__empty">
        <p class="workbench__empty-text">会话列表加载失败</p>
        <p class="workbench__empty-hint">请确认后端已启动（导航栏状态点应为在线）</p>
      </div>

      <div v-else-if="!loading && sessions.length === 0" class="panel workbench__empty">
        <p class="workbench__empty-text">还没有试讲记录</p>
        <p class="workbench__empty-hint">创建课程并开始第一次试讲后，记录会出现在这里</p>
      </div>

      <!-- 列表错峰进场：--i 变量 × 60ms 延迟（见 theme.css 的 list-item 过渡） -->
      <TransitionGroup v-else name="list-item" appear tag="div" class="workbench__cards">
        <div
          v-for="(s, i) in sessions"
          :key="s.id"
          :style="{ '--i': i }"
          class="panel workbench__card"
          @click="open(s)"
        >
          <div class="workbench__card-head">
            <h3 class="workbench__card-title">{{ s.course_title }}</h3>
            <div class="workbench__card-side">
              <el-tag size="small" :type="SESSION_STATUS_TAG[s.status]">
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
  max-width: 880px;
  margin: 0 auto;
  padding: 0 24px;
}

.workbench__hero {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 120px 0 96px;
}

.workbench__title {
  font-size: var(--font-size-display);
  font-weight: 500;
  letter-spacing: 0.02em;
}

.workbench__subtitle {
  margin-top: 12px;
  font-size: var(--font-size-h2);
  color: var(--ink-600);
  font-weight: 400;
}

.workbench__desc {
  margin-top: 8px;
  font-size: var(--font-size-body);
  color: var(--ink-400);
}

.workbench__cta-row {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 40px;
}

.workbench__cta {
  min-width: 160px;
}

.workbench__recent {
  padding-bottom: 64px;
}

.workbench__recent-title {
  font-size: var(--font-size-h2);
  font-weight: 500;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--border);
}

.workbench__cards {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 24px;
}

.workbench__card {
  padding: 16px 20px;
  cursor: pointer;
  transition: border-color var(--duration-hover);
}

.workbench__card:hover {
  border-color: var(--gold-600); /* 零阴影原则：hover 只描边变色 */
}

.workbench__card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.workbench__card-side {
  display: flex;
  align-items: center;
  gap: 8px;
}

.workbench__card-title {
  font-size: var(--font-size-body);
  font-weight: 500;
}

.workbench__card-meta {
  margin-top: 4px;
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

.workbench__empty {
  margin-top: 24px;
  padding: 48px 24px;
  text-align: center;
}

.workbench__empty-text {
  color: var(--ink-600);
}

.workbench__empty-hint {
  margin-top: 4px;
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}
</style>
