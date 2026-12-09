<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'

import { deleteCourse, fetchCourses } from '@/api/courses'
import { ApiError } from '@/api/client'
import type { CourseSummary } from '@/types/api'
import { formatDateTime } from '@/utils/format'

// 课程管理页（S3 增补）：课程列表 + 入口（传课件/补步骤、配学生）+ 删除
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
  <div class="page" v-loading="loading">
    <div class="page-head">
      <h1 class="page-title">课程管理</h1>
      <el-button type="primary" @click="router.push({ name: 'course-create' })">新建课程</el-button>
    </div>

    <div v-if="loadFailed" class="panel course-list__empty">
      <p class="course-list__empty-text">课程列表加载失败</p>
      <p class="course-list__empty-hint">请确认后端已启动（导航栏状态点应为在线）</p>
    </div>

    <div v-else-if="!loading && courses.length === 0" class="panel course-list__empty">
      <p class="course-list__empty-text">还没有课程</p>
      <p class="course-list__empty-hint">点右上角「新建课程」创建第一门课</p>
    </div>

    <TransitionGroup v-else name="list-item" appear tag="div" class="course-list">
      <div v-for="(c, i) in courses" :key="c.id" :style="{ '--i': i }" class="panel course-card">
        <div class="course-card__info">
          <h3 class="course-card__title">{{ c.title }}</h3>
          <p class="course-card__meta">
            <span v-if="c.subject">{{ c.subject }}</span>
            <span v-if="c.grade">{{ c.grade }}</span>
            <span>{{ c.student_count }} 名学生</span>
            <span>创建于 {{ formatDateTime(c.created_at) }}</span>
          </p>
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
    </TransitionGroup>
  </div>
</template>

<style scoped>
.page {
  max-width: 880px;
  margin: 0 auto;
  padding: 48px 24px 64px;
}

.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 24px;
}

.page-title {
  font-size: var(--font-size-h1);
  font-weight: 500;
}

.course-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.course-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 20px;
}

.course-card__title {
  font-size: var(--font-size-body);
  font-weight: 500;
}

.course-card__meta {
  margin-top: 4px;
  display: flex;
  gap: 12px;
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

.course-card__actions {
  display: flex;
  gap: 8px;
  flex-shrink: 0;
}

.course-list__empty {
  padding: 48px 24px;
  text-align: center;
}

.course-list__empty-text {
  color: var(--ink-600);
}

.course-list__empty-hint {
  margin-top: 4px;
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

@media (max-width: 720px) {
  .course-card {
    flex-direction: column;
    align-items: flex-start;
  }
}
</style>
