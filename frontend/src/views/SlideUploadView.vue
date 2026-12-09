<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { fetchCourse, updateCourse, uploadSlides } from '@/api/courses'
import { ApiError } from '@/api/client'
import type { Course } from '@/types/api'
import TagListEditor from '@/components/TagListEditor.vue'

// 课件上传页（S3）：建课 → 传课件（可跳过 + 可补教学步骤）→ 学生配置
// 课件属备课材料，走独立上传接口；教学步骤支持回头补编辑（修「漏填无法补」的 UX 缺口）
const route = useRoute()
const router = useRouter()
const courseId = Number(route.params.courseId)

const course = ref<Course | null>(null)
const loading = ref(true)
const uploading = ref(false)
const savingSteps = ref(false)

// 教学步骤的可编辑副本：加载后整体拷贝，保存时随其余字段一起 PUT 全量覆盖
const stepsDraft = ref<string[]>([])

const slides = computed(() => course.value?.slides ?? [])
const SLIDE_MAX_COUNT = 30

/** HTML 幻灯片按后缀识别：缩略图位置显示占位块（课堂页用 iframe 渲染） */
function isHtmlSlide(path: string): boolean {
  return /\.(html|htm)$/i.test(path)
}

const fileInput = ref<HTMLInputElement | null>(null)

onMounted(async () => {
  try {
    course.value = await fetchCourse(courseId)
    stepsDraft.value = [...course.value.lesson_steps]
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '课程加载失败')
  } finally {
    loading.value = false
  }
})

function pickFiles(): void {
  fileInput.value?.click()
}

async function onFilesChosen(e: Event): Promise<void> {
  const input = e.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = '' // 允许重复选择同一批文件：先清空 value 再处理
  if (files.length === 0 || !course.value) return

  if (slides.value.length + files.length > SLIDE_MAX_COUNT) {
    ElMessage.warning(`课件总数不能超过 ${SLIDE_MAX_COUNT} 张（已有 ${slides.value.length} 张）`)
    return
  }

  uploading.value = true
  try {
    course.value = await uploadSlides(courseId, files)
    ElMessage.success(`已上传 ${files.length} 张课件`)
  } catch (err) {
    ElMessage.error(err instanceof ApiError ? err.message : '上传失败')
  } finally {
    uploading.value = false
  }
}

/** 补编辑教学步骤：PUT 全量覆盖（其余字段取加载时的原值，不丢数据） */
async function saveSteps(): Promise<void> {
  if (!course.value) return
  savingSteps.value = true
  try {
    const c = course.value
    course.value = await updateCourse(courseId, {
      title: c.title,
      subject: c.subject,
      grade: c.grade,
      duration_minutes: c.duration_minutes,
      objectives: c.objectives,
      concepts: c.concepts,
      lesson_steps: [...stepsDraft.value],
    })
    ElMessage.success('教学步骤已保存')
  } catch (err) {
    ElMessage.error(err instanceof ApiError ? err.message : '保存失败')
  } finally {
    savingSteps.value = false
  }
}

function goNext(): void {
  router.push({ name: 'student-config', params: { courseId } })
}
</script>

<template>
  <div class="page" v-loading="loading">
    <h1 class="page-title">上传课件</h1>
    <p class="page-sub">{{ course?.title ?? '加载中' }} · 图片将在课堂页作为幻灯片展示</p>

    <!-- 上传区 -->
    <div class="panel page-body">
      <div
        class="upload"
        role="button"
        tabindex="0"
        @click="pickFiles"
        @keydown.enter="pickFiles"
      >
        <input
          ref="fileInput"
          type="file"
          class="upload__input"
          multiple
          accept=".png,.jpg,.jpeg,.webp,.html,.htm"
          @change="onFilesChosen"
        />
        <p class="upload__main">{{ uploading ? '正在上传…' : '点击选择课件（可多选）' }}</p>
        <p class="upload__hint">
          支持 png / jpg / jpeg / webp / html（HTML 一页一个文件）· 单张 ≤ 5MB · 共
          {{ slides.length }} / {{ SLIDE_MAX_COUNT }} 张
        </p>
      </div>

      <!-- 已上传课件缩略图列表 -->
      <div v-if="slides.length" class="upload__grid">
        <figure v-for="(s, i) in slides" :key="s.image_path" class="upload__item">
          <img
            v-if="!isHtmlSlide(s.image_path)"
            :src="s.image_path"
            :alt="s.title"
            class="upload__thumb"
          />
          <div v-else class="upload__thumb upload__thumb--html">HTML 页</div>
          <figcaption class="upload__caption">第 {{ i + 1 }} 页 · {{ s.title }}</figcaption>
        </figure>
      </div>
      <p v-else class="upload__empty">还没有课件——跳过也能开课，课堂页会降级显示教学步骤卡片</p>
    </div>

    <!-- 教学步骤补编辑 -->
    <div class="panel page-body">
      <h2 class="page-h2">教学步骤（可选，支持回头补填）</h2>
      <TagListEditor v-model="stepsDraft" placeholder="如：导入 / 新授 / 小结" />
      <div class="page-actions">
        <el-button :loading="savingSteps" :disabled="savingSteps" @click="saveSteps">
          保存步骤
        </el-button>
      </div>
    </div>

    <div class="page-actions page-actions--flow">
      <el-button @click="router.push({ name: 'workbench' })">返回工作台</el-button>
      <el-button type="primary" @click="goNext">下一步：配置学生</el-button>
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
  margin-bottom: 8px;
}

.page-sub {
  font-size: var(--font-size-aux);
  color: var(--ink-400);
  margin-bottom: 24px;
}

.page-body {
  padding: 24px;
  margin-bottom: 20px;
}

.page-h2 {
  font-size: var(--font-size-body);
  font-weight: 500;
  margin-bottom: 12px;
}

.page-actions {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  margin-top: 24px;
}

.page-actions--flow {
  margin-top: 4px;
}

/* ---------- 上传区 ---------- */
.upload {
  position: relative;
  padding: 40px 24px;
  border: 1px dashed var(--border);
  border-radius: var(--radius-panel);
  text-align: center;
  cursor: pointer;
  transition: border-color var(--duration-hover);
}

.upload:hover,
.upload:focus-visible {
  border-color: var(--gold-600); /* 零阴影原则：交互反馈只描边 */
  outline: none;
}

.upload__input {
  display: none;
}

.upload__main {
  color: var(--ink-900);
}

.upload__hint {
  margin-top: 6px;
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

.upload__empty {
  margin-top: 16px;
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

.upload__grid {
  margin-top: 20px;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 12px;
}

.upload__item {
  margin: 0;
  border: 1px solid var(--border);
  border-radius: var(--radius-panel);
  overflow: hidden;
  background: var(--bg-subtle);
}

.upload__thumb {
  width: 100%;
  aspect-ratio: 16 / 9;
  object-fit: cover;
  display: block;
}

.upload__thumb--html {
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--ink-400);
  font-size: var(--font-size-aux);
  letter-spacing: 0.08em;
}

.upload__caption {
  padding: 6px 8px;
  font-size: var(--font-size-aux);
  color: var(--ink-600);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
