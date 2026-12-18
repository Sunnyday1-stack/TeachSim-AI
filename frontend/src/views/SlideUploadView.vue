<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'

import { fetchCourse, generateLessonPlan, saveLessonSteps, uploadSlides } from '@/api/courses'
import { ApiError } from '@/api/client'
import type { Course } from '@/types/api'
import TagListEditor from '@/components/TagListEditor.vue'
import PageNav from '@/components/PageNav.vue'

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

/** HTML 幻灯片按后缀识别：缩略图位置用 iframe 真实渲染（不再是「HTML 页」占位块） */
function isHtmlSlide(path: string): boolean {
  return /\.(html|htm)$/i.test(path)
}

// 课件大图预览（S4）：点缩略图 → 弹窗里按 16:9 放大看，可左右翻页
const slidePreviewVisible = ref(false)
const slidePreviewIndex = ref(0)

function openPreview(i: number): void {
  slidePreviewIndex.value = i
  slidePreviewVisible.value = true
}

function stepPreview(delta: number): void {
  const total = slides.value.length
  if (total === 0) return
  slidePreviewIndex.value = (slidePreviewIndex.value + delta + total) % total
}

const fileInput = ref<HTMLInputElement | null>(null)

// S4：教案上传 → AI 建议步骤。AI 只出建议填进草稿，老师确认后才点「保存步骤」落库
const planFileInput = ref<HTMLInputElement | null>(null)
const generatingPlan = ref(false)
// 预览弹窗（S4 联调反馈）：老师要看教案原文、对照检查 AI 分析是否靠谱
const planPreview = ref<{ steps: string[]; text: string } | null>(null)
const previewVisible = ref(false)

/** 教案文件选择（单文件）：接口把建议返回后直接替换步骤草稿 */
async function onPlanChosen(e: Event): Promise<void> {
  const input = e.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = '' // 允许重复选择同一个文件
  if (!file || !course.value) return

  // 已有步骤时先确认——AI 建议会整份替换草稿，不能悄悄覆盖老师的手工成果
  if (stepsDraft.value.length > 0) {
    try {
      await ElMessageBox.confirm(
        '上传教案后，AI 生成的建议步骤会替换当前编辑中的步骤（尚未保存的修改会丢失）。继续吗？',
        '替换确认',
        { type: 'warning', confirmButtonText: '继续生成', cancelButtonText: '取消' },
      )
    } catch {
      return // 用户点了取消
    }
  }

  generatingPlan.value = true
  try {
    const { steps, text } = await generateLessonPlan(courseId, file)
    // 不直接填草稿——先弹预览：原文 + 建议对照看，老师点「采用」才进草稿
    planPreview.value = { steps, text }
    previewVisible.value = true
  } catch (err) {
    ElMessage.error(err instanceof ApiError ? err.message : 'AI 生成失败')
  } finally {
    generatingPlan.value = false
  }
}

/** 预览弹窗里点「采用建议」：填入步骤草稿（老师仍可在编辑器里继续改） */
function adoptPlan(): void {
  if (!planPreview.value) return
  stepsDraft.value = [...planPreview.value.steps]
  previewVisible.value = false
  ElMessage.success(`已填入 ${planPreview.value.steps.length} 个建议步骤，可继续编辑后保存`)
}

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

/** 保存教学步骤：走 S4 轻量接口，只动步骤一列（不再整包 PUT 课程，避免覆盖别人的字段） */
async function saveSteps(): Promise<void> {
  if (!course.value) return
  if (stepsDraft.value.length === 0) {
    ElMessage.warning('至少保留一个教学步骤')
    return
  }
  savingSteps.value = true
  try {
    course.value = await saveLessonSteps(courseId, [...stepsDraft.value])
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
  <div class="page page--list" v-loading="loading">
    <PageNav
      back-to="/"
      back-label="返回工作台"
      :crumbs="[{ label: '课程管理', to: { name: 'course-list' } }]"
      current="课件与步骤"
    >
      <template #extra>
        <!-- 课件是可选项：不想现在传就直接去配学生，回来再补 -->
        <el-button size="small" text @click="goNext">稍后补，先配学生</el-button>
      </template>
    </PageNav>

    <h1 class="page-title">上传课件</h1>
    <p class="page-sub">{{ course?.title ?? '加载中' }} · 图片将在课堂页作为幻灯片展示</p>

    <!-- 建课流程步骤指示：当前在第 2 步 -->
    <el-steps class="flow-steps" :active="1" align-center finish-status="success">
      <el-step title="课程信息" />
      <el-step title="课件与步骤" />
      <el-step title="学生名单" />
    </el-steps>

    <!-- 本步摘要：老师随时知道这一步已经做了什么、还差什么 -->
    <p class="flow-summary">
      已上传 <strong>{{ slides.length }}</strong> 张课件 · 已保存
      <strong>{{ course?.lesson_steps.length ?? 0 }}</strong> 个教学步骤
    </p>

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

      <!-- 已上传课件缩略图列表：HTML 用 iframe 真实渲染，图片直接展示；点开看大图 -->
      <div v-if="slides.length" class="upload__grid">
        <figure
          v-for="(s, i) in slides"
          :key="s.image_path"
          class="upload__item"
          role="button"
          tabindex="0"
          @click="openPreview(i)"
          @keydown.enter="openPreview(i)"
        >
          <div class="upload__thumb-box">
            <iframe
              v-if="isHtmlSlide(s.image_path)"
              :src="s.image_path"
              :title="s.title"
              class="upload__thumb-frame"
              sandbox="allow-scripts"
              scrolling="no"
              tabindex="-1"
              loading="lazy"
            />
            <img v-else :src="s.image_path" :alt="s.title" class="upload__thumb" />
          </div>
          <figcaption class="upload__caption">第 {{ i + 1 }} 页 · {{ s.title }}</figcaption>
        </figure>
      </div>
      <p v-else class="upload__empty">还没有课件——跳过也能开课，课堂页会降级显示教学步骤卡片</p>
    </div>

    <!-- 教学步骤补编辑 + S4 AI 建议 -->
    <div class="panel page-body">
      <h2 class="page-h2">教学步骤（可选，支持回头补填）</h2>
      <div class="plan-ai">
        <input
          ref="planFileInput"
          type="file"
          class="upload__input"
          accept=".txt,.md,.docx"
          @change="onPlanChosen"
        />
        <el-button
          :loading="generatingPlan"
          :disabled="generatingPlan || loading"
          @click="planFileInput?.click()"
        >
          {{ generatingPlan ? 'AI 分析教案中…（约十几秒）' : '上传教案，AI 生成建议步骤' }}
        </el-button>
        <span class="plan-ai__hint">支持 txt / md / docx，建议填入下方编辑，确认后才保存</span>
      </div>
      <TagListEditor v-model="stepsDraft" placeholder="如：导入 / 新授 / 小结" />
      <div class="page-actions">
        <el-button :loading="savingSteps" :disabled="savingSteps" @click="saveSteps">
          保存步骤
        </el-button>
      </div>
    </div>

    <div class="page-actions page-actions--flow">
      <el-button @click="router.push({ name: 'workbench' })">返回主页</el-button>
      <el-button type="primary" @click="goNext">下一步：配置学生</el-button>
    </div>

    <!-- 教案预览弹窗：原文 + AI 建议对照看（老师检查 AI 分析是否靠谱） -->
    <el-dialog
      v-model="previewVisible"
      title="教案分析预览"
      width="720px"
      top="6vh"
    >
      <div v-if="planPreview" class="plan-preview">
        <div class="plan-preview__col">
          <h3 class="plan-preview__h">教案原文</h3>
          <pre class="plan-preview__text">{{ planPreview.text }}</pre>
        </div>
        <div class="plan-preview__col">
          <h3 class="plan-preview__h">AI 建议步骤（{{ planPreview.steps.length }}）</h3>
          <ol class="plan-preview__steps">
            <li v-for="(s, i) in planPreview.steps" :key="i">{{ s }}</li>
          </ol>
          <p class="plan-preview__hint">不满意可关闭弹窗重新上传教案；采用后仍可编辑</p>
        </div>
      </div>
      <template #footer>
        <el-button @click="previewVisible = false">不采用</el-button>
        <el-button type="primary" @click="adoptPlan">采用建议并填入草稿</el-button>
      </template>
    </el-dialog>

    <!-- 课件大图预览：16:9 放大看，可左右翻页 -->
    <el-dialog
      v-model="slidePreviewVisible"
      :title="`课件预览 · 第 ${slidePreviewIndex + 1} / ${slides.length} 页`"
      width="900px"
      top="5vh"
    >
      <div v-if="slides[slidePreviewIndex]" class="slide-preview">
        <iframe
          v-if="isHtmlSlide(slides[slidePreviewIndex].image_path)"
          :src="slides[slidePreviewIndex].image_path"
          :title="slides[slidePreviewIndex].title"
          class="slide-preview__frame"
          sandbox="allow-scripts"
        />
        <img
          v-else
          :src="slides[slidePreviewIndex].image_path"
          :alt="slides[slidePreviewIndex].title"
          class="slide-preview__img"
        />
        <p class="slide-preview__caption">{{ slides[slidePreviewIndex].title }}</p>
      </div>
      <template #footer>
        <el-button :disabled="slides.length < 2" @click="stepPreview(-1)">上一页</el-button>
        <el-button type="primary" :disabled="slides.length < 2" @click="stepPreview(1)">
          下一页
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
/* .page / .page-title / .page-sub / .page-body / .page-h2 / .page-actions / .flow-steps
   已提升到 theme.css 全局 */

/* 教案预览弹窗：左右两栏对照 */
.plan-preview {
  display: grid;
  grid-template-columns: 1.2fr 1fr;
  gap: var(--sp-5);
}

.plan-preview__h {
  font-size: var(--font-size-body);
  font-weight: 500;
  margin-bottom: var(--sp-2);
}

.plan-preview__text {
  max-height: 420px;
  overflow: auto;
  padding: var(--sp-3);
  border: 1px solid var(--border);
  border-radius: var(--radius-panel);
  background: var(--bg-inset);
  font-family: inherit;
  font-size: var(--font-size-aux);
  line-height: 1.8;
  white-space: pre-wrap;
  word-break: break-word;
}

.plan-preview__steps {
  margin: 0;
  padding-left: 20px;
  line-height: 2;
}

.plan-preview__hint {
  margin-top: var(--sp-3);
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

@media (max-width: 700px) {
  .plan-preview {
    grid-template-columns: 1fr;
  }

  .upload {
    padding: var(--sp-6) var(--sp-4);
  }

  .upload__grid {
    grid-template-columns: repeat(auto-fill, minmax(130px, 1fr));
  }

  .plan-ai {
    flex-wrap: wrap;
  }

  .plan-ai__hint {
    width: 100%;
  }

  .slide-preview__img {
    max-height: 48vh;
  }
}

/* S4：AI 建议步骤入口行 */
.plan-ai {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  margin-bottom: var(--sp-3);
}

.plan-ai__hint {
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.page-actions--flow {
  margin-top: var(--sp-1);
}

/* 本步摘要：数字用金色等宽；负外边距把步骤条和摘要收紧成一组 */
.flow-summary {
  margin: -12px 0 var(--sp-5);
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.flow-summary strong {
  color: var(--gold);
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}

/* ---------- 上传区 ---------- */
.upload {
  position: relative;
  padding: var(--sp-10) var(--sp-6);
  border: var(--empty-border);
  border-radius: var(--radius-panel);
  text-align: center;
  cursor: pointer;
  transition: border-color var(--dur-hover) var(--ease-page);
}

.upload:hover,
.upload:focus-visible {
  border-color: var(--gold); /* 零阴影原则：交互反馈只描边 */
  outline: none;
}

.upload__input {
  display: none;
}

.upload__main {
  color: var(--text-primary);
}

.upload__hint {
  margin-top: 6px;
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.upload__empty {
  margin-top: var(--sp-4);
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.upload__grid {
  margin-top: var(--sp-5);
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: var(--sp-3);
}

.upload__item {
  margin: 0;
  border: 1px solid var(--border);
  border-radius: var(--radius-panel);
  overflow: hidden;
  background: var(--bg-surface);
  cursor: pointer;
  transition: border-color var(--dur-hover) var(--ease-page);
}

.upload__item:hover,
.upload__item:focus-visible {
  border-color: var(--gold);
  outline: none;
}

/* 缩略图容器：16:9 + 溢出裁剪。HTML 用 2 倍尺寸渲染再缩一半，内容才清晰。
   课件本身是白底，保留白底才能看清内容——外圈留 4px --screen 衬边，做成「投影幕」 */
.upload__thumb-box {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 9;
  overflow: hidden;
  padding: 4px;
  background: var(--screen);
}

.upload__thumb-frame {
  width: 200%;
  height: 200%;
  border: none;
  background: #fff;
  transform: scale(0.5);
  transform-origin: top left;
  pointer-events: none; /* 点缩略图是打开预览，不让 iframe 吃掉点击 */
}

.upload__thumb {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  background: #fff;
}

.slide-preview__frame {
  width: 100%;
  aspect-ratio: 16 / 9;
  border: 1px solid var(--border-strong);
  background: #fff;
}

.slide-preview__img {
  width: 100%;
  max-height: 70vh;
  object-fit: contain;
  display: block;
}

.slide-preview__caption {
  margin-top: var(--sp-2);
  text-align: center;
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.upload__caption {
  padding: 6px 8px;
  font-size: var(--font-size-aux);
  color: var(--text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
