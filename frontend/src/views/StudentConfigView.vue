<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { fetchCourse, replaceStudents } from '@/api/courses'
import { createSession } from '@/api/sessions'
import type { Course, KnowledgeLevel, Level3, StudentProfileInput } from '@/types/api'
import TagListEditor from '@/components/TagListEditor.vue'

// 学生配置页：3-5 人名单（后端 replaceStudents 强制校验）→ 保存并开课
const route = useRoute()
const router = useRouter()
const courseId = Number(route.params.courseId)

const course = ref<Course | null>(null)
const loading = ref(true)
const saving = ref(false)

// 编辑态的名单拷贝：从 course.students 转成入参形状（去掉 id/course_id）
const roster = ref<StudentProfileInput[]>([])

const KNOWLEDGE_OPTIONS: { value: KnowledgeLevel; label: string }[] = [
  { value: 'beginner', label: '初级（凭直觉作答）' },
  { value: 'intermediate', label: '中级（能正确复述）' },
  { value: 'advanced', label: '高级（理解 + 追问）' },
]

const LEVEL_OPTIONS: { value: Level3; label: string }[] = [
  { value: 'low', label: '低' },
  { value: 'medium', label: '中' },
  { value: 'high', label: '高' },
]

onMounted(async () => {
  try {
    course.value = await fetchCourse(courseId)
    roster.value = course.value.students.map((s) => ({
      name: s.name,
      knowledge_level: s.knowledge_level,
      participation: s.participation,
      questioning: s.questioning,
      personality_tags: [...s.personality_tags],
    }))
  } catch (e) {
    ElMessage.error(e instanceof Error ? e.message : '课程加载失败')
  } finally {
    loading.value = false
  }
})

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
  })
}

function removeStudent(index: number): void {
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
  <div class="page" v-loading="loading">
    <h1 class="page-title">学生配置</h1>
    <p v-if="course" class="page-subtitle">{{ course.title }}</p>

    <div class="page-body">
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
          <el-button
            text
            type="danger"
            :disabled="roster.length <= 1"
            @click="removeStudent(i)"
          >
            移除
          </el-button>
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
        <el-button @click="router.back()">取消</el-button>
        <el-button :loading="saving" @click="saveOnly">仅保存名单</el-button>
        <el-button type="primary" :loading="saving" @click="startLesson">
          保存并开始试讲
        </el-button>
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
  margin-bottom: 4px;
}

.page-subtitle {
  color: var(--ink-400);
  margin-bottom: 24px;
}

.page-body {
  display: flex;
  flex-direction: column;
}

.student-card {
  padding: 20px;
  margin-bottom: 16px;
}

.student-card__head {
  display: flex;
  align-items: center;
  gap: 12px;
}

.student-card__index {
  width: 24px;
  height: 24px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: var(--gold-100);
  color: var(--gold-700);
  border-radius: var(--radius-control);
  font-size: var(--font-size-aux);
}

.student-card__name {
  flex: 1;
}

.student-card__grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  margin-top: 16px;
}

.student-card__field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.student-card__field label,
.student-card__tags label {
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

.student-card__tags {
  margin-top: 16px;
}

.page-add {
  align-self: flex-start;
}

.page-hint {
  margin-top: 8px;
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

.page-actions {
  display: flex;
  justify-content: flex-end;
  gap: 12px;
  margin-top: 16px;
}
</style>
