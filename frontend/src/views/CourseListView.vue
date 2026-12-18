<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'

import { deleteCourse, fetchCourses } from '@/api/courses'
import { ApiError } from '@/api/client'
import type { CourseSummary } from '@/types/api'
import { formatDateTime } from '@/utils/format'
import PageNav from '@/components/PageNav.vue'

// 课程管理页：课程列表 + 完成度三格 + 入口（传课件/补步骤、配学生）+ 删除
// 完成度三格的数据直接来自列表接口的 slide_count/step_count/student_count
// （S5 起后端摘要把数字算好，前端不再为每门课单独发详情请求，N+1 已消）
// 删除是危险操作：前端 ElMessageBox 二次确认，后端级联删除兜底
const router = useRouter()
const courses = ref<CourseSummary[]>([])
const loading = ref(true)
const loadFailed = ref(false)

onMounted(load)

async function load(): Promise<void> {
  loading.value = true
  loadFailed.value = false
  try {
    courses.value = await fetchCourses()
  } catch {
    loadFailed.value = true
  } finally {
    loading.value = false
  }
}

async function onDelete(c: CourseSummary): Promise<void> {
  const confirmed = await ElMessageBox.confirm(
    `「${c.title}」的学生名单、全部试讲记录和课件将被一并删除，不可恢复。`,
    '删除课程',
    { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' },
  ).catch(() => false)
  if (!confirmed) return

  try {
    await deleteCourse(c.id)
    ElMessage.success('课程已删除')
    await load()
  } catch (e) {
    ElMessage.error(e instanceof ApiError ? e.message : '删除失败')
  }
}
</script>

<template>
  <div class="page page--list" v-loading="loading">
    <PageNav back-to="/" back-label="返回工作台" current="课程管理" />

    <div class="page-head">
      <h1 class="page-title">课程管理</h1>
      <el-button type="primary" @click="router.push({ name: 'course-create' })">新建课程</el-button>
    </div>

    <!-- 加载中：3 行骨架占位 -->
    <div v-if="loading" class="course-list">
      <div v-for="i in 3" :key="i" class="skeleton course-list__skeleton" />
    </div>

    <div v-else-if="loadFailed" class="empty-state">
      <p class="empty-state__text">课程列表加载失败</p>
      <p class="empty-state__hint">请确认后端已启动（导航栏状态点应为在线）</p>
      <el-button class="empty-state__action" size="small" @click="load">重试</el-button>
    </div>

    <div v-else-if="courses.length === 0" class="empty-state">
      <p class="empty-state__text">还没有课程</p>
      <p class="empty-state__hint">点右上角「新建课程」创建第一门课</p>
    </div>

    <TransitionGroup v-else name="list-item" appear tag="div" class="course-list">
      <div
        v-for="(c, i) in courses"
        :key="c.id"
        :style="{ '--i': i }"
        class="panel panel--lift course-card"
      >
        <div class="course-card__info">
          <h3 class="course-card__title">{{ c.title }}</h3>
          <p class="course-card__meta">
            <span v-if="c.subject">{{ c.subject }}</span>
            <span v-if="c.grade">{{ c.grade }}</span>
            <span>创建于 {{ formatDateTime(c.created_at) }}</span>
          </p>
        </div>

        <div class="course-card__side">
          <!-- 完成度三格：哪一步缺什么一眼看清，点格子直接去补 -->
          <div class="course-card__metrics">
            <button
              type="button"
              class="course-card__cell"
              @click="router.push({ name: 'slide-upload', params: { courseId: c.id } })"
            >
              <span class="course-card__cell-label">课件</span>
              <span
                class="course-card__cell-value"
                :class="{ 'is-missing': c.slide_count === 0 }"
              >
                {{ c.slide_count === 0 ? '缺' : c.slide_count }}
              </span>
            </button>
            <button
              type="button"
              class="course-card__cell"
              @click="router.push({ name: 'slide-upload', params: { courseId: c.id } })"
            >
              <span class="course-card__cell-label">步骤</span>
              <span
                class="course-card__cell-value"
                :class="{ 'is-missing': c.step_count === 0 }"
              >
                {{ c.step_count === 0 ? '缺' : c.step_count }}
              </span>
            </button>
            <button
              type="button"
              class="course-card__cell"
              @click="router.push({ name: 'student-config', params: { courseId: c.id } })"
            >
              <span class="course-card__cell-label">学生</span>
              <span
                class="course-card__cell-value"
                :class="{ 'is-missing': c.student_count < 3 }"
              >
                {{ c.student_count < 3 ? '缺' : c.student_count }}
              </span>
            </button>
          </div>

          <div class="course-card__actions">
            <el-button size="small" @click="router.push({ name: 'slide-upload', params: { courseId: c.id } })">
              课件 / 步骤
            </el-button>
            <el-button size="small" @click="router.push({ name: 'student-config', params: { courseId: c.id } })">
              配置学生
            </el-button>
            <el-button size="small" type="danger" plain @click="onDelete(c)">删除</el-button>
          </div>
        </div>
      </div>
    </TransitionGroup>
  </div>
</template>

<style scoped>
/* .page / .page-head / .page-title 已提升到 theme.css 全局 */

.course-list {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}

.course-list__skeleton {
  height: 76px;
}

/* 课程行：左信息（可伸缩） + 右「完成度 + 操作」（按内容定宽） */
.course-card {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--sp-4);
  padding: var(--sp-4) var(--sp-5);
}

.course-card__title {
  font-size: var(--font-size-body);
  font-weight: 500;
}

.course-card__meta {
  margin-top: var(--sp-1);
  display: flex;
  gap: var(--sp-3);
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.course-card__side {
  display: flex;
  align-items: center;
  gap: var(--sp-5);
}

/* 完成度三格：label 12 aux + value 14 等宽；缺的那格用红字「缺」 */
.course-card__metrics {
  display: grid;
  grid-template-columns: repeat(3, auto);
  gap: var(--sp-5);
}

.course-card__cell {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  padding: 4px 8px;
  border: none;
  border-radius: var(--radius-control);
  background: none;
  font: inherit;
  cursor: pointer;
  transition: background-color var(--dur-hover) var(--ease-page);
}

.course-card__cell:hover {
  background: var(--bg-hover);
}

.course-card__cell-label {
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.course-card__cell-value {
  font-size: var(--font-size-body);
  color: var(--text-primary);
  font-variant-numeric: tabular-nums;
}

.course-card__cell-value.is-missing {
  color: var(--red);
}

.course-card__actions {
  display: flex;
  gap: var(--sp-2);
  flex-shrink: 0;
}

/* 窄屏：操作组换行，不挤掉课程标题 */
@media (max-width: 1024px) {
  .course-card {
    grid-template-columns: 1fr;
  }

  .course-card__side {
    flex-wrap: wrap;
    justify-content: space-between;
    gap: var(--sp-3);
  }
}

/* 手机：完成度三格撑满一行，操作按钮平分宽度 */
@media (max-width: 760px) {
  .course-card {
    padding: var(--sp-4);
  }

  .course-card__side {
    flex-direction: column;
    align-items: stretch;
    gap: var(--sp-3);
  }

  .course-card__metrics {
    grid-template-columns: repeat(3, 1fr);
    gap: var(--sp-2);
  }

  .course-card__actions {
    flex-wrap: wrap;
    gap: var(--sp-2);
  }

  .course-card__actions .el-button {
    flex: 1 1 auto;
    margin-left: 0;
  }
}
</style>
