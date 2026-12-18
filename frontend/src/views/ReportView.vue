<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { fetchReport, generateReport } from '@/api/report'
import { fetchSession } from '@/api/sessions'
import type { EvaluationReport, LessonSession } from '@/types/api'
import { SESSION_STATUS_LABELS, TRIGGER_LABELS, formatDateTime, formatTime } from '@/utils/format'
import PageNav from '@/components/PageNav.vue'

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

const KNOWLEDGE_LABELS: Record<string, string> = {
  beginner: '初级',
  intermediate: '中级',
  advanced: '高级',
}

onMounted(load)

/** 打印 / 导出 PDF：浏览器打印对话框可以「另存为 PDF」，把报告带走 */
function printReport(): void {
  window.print()
}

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
  <div class="page page--list" v-loading="loading">
    <PageNav
      back-to="/"
      back-label="返回工作台"
      :crumbs="[{ label: '课程管理', to: { name: 'course-list' } }]"
      current="试讲报告"
    >
      <template #extra>
        <el-button
          v-if="report"
          size="small"
          text
          type="primary"
          @click="printReport"
        >
          🖨 打印 / 导出 PDF
        </el-button>
        <el-button
          v-if="session && (session.status === 'ongoing' || session.status === 'paused')"
          size="small"
          text
          type="primary"
          @click="router.push({ name: 'classroom', params: { sessionId } })"
        >
          返回课堂
        </el-button>
      </template>
    </PageNav>

    <h1 class="page-title">试讲报告</h1>

    <template v-if="session">
      <p class="page-status">
        第 {{ session.id }} 次试讲 · {{ SESSION_STATUS_LABELS[session.status] }}
        <template v-if="session.ended_at"> · 结束于 {{ formatDateTime(session.ended_at) }}</template>
      </p>
    </template>

    <!-- 报告正文：结论优先——先看「改什么 / 哪里做得好」，再回头看数据 -->
    <template v-if="report">
      <!-- 结论区：左改进、右亮点 -->
      <div class="report-conclusion">
        <section class="panel report-block">
          <h2>改进建议</h2>
          <ul v-if="report.improvements.length" class="report-list report-list--improve">
            <li v-for="s in report.improvements" :key="s">{{ s }}</li>
          </ul>
          <p v-else class="report-list__empty">没有发现明显问题，保持这个节奏</p>
        </section>

        <section class="panel report-block">
          <h2>亮点</h2>
          <ul v-if="report.strengths.length" class="report-list report-list--strength">
            <li v-for="s in report.strengths" :key="s">{{ s }}</li>
          </ul>
          <p v-else class="report-list__empty">这节课暂未触发亮点规则——多做互动再来看</p>
        </section>
      </div>

      <!-- S5：课堂流程复现（老师讲了什么 + 学生怎么回应，按时间顺序还原） -->
      <section class="panel report-block">
        <h2>课堂流程复现</h2>
        <p v-if="report.timeline.length === 0" class="report-list__empty">这节课还没有记录到对话</p>
        <ol v-else class="report-timeline">
          <li
            v-for="(item, idx) in report.timeline"
            :key="idx"
            class="report-timeline__item"
            :class="`is-${item.kind}`"
          >
            <template v-if="item.kind === 'slide'">
              <div class="report-timeline__slide">{{ formatTime(item.time_ms) }} · {{ item.text }}</div>
            </template>
            <template v-else>
              <span class="report-timeline__time">{{ formatTime(item.time_ms) }}</span>
              <div class="report-timeline__body">
                <div class="report-timeline__head">
                  <span class="report-timeline__role">
                    {{ item.kind === 'teacher' ? '教师' : item.student_name }}
                  </span>
                  <template v-if="item.kind === 'teacher'">
                    <el-tag v-if="item.trigger" size="small" type="info">
                      {{ TRIGGER_LABELS[item.trigger] ?? item.trigger }}
                    </el-tag>
                  </template>
                  <template v-else>
                    <el-tag size="small" :type="item.understood ? 'success' : 'danger'">
                      {{ item.understood ? '理解' : '未理解' }}
                    </el-tag>
                  </template>
                  <span v-if="item.concepts && item.concepts.length" class="report-timeline__concepts">
                    <el-tag
                      v-for="c in item.concepts"
                      :key="c"
                      size="small"
                      type="primary"
                      effect="plain"
                    >
                      {{ c }}
                    </el-tag>
                  </span>
                </div>
                <p class="report-timeline__text">{{ item.text }}</p>
                <p v-if="item.kind === 'student' && item.misconception" class="report-timeline__mis">
                  暴露误解：{{ item.misconception }}
                </p>
              </div>
            </template>
          </li>
        </ol>
      </section>

      <!-- S5：学生表现明细（档案 + 回应统计 + 概念状态 + 原话） -->
      <section class="panel report-block">
        <h2>学生表现</h2>
        <div class="report-students">
          <div v-for="s in report.students" :key="s.student_id" class="report-student">
            <div class="report-student__head">
              <span class="report-student__name">{{ s.name }}</span>
              <el-tag size="small" type="info">
                {{ KNOWLEDGE_LABELS[s.knowledge_level] ?? s.knowledge_level }}
              </el-tag>
              <span v-for="t in s.personality_tags" :key="t" class="report-student__tag">{{ t }}</span>
            </div>
            <p class="report-student__stats">
              回应 {{ s.answered }} 次 · 理解 {{ s.understood }} · 误解 {{ s.misunderstood }}
            </p>
            <p v-if="s.persona_prompt" class="report-student__persona">人设：{{ s.persona_prompt }}</p>
            <div v-if="s.known_concepts.length" class="report-student__line">
              <span class="report-student__label">已掌握</span>
              <span>{{ s.known_concepts.join('、') }}</span>
            </div>
            <div v-if="s.misunderstood_concepts.length" class="report-student__line is-mis">
              <span class="report-student__label">曾误解</span>
              <span>{{ s.misunderstood_concepts.join('；') }}</span>
            </div>
            <ul v-if="s.responses.length" class="report-student__responses">
              <li v-for="(r, ri) in s.responses" :key="ri">
                「{{ r.text }}」<span v-if="r.misconception" class="is-mis">（误解：{{ r.misconception }}）</span>
              </li>
            </ul>
            <p v-else class="report-list__empty">本节课没有回应</p>
          </div>
        </div>
      </section>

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
        <p class="page-hint">
          每条结论都由课堂事件推导（可回溯），同一份课堂记录永远生成同一份报告——这是「可复现」承诺
        </p>
      </section>
    </template>

    <!-- 未结束 / 未生成：占位提示（生成中带 spinner） -->
    <div
      v-else-if="session"
      class="panel page-placeholder"
      v-loading="session.status === 'reporting'"
    >
      <template v-if="session.status === 'reporting'">
        <p>报告生成中……</p>
      </template>
      <template v-else>
        <p>试讲尚未结束，结束后可在这里查看报告</p>
      </template>
    </div>
  </div>
</template>

<style scoped>
/* .page / .page-title / .page-actions 已提升到 theme.css 全局 */

.page-status {
  color: var(--text-aux);
  margin-bottom: var(--sp-6);
}

/* 结论区：改进 / 亮点左右并排，先给结论再给数据 */
.report-conclusion {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--sp-4);
  margin-bottom: var(--sp-4);
}

.report-conclusion .report-block {
  margin-bottom: 0;
}

.report-block {
  padding: var(--sp-5);
  margin-bottom: var(--sp-4);
}

.report-block h2 {
  font-size: var(--font-size-h2);
  font-weight: 500;
  margin-bottom: var(--sp-4);
}

.report-summary {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: var(--sp-3);
}

.report-summary__item {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: var(--sp-3) 0;
  background: var(--bg-inset);
  border-radius: var(--radius-panel);
}

.report-summary__value {
  font-size: var(--font-size-h1);
  font-weight: 500;
  color: var(--gold);
  font-variant-numeric: tabular-nums;
}

.report-summary__label {
  margin-top: 2px;
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.report-list {
  list-style: none;
  margin: 0;
  padding: 0;
}

.report-list li {
  padding: var(--sp-2) 0 var(--sp-2) 20px;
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
  background: var(--green);
}

.report-list--improve li::before {
  background: var(--warn);
}

.report-list__empty {
  color: var(--text-aux);
  font-size: var(--font-size-aux);
}

.report-coverage {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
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

.page-placeholder {
  padding: var(--sp-12) var(--sp-6);
  background: var(--bg-inset);
  border-radius: var(--radius-panel);
  color: var(--text-secondary);
  text-align: center;
}

/* ---------- S5：课堂流程复现 ---------- */
.report-timeline {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}

.report-timeline__item {
  display: flex;
  gap: var(--sp-3);
  padding-left: var(--sp-3);
  border-left: 2px solid var(--border-strong);
}

.report-timeline__item.is-teacher {
  border-left-color: var(--gold);
}

.report-timeline__item.is-student {
  border-left-color: var(--green);
}

.report-timeline__slide {
  padding: var(--sp-1) 0;
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.report-timeline__time {
  flex-shrink: 0;
  width: 60px;
  font-size: var(--font-size-aux);
  color: var(--text-aux);
  font-variant-numeric: tabular-nums;
}

.report-timeline__body {
  flex: 1;
  min-width: 0;
}

.report-timeline__head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

.report-timeline__role {
  font-size: var(--font-size-aux);
  font-weight: 500;
  color: var(--text-secondary);
}

.report-timeline__concepts {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 4px;
}

.report-timeline__text {
  margin-top: 2px;
  color: var(--text-primary);
}

.report-timeline__mis {
  margin-top: 2px;
  font-size: var(--font-size-aux);
  color: var(--red);
}

/* ---------- S5：学生表现 ---------- */
.report-students {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: var(--sp-3);
}

.report-student {
  padding: var(--sp-4);
  background: var(--bg-inset);
  border: 1px solid var(--border);
  border-radius: var(--radius-panel);
}

.report-student__head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

.report-student__name {
  font-weight: 500;
}

.report-student__tag {
  font-size: var(--font-size-aux);
  color: var(--text-secondary);
  border: 1px solid var(--border);
  border-radius: 999px;
  padding: 0 6px;
}

.report-student__stats {
  margin-top: var(--sp-2);
  font-size: var(--font-size-aux);
  color: var(--gold);
  font-variant-numeric: tabular-nums;
}

.report-student__persona {
  margin-top: var(--sp-2);
  font-size: var(--font-size-aux);
  line-height: 1.5;
  color: var(--text-aux);
}

.report-student__line {
  margin-top: var(--sp-2);
  display: flex;
  gap: var(--sp-2);
  font-size: var(--font-size-aux);
  color: var(--text-secondary);
}

.report-student__line.is-mis {
  color: var(--red);
}

.report-student__label {
  flex-shrink: 0;
  color: var(--text-aux);
}

.report-student__responses {
  margin: var(--sp-2) 0 0;
  padding-left: 16px;
  font-size: var(--font-size-aux);
  line-height: 1.6;
  color: var(--text-secondary);
}

.report-student__responses .is-mis {
  color: var(--red);
}

/* 窄屏：结论区改单列，摘要 4 列改 2 列 */
@media (max-width: 760px) {
  .report-conclusion {
    grid-template-columns: 1fr;
  }

  .report-summary {
    grid-template-columns: repeat(2, 1fr);
  }

  .page-status {
    margin-bottom: var(--sp-4);
  }

  .report-block {
    padding: var(--sp-4);
  }

  .report-block h2 {
    margin-bottom: var(--sp-3);
  }

  .report-timeline__item {
    gap: var(--sp-2);
    padding-left: var(--sp-2);
  }

  .report-timeline__time {
    width: 44px;
  }

  .report-student {
    padding: var(--sp-3);
  }
}
</style>
