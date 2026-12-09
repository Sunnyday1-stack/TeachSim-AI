<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { createCourse } from '@/api/courses'
import type { CourseCreateInput } from '@/types/api'
import TagListEditor from '@/components/TagListEditor.vue'

// 课程创建：提交 → 跳课件上传页（可跳过）→ 学生配置页；课件属备课材料，建课后独立一步
const router = useRouter()
const creating = ref(false)

// reactive 而不是 ref：整个表单是一个对象，reactive 让模板里不用到处 .value
const form = reactive<CourseCreateInput>({
  title: '',
  subject: '',
  grade: '',
  duration_minutes: 10,
  objectives: [],
  concepts: [],
  lesson_steps: [],
  students: [], // 固定空名单——学生配置页负责
})

async function submit(): Promise<void> {
  if (!form.title.trim()) {
    ElMessage.warning('请填写课程名称')
    return
  }
  creating.value = true
  try {
    const course = await createCourse(form)
    ElMessage.success('课程已创建，可上传课件（可跳过）')
    router.push({ name: 'slide-upload', params: { courseId: course.id } })
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '创建失败')
  } finally {
    creating.value = false
  }
}
</script>

<template>
  <div class="page">
    <h1 class="page-title">新建课程</h1>

    <div class="panel page-body">
      <el-form label-width="96px" label-position="left">
        <el-form-item label="课程名称" required>
          <el-input v-model="form.title" placeholder="如：光的直线传播" maxlength="200" />
        </el-form-item>
        <el-form-item label="学科">
          <el-input v-model="form.subject" placeholder="如：物理" maxlength="50" />
        </el-form-item>
        <el-form-item label="年级">
          <el-input v-model="form.grade" placeholder="如：初二" maxlength="50" />
        </el-form-item>
        <el-form-item label="预计时长">
          <el-input-number v-model="form.duration_minutes" :min="1" :max="120" />
          <span class="page-unit">分钟</span>
        </el-form-item>

        <el-form-item label="教学目标">
          <TagListEditor v-model="form.objectives" placeholder="如：理解光沿直线传播" />
        </el-form-item>
        <el-form-item label="知识点">
          <TagListEditor v-model="form.concepts" placeholder="如：光的直线传播（逐字原文，影响匹配）" />
        </el-form-item>
        <el-form-item label="教学步骤">
          <TagListEditor v-model="form.lesson_steps" placeholder="如：导入 / 新授 / 小结" />
        </el-form-item>
      </el-form>

      <p class="page-hint">
        知识点请填写将在课堂话术中出现的逐字原文——触发匹配用的是子串匹配，措辞差一个字就匹配不上
      </p>

      <div class="page-actions">
        <el-button @click="router.back()">取消</el-button>
        <el-button type="primary" :loading="creating" @click="submit">创建课程</el-button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 720px;
  margin: 0 auto;
  padding: 48px 24px 64px;
}

.page-title {
  font-size: var(--font-size-h1);
  font-weight: 500;
  margin-bottom: 24px;
}

.page-body {
  padding: 32px;
}

.page-unit {
  margin-left: 8px;
  color: var(--ink-400);
}

.page-hint {
  margin-top: 8px;
  padding: 12px 16px;
  background: var(--bg-subtle);
  border-radius: var(--radius-panel);
  font-size: var(--font-size-aux);
  color: var(--ink-600);
}

.page-actions {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  margin-top: 24px;
}
</style>
