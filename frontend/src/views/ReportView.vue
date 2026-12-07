<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { fetchReport, generateReport } from '@/api/report'
import { fetchSession } from '@/api/sessions'
import type { EvaluationReport, LessonSession } from '@/types/api'
import { SESSION_STATUS_LABELS, formatDateTime } from '@/utils/format'

// 报告页：reporting 状态进入 → POST 生成（教师主动看报告 = 明确触发，符合 POST 副作用语义）
// completed → GET 读取。四块内容全部来自确定性规则引擎，可复现
const route = useRoute()
const router = useRouter()
const sessionId = Number(route.params.sessionId)

const session = ref<LessonSession | null>(null)
const report = ref<EvaluationReport | null>(null)
const loading = ref(true)

// 摘要数字 → 中文标签（与 report_generator 的 summary 键对齐）
const SUMMARY_LABELS: Record<string, string> = {
  teacher_utterances: '教师发言',
  questions: '提问',
  roll_calls: '点名',
  student_responses: '学生回应',
  understood: '理解',
  misconceptions: '误解',
  participants: '参与学生',
  students_total: '学生总数',
}

onMounted(load)

async function load(): Promise<void> {
  loading.value = true
  try {
    session.value = await fetchSession(sessionId)
    if (session.value.status === 'reporting') {
      // 刚下课进报告页 → 触发生成；生成后回读会话（状态已变 completed）
      report.value = await generateReport(sessionId)
      session.value = await fetchSession(sessionId)
    } else if (session.value.status === 'completed') {
      report.value = await fetchReport(sessionId)
    }
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '报告加载失败')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="page" v-loading="loading">
    <h1 class="page-title">试讲报告</h1>

    <template v-if="session">
      <p class="page-status">
        第 {{ session.id }} 次试讲 · {{ SESSION_STATUS_LABELS[session.status] }}
        <template v-if="session.ended_at"> · 结束于 {{ formatDateTime(session.ended_at) }}</template>
      </p>
    </template>

    <!-- 报告正文：四块内容 -->
    <template v-if="report">
      <section class="panel report-block">
        <h2>课堂摘要</h2>
        <div class="report-summary">
          <div v-for="(value, key) in report.summary" :key="key" class="report-summary__item">
            <span class="report-summary__value">{{ value }}</span>
            <span class="report-summary__label">{{ SUMMARY_LABELS[key] ?? key }}</span>
          </div>
        </div>
      </section>

      <section class="panel report-block">
        <h2>亮点</h2>
        <ul v-if="report.strengths.length" class="report-list report-list--strength">
          <li v-for="s in report.strengths" :key="s">{{ s }}</li>
        </ul>
        <p v-else class="report-list__empty">这节课暂未触发亮点规则——多做互动再来看</p>
      </section>

      <section class="panel report-block">
        <h2>改进建议</h2>
        <ul v-if="report.improvements.length" class="report-list report-list--improve">
          <li v-for="s in report.improvements" :key="s">{{ s }}</li>
        </ul>
        <p v-else class="report-list__empty">没有发现明显问题，保持这个节奏</p>
      </section>

      <section class="panel report-block">
        <h2>知识点覆盖</h2>
        <div v-for="item in report.coverage" :key="item.concept" class="report-coverage">
          <span class="report-coverage__name">{{ item.concept }}</span>
          <span class="report-coverage__tags">
            <el-tag size="small" :type="item.mentioned ? 'primary' : 'info'">
              {{ item.mentioned ? '课上提及' : '未提及' }}
            </el-tag>
            <el-tag v-if="item.mastered" size="small" type="success">已掌握</el-tag>
            <el-tag v-if="item.misunderstood" size="small" type="danger">有人误解</el-tag>
          </span>
        </div>
        <p class="report-hint">
          每条结论都由课堂事件推导（可回溯），同一份课堂记录永远生成同一份报告——这是「可复现」承诺
        </p>
      </section>
    </template>

    <!-- 未结束 / 未生成：占位提示 -->
    <div v-else-if="session" class="panel page-placeholder">
      <template v-if="session.status === 'reporting'">
        <p>报告生成中……</p>
      </template>
      <template v-else>
        <p>试讲尚未结束，结束后可在这里查看报告</p>
        <el-button
          v-if="session.status === 'ongoing' || session.status === 'paused'"
          text
          type="primary"
          @click="router.push({ name: 'classroom', params: { sessionId } })"
        >
          返回课堂
        </el-button>
      </template>
    </div>

    <div class="page-actions">
      <el-button text @click="router.push('/')">返回工作台</el-button>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 880px;
  margin: 0 auto;
  padding: 48px 24px 64px;
}

.page-title {
  font-size: var(--font-size-h1);
  font-weight: 500;
  margin-bottom: 4px;
}

.page-status {
  color: var(--ink-400);
  margin-bottom: 24px;
}

.report-block {
  padding: 24px;
  margin-bottom: 16px;
}

.report-block h2 {
  font-size: var(--font-size-h2);
  font-weight: 500;
  margin-bottom: 16px;
}

.report-summary {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}

.report-summary__item {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 12px 0;
  background: var(--bg-subtle);
  border-radius: var(--radius-panel);
}

.report-summary__value {
  font-size: var(--font-size-h1);
  font-weight: 500;
  color: var(--gold-700);
}

.report-summary__label {
  margin-top: 2px;
  font-size: var(--font-size-aux);
  color: var(--ink-600);
}

.report-list {
  list-style: none;
  margin: 0;
  padding: 0;
}

.report-list li {
  padding: 8px 0 8px 20px;
  border-bottom: 1px solid var(--border);
  position: relative;
}

.report-list li:last-child {
  border-bottom: none;
}

.report-list li::before {
  content: '';
  position: absolute;
  left: 4px;
  top: 16px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.report-list--strength li::before {
  background: var(--gold-600);
}

.report-list--improve li::before {
  background: var(--ink-400);
}

.report-list__empty {
  color: var(--ink-400);
  font-size: var(--font-size-aux);
}

.report-coverage {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 0;
  border-bottom: 1px solid var(--border);
}

.report-coverage:last-of-type {
  border-bottom: none;
}

.report-coverage__name {
  font-weight: 500;
}

.report-coverage__tags {
  display: inline-flex;
  gap: 6px;
}

.report-hint {
  margin-top: 16px;
  padding: 12px 16px;
  background: var(--bg-subtle);
  border-radius: var(--radius-panel);
  font-size: var(--font-size-aux);
  color: var(--ink-600);
}

.page-placeholder {
  padding: 48px 24px;
  background: var(--bg-subtle);
  border-radius: var(--radius-panel);
  color: var(--ink-600);
  text-align: center;
}

.page-actions {
  margin-top: 16px;
  text-align: center;
}
</style>
