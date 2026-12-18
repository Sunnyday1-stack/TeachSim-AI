<script setup lang="ts">
import { ref } from 'vue'

/**
 * 通用标签列表编辑器：教学目标 / 知识点 / 教学步骤 / 性格标签共用
 * v-model 双向绑定 string[]；回车或点按钮添加，点标签 × 删除
 */
const props = defineProps<{
  modelValue: string[]
  placeholder?: string
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: string[]): void
}>()

const draft = ref('')

function add(): void {
  const value = draft.value.trim()
  if (!value) return
  if (props.modelValue.includes(value)) {
    draft.value = ''
    return
  }
  emit('update:modelValue', [...props.modelValue, value])
  draft.value = ''
}

function remove(index: number): void {
  emit(
    'update:modelValue',
    props.modelValue.filter((_, i) => i !== index),
  )
}
</script>

<template>
  <div class="tag-editor">
    <div class="tag-editor__tags">
      <el-tag
        v-for="(item, i) in modelValue"
        :key="item"
        closable
        class="tag-editor__tag"
        @close="remove(i)"
      >
        {{ item }}
      </el-tag>
      <span v-if="modelValue.length === 0" class="tag-editor__empty">暂无</span>
    </div>
    <div class="tag-editor__row">
      <el-input
        v-model="draft"
        :placeholder="placeholder"
        size="small"
        @keyup.enter="add"
      />
      <el-button size="small" @click="add">添加</el-button>
    </div>
  </div>
</template>

<style scoped>
.tag-editor__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  min-height: 24px;
}

.tag-editor__tag {
  border-radius: var(--radius-control);
}

.tag-editor__empty {
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.tag-editor__row {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
</style>
