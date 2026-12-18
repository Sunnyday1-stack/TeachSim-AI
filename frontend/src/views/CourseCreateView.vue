<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { createCourse } from '@/api/courses'
import type { CourseCreateInput } from '@/types/api'
import TagListEditor from '@/components/TagListEditor.vue'
import PageNav from '@/components/PageNav.vue'

// 课程创建：提交 → 跳课件上传页（可跳过）→ 学生配置页；课件属备课材料，建课后独立一步
const router = useRouter()
const creating = ref(false)

// 课堂模式（S4 前端演示级）：后端 CourseCreate 还没有 mode 字段，
// 所以先存在浏览器 localStorage，课堂页读它切换提示语和徽标——不假装后端已支持
const mode = ref<'normal' | 'language'>('normal')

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

/** 一键填入示例课程：现场演示/评委试用时不用逐字敲，主题对齐 test_assets 的教案与课件 */
function fillDemo(): void {
  form.title = '光的直线传播'
  form.subject = '物理'
  form.grade = '初二'
  form.duration_minutes = 10
  form.objectives = ['理解光沿直线传播', '能用实例解释影子的形成']
  form.concepts = ['光的直线传播']
  form.lesson_steps = ['导入：从影子现象引入', '新授：光的直线传播条件', '小结：生活中的直线传播实例']
}

async function submit(): Promise<void> {
  if (!form.title.trim()) {
    ElMessage.warning('请填写课程名称')
    return
  }
  creating.value = true
  try {
    const course = await createCourse(form)
    // 课堂模式存本地：key 带课程 id，换课程互不干扰
    localStorage.setItem(`teachsim:mode:${course.id}`, mode.value)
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
  <div class="page page--form">
    <PageNav
      back-to="/"
      back-label="返回工作台"
      :crumbs="[{ label: '课程管理', to: { name: 'course-list' } }]"
      current="新建课程"
    />

    <h1 class="page-title">新建课程</h1>

    <!-- 建课流程步骤指示：当前在第 1 步（和课件页、学生页对齐，三步一眼看清） -->
    <el-steps class="flow-steps" :active="0" align-center finish-status="success">
      <el-step title="课程信息" />
      <el-step title="课件与步骤" />
      <el-step title="学生名单" />
    </el-steps>

    <div class="panel page-body">
      <el-form class="course-form" label-width="88px" label-position="left">
        <el-form-item label="课程名称" required>
          <el-input v-model="form.title" placeholder="如：光的直线传播" maxlength="200" />
        </el-form-item>
        <el-form-item label="课堂模式">
          <el-radio-group v-model="mode">
            <el-radio-button value="normal">常规课堂</el-radio-button>
            <el-radio-button value="language">语言课堂</el-radio-button>
          </el-radio-group>
          <span class="page-unit">
            {{
              mode === 'language'
                ? '听说对练：课堂页提示语切换为目标语言（前端演示，后端暂未区分）'
                : '讲授 + 提问：按知识点触发学生回应'
            }}
          </span>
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
        <!-- 演示辅助：一键填入示例，配合 test_assets 的《光的直线传播》教案与课件 -->
        <el-button class="course-create__demo" text type="primary" @click="fillDemo">
          填入示例（物理 · 光的直线传播）
        </el-button>
        <!-- 显式跳转而不是 router.back()：直接敲 URL 进来时没有历史栈，back() 会停在原地 -->
        <el-button @click="router.push({ name: 'course-list' })">取消</el-button>
        <el-button type="primary" :loading="creating" @click="submit">创建课程</el-button>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* .page / .page-title / .page-body / .page-hint / .page-actions / .flow-steps 已提升到 theme.css 全局 */

/* 表单行距 20px：比 EP 默认 18px 松一点，标签和输入框更容易对上视线 */
.course-form :deep(.el-form-item) {
  margin-bottom: var(--sp-5);
}

.page-unit {
  margin-left: var(--sp-2);
  color: var(--text-aux);
}

/* 演示按钮靠左，取消/创建留在右侧 */
.course-create__demo {
  margin-right: auto;
}

/* 手机：表单标签改在输入框上方，输入区拿到整行宽度 */
@media (max-width: 560px) {
  .course-form :deep(.el-form-item) {
    flex-direction: column;
    align-items: stretch;
    margin-bottom: var(--sp-4);
  }

  .course-form :deep(.el-form-item__label) {
    width: auto !important;
    justify-content: flex-start;
    margin-bottom: 4px;
  }

  .course-form :deep(.el-form-item__content) {
    margin-left: 0 !important;
  }

  .course-form :deep(.el-input-number),
  .course-form :deep(.el-select) {
    width: 100%;
  }

  .course-create__demo {
    flex-basis: 100%;
    margin-right: 0;
    justify-content: flex-start;
  }
}
</style>
