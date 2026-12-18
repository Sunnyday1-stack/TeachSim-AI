<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'

import { fetchCourse, replaceStudents } from '@/api/courses'
import { createPreset, deletePreset, fetchPresets } from '@/api/presets'
import { createSession } from '@/api/sessions'
import type {
  Course,
  KnowledgeLevel,
  Level3,
  StudentPreset,
  StudentProfileInput,
} from '@/types/api'
import TagListEditor from '@/components/TagListEditor.vue'
import PageNav from '@/components/PageNav.vue'

// 学生配置页：3-5 人名单（后端 replaceStudents 强制校验）→ 保存并开课
// S5 学生智能体：每位学生可写「人设提示词」，右侧/上方预设库可按低/中/高三档导入或存为预设
const route = useRoute()
const router = useRouter()
const courseId = Number(route.params.courseId)

const course = ref<Course | null>(null)
const loading = ref(true)
const saving = ref(false)

// 编辑态的名单拷贝：从 course.students 转成入参形状（去掉 id/course_id）
const roster = ref<StudentProfileInput[]>([])

// ---------- 预设学生库（S5）：全局资源，按知识水平分三档 ----------
const presets = ref<StudentPreset[]>([])
const presetsLoading = ref(true)
const presetsFailed = ref(false)

const KNOWLEDGE_OPTIONS: { value: KnowledgeLevel; label: string }[] = [
  { value: 'beginner', label: '初级（凭直觉作答）' },
  { value: 'intermediate', label: '中级（能正确复述）' },
  { value: 'advanced', label: '高级（理解 + 追问）' },
]

// 预设库分组：低 / 中 / 高 三档（标签直接取自 knowledge_level）
const KNOWLEDGE_GROUPS: { level: KnowledgeLevel; label: string }[] = [
  { level: 'beginner', label: '低水平' },
  { level: 'intermediate', label: '中水平' },
  { level: 'advanced', label: '高水平' },
]

const presetGroups = computed(() =>
  KNOWLEDGE_GROUPS.map((g) => ({
    ...g,
    items: presets.value.filter((p) => p.knowledge_level === g.level),
  })),
)

const LEVEL_OPTIONS: { value: Level3; label: string }[] = [
  { value: 'low', label: '低' },
  { value: 'medium', label: '中' },
  { value: 'high', label: '高' },
]

onMounted(async () => {
  // 名单和预设库互不强依赖：并发加载，一路失败不拖垮另一路
  const presetsPromise = loadPresets()
  try {
    course.value = await fetchCourse(courseId)
    roster.value = course.value.students.map((s) => ({
      name: s.name,
      knowledge_level: s.knowledge_level,
      participation: s.participation,
      questioning: s.questioning,
      personality_tags: [...s.personality_tags],
      persona_prompt: s.persona_prompt,
    }))
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '课程加载失败')
  } finally {
    loading.value = false
  }
  await presetsPromise
})

async function loadPresets(): Promise<void> {
  presetsLoading.value = true
  presetsFailed.value = false
  try {
    presets.value = await fetchPresets()
  } catch {
    presetsFailed.value = true
  } finally {
    presetsLoading.value = false
  }
}

function addStudent(): void {
  if (roster.value.length >= 5) {
    ElMessage.warning('最多 5 名学生')
    return
  }
  roster.value.push({
    name: '',
    knowledge_level: 'beginner',
    participation: 'medium',
    questioning: 'medium',
    personality_tags: [],
    persona_prompt: '',
  })
}

/** 从预设库导入：把预设的档案 + 人设拷进名单（不带 preset 的 id，它是课程内学生） */
function importPreset(preset: StudentPreset): void {
  if (roster.value.length >= 5) {
    ElMessage.warning('最多 5 名学生，请先移除一位再导入预设')
    return
  }
  roster.value.push({
    name: preset.name,
    knowledge_level: preset.knowledge_level,
    participation: preset.participation,
    questioning: preset.questioning,
    personality_tags: [...preset.personality_tags],
    persona_prompt: preset.persona_prompt,
  })
  ElMessage.success(`已导入预设「${preset.name}」`)
}

/** 把名单里调好的学生存为预设，方便下次建课复用 */
async function saveAsPreset(student: StudentProfileInput): Promise<void> {
  const name = student.name.trim()
  if (!name) {
    ElMessage.warning('先给这位学生起个名字，再存为预设')
    return
  }
  try {
    await createPreset({
      name,
      knowledge_level: student.knowledge_level,
      participation: student.participation,
      questioning: student.questioning,
      personality_tags: [...student.personality_tags],
      persona_prompt: student.persona_prompt,
    })
    ElMessage.success(`已把「${name}」存为预设`)
    await loadPresets()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '存为预设失败')
  }
}

/** 删除预设（二次确认；不影响名单里已导入的学生） */
async function removePreset(preset: StudentPreset): Promise<void> {
  const ok = await ElMessageBox.confirm(
    `删除预设「${preset.name}」？已导入名单的学生不受影响。`,
    '删除预设',
    { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' },
  ).catch(() => false)
  if (!ok) return

  try {
    await deletePreset(preset.id)
    ElMessage.success('预设已删除')
    await loadPresets()
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '删除预设失败')
  }
}

function removeStudent(index: number): void {
  // 编辑区允许删到 0（S4 联调反馈：删不掉最后一个学生反人类）；
  // 真正的 3-5 人校验在保存时做——校验住在离事实最近的一层，编辑区不设卡
  roster.value.splice(index, 1)
}

/** 校验 + 提交名单。返回是否成功，供「开课」复用 */
async function saveRoster(): Promise<boolean> {
  if (roster.value.length < 3 || roster.value.length > 5) {
    ElMessage.warning('学生数量必须 3-5 名')
    return false
  }
  const emptyIndex = roster.value.findIndex((s) => !s.name.trim())
  if (emptyIndex !== -1) {
    ElMessage.warning(`第 ${emptyIndex + 1} 名学生还没有名字`)
    return false
  }
  try {
    await replaceStudents(courseId, roster.value)
    return true
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '保存失败')
    return false
  }
}

async function saveOnly(): Promise<void> {
  saving.value = true
  const ok = await saveRoster()
  saving.value = false
  if (ok) ElMessage.success('名单已保存')
}

/** 保存名单 → 创建会话 → 进课堂页（两步合一时要在同一份名单上连续操作） */
async function startLesson(): Promise<void> {
  saving.value = true
  try {
    const ok = await saveRoster()
    if (!ok) return
    const session = await createSession(courseId)
    ElMessage.success('试讲已创建')
    router.push({ name: 'classroom', params: { sessionId: session.id } })
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '开课失败')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="page page--form" v-loading="loading">
    <PageNav
      :back-to="{ name: 'slide-upload', params: { courseId } }"
      back-label="上一步：课件与步骤"
      :crumbs="[{ label: '课程管理', to: { name: 'course-list' } }]"
      current="学生名单"
    >
      <template #extra>
        <el-button size="small" text @click="router.push({ name: 'workbench' })">返回主页</el-button>
      </template>
    </PageNav>

    <h1 class="page-title">学生配置</h1>
    <p v-if="course" class="page-sub">{{ course.title }}</p>

    <!-- 建课流程步骤指示：当前在第 3 步 -->
    <el-steps class="flow-steps" :active="2" align-center finish-status="success">
      <el-step title="课程信息" />
      <el-step title="课件与步骤" />
      <el-step title="学生名单" />
    </el-steps>

    <!-- 本步摘要：3-5 人的硬约束直接摆在眼前，不用等到保存才报错 -->
    <p class="flow-summary">
      名单 <strong>{{ roster.length }}</strong> / 5 人 · 开课至少需要 3 人
    </p>

    <!-- 预设学生库（S5）：按低/中/高三档分组，一键导入名单 -->
    <section class="panel preset-panel">
      <div class="preset-panel__head">
        <h2 class="page-h2">预设学生库</h2>
        <span class="preset-panel__hint">点「导入」加入名单；调好的学生可「存为预设」复用</span>
      </div>

      <p v-if="presetsLoading" class="preset-panel__empty">预设加载中…</p>
      <div v-else-if="presetsFailed" class="preset-panel__empty">
        预设加载失败
        <el-button size="small" text @click="loadPresets">重试</el-button>
      </div>
      <p v-else-if="presets.length === 0" class="preset-panel__empty">还没有预设学生</p>
      <div v-else class="preset-groups">
        <div v-for="group in presetGroups" :key="group.level" class="preset-group">
          <span class="preset-group__label">{{ group.label }}</span>
          <div class="preset-group__items">
            <div v-if="group.items.length === 0" class="preset-group__none">暂无</div>
            <div v-for="p in group.items" :key="p.id" class="preset-item">
              <div class="preset-item__info">
                <span class="preset-item__name">{{ p.name }}</span>
                <span v-for="t in p.personality_tags" :key="t" class="preset-item__tag">{{ t }}</span>
                <p class="preset-item__persona">{{ p.persona_prompt || '（无自定义人设，按档案自动设定）' }}</p>
              </div>
              <div class="preset-item__actions">
                <el-button size="small" @click="importPreset(p)">导入</el-button>
                <el-button size="small" text type="danger" @click="removePreset(p)">删除</el-button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <div class="page-body roster">
      <!-- 名单删空后的空态：给一个明确的引导而不是无声空白 -->
      <div v-if="roster.length === 0" class="roster-empty">
        <p>名单已清空</p>
        <p class="roster-empty__hint">试讲课堂需要 3-5 名学生，请点击下方按钮添加</p>
      </div>
      <div
        v-for="(student, i) in roster"
        :key="i"
        class="panel student-card"
      >
        <div class="student-card__head">
          <span class="student-card__index">{{ i + 1 }}</span>
          <el-input
            v-model="student.name"
            class="student-card__name"
            placeholder="学生姓名"
            maxlength="50"
          />
          <el-button text size="small" @click="saveAsPreset(student)">存为预设</el-button>
          <el-button text type="danger" @click="removeStudent(i)">移除</el-button>
        </div>

        <div class="student-card__grid">
          <div class="student-card__field">
            <label>知识水平</label>
            <el-select v-model="student.knowledge_level">
              <el-option
                v-for="opt in KNOWLEDGE_OPTIONS"
                :key="opt.value"
                :value="opt.value"
                :label="opt.label"
              />
            </el-select>
          </div>
          <div class="student-card__field">
            <label>参与度</label>
            <el-select v-model="student.participation">
              <el-option
                v-for="opt in LEVEL_OPTIONS"
                :key="opt.value"
                :value="opt.value"
                :label="opt.label"
              />
            </el-select>
          </div>
          <div class="student-card__field">
            <label>提问倾向</label>
            <el-select v-model="student.questioning">
              <el-option
                v-for="opt in LEVEL_OPTIONS"
                :key="opt.value"
                :value="opt.value"
                :label="opt.label"
              />
            </el-select>
          </div>
        </div>

        <div class="student-card__tags">
          <label>性格标签</label>
          <TagListEditor
            v-model="student.personality_tags"
            placeholder="如：curious / shy"
          />
        </div>

        <!-- S5 学生智能体：人设提示词（只影响说话风格，不影响调度与输出格式） -->
        <div class="student-card__persona">
          <label>人设提示词（可选）</label>
          <el-input
            v-model="student.persona_prompt"
            type="textarea"
            :rows="2"
            maxlength="1000"
            show-word-limit
            placeholder="描述这位学生怎么说话，如「你爱用生活例子解释问题，说话有点急」；留空则按档案自动设定"
          />
        </div>
      </div>

      <el-button
        class="page-add"
        :disabled="roster.length >= 5"
        @click="addStudent"
      >
        + 添加学生（{{ roster.length }}/5）
      </el-button>
      <p class="page-hint">编辑时可自由增删，保存时名单需 3-5 人（少于 3 人会保存失败）</p>

      <div class="page-actions">
        <el-button :loading="saving" @click="saveOnly">仅保存名单</el-button>
        <el-button type="primary" :loading="saving" @click="startLesson">
          保存并开始试讲
        </el-button>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* .page / .page-title / .page-sub / .page-body / .page-hint / .page-actions / .flow-steps
   已提升到 theme.css 全局 */

/* 名单删空后的空态 */
.roster-empty {
  padding: var(--sp-8) var(--sp-6);
  border: var(--empty-border);
  border-radius: var(--radius-panel);
  text-align: center;
  color: var(--text-secondary);
  margin-bottom: var(--sp-4);
}

.roster-empty__hint {
  margin-top: 6px;
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

/* 名单容器：纵向堆叠（全局 .page-body 只管外边距） */
.roster {
  display: flex;
  flex-direction: column;
}

/* 本步摘要：负外边距把步骤条和摘要收紧成一组 */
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

.student-card {
  padding: var(--sp-5);
  margin-bottom: var(--sp-4);
}

.student-card__head {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
}

.student-card__index {
  width: 24px;
  height: 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--gold-tint);
  color: var(--gold);
  border-radius: var(--radius-control);
  font-size: var(--font-size-aux);
}

.student-card__name {
  flex: 1;
}

.student-card__grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: var(--sp-4);
  margin-top: var(--sp-4);
}

.student-card__field {
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
}

.student-card__field label,
.student-card__tags label,
.student-card__persona label {
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.student-card__tags {
  margin-top: var(--sp-4);
}

.student-card__persona {
  margin-top: var(--sp-4);
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
}

.page-add {
  align-self: flex-start;
}

/* ---------- 预设学生库（S5） ---------- */
.preset-panel {
  padding: var(--sp-5);
  margin-bottom: var(--sp-5);
}

.preset-panel__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--sp-3);
  margin-bottom: var(--sp-3);
}

.preset-panel__hint {
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.preset-panel__empty {
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.preset-groups {
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
}

.preset-group {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-3);
}

/* 三档标签：低 / 中 / 高 */
.preset-group__label {
  flex-shrink: 0;
  width: 52px;
  padding: 2px 0;
  text-align: center;
  font-size: var(--font-size-aux);
  color: var(--gold);
  background: var(--gold-tint);
  border-radius: var(--radius-control);
}

.preset-group__items {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.preset-group__none {
  font-size: var(--font-size-aux);
  color: var(--text-aux);
  padding-top: 2px;
}

.preset-item {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--sp-3);
  padding: var(--sp-2) var(--sp-3);
  background: var(--bg-inset);
  border: 1px solid var(--border);
  border-radius: var(--radius-control);
  transition: border-color var(--dur-hover) var(--ease-page);
}

.preset-item:hover {
  border-color: var(--border-strong);
}

.preset-item__info {
  min-width: 0;
}

.preset-item__name {
  font-weight: 500;
  margin-right: var(--sp-2);
}

.preset-item__tag {
  display: inline-block;
  margin-right: 4px;
  padding: 0 6px;
  font-size: var(--font-size-aux);
  color: var(--text-secondary);
  border: 1px solid var(--border);
  border-radius: 999px;
}

.preset-item__persona {
  margin-top: 2px;
  font-size: var(--font-size-aux);
  line-height: 1.5;
  color: var(--text-aux);
}

.preset-item__actions {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 2px;
}

/* ---------- 手机适配：预设库与表单改纵向，点按区域撑满 ---------- */
@media (max-width: 760px) {
  .preset-panel {
    padding: var(--sp-4);
  }

  .preset-group {
    flex-direction: column;
    gap: var(--sp-2);
  }

  .preset-group__label {
    width: auto;
    padding: 2px 10px;
  }

  .preset-item {
    flex-wrap: wrap;
  }

  .preset-item__actions {
    margin-left: auto;
  }

  .student-card {
    padding: var(--sp-4);
  }

  .student-card__head {
    flex-wrap: wrap;
    gap: var(--sp-2);
  }

  .student-card__name {
    flex: 1 1 140px;
    min-width: 0;
  }

  .student-card__grid {
    grid-template-columns: 1fr;
    gap: var(--sp-3);
  }

  .student-card__grid :deep(.el-select) {
    width: 100%;
  }

  .page-add {
    align-self: stretch;
  }
}
</style>
