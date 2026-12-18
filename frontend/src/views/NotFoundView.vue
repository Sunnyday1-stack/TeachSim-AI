<script setup lang="ts">
import { useRouter } from 'vue-router'

// 404 兜底页（S4）：地址栏敲错/链接失效时也不会被困住，给两条明确出路
const router = useRouter()
</script>

<template>
  <div class="notfound">
    <p class="notfound__code">404</p>
    <h1 class="notfound__title">这一页不存在</h1>
    <p class="notfound__hint">地址可能敲错了，或者课程/试讲已被删除</p>
    <div class="notfound__actions">
      <el-button type="primary" @click="router.push({ name: 'workbench' })">回到工作台</el-button>
      <el-button @click="router.push({ name: 'course-list' })">课程管理</el-button>
    </div>
  </div>
</template>

<style scoped>
.notfound {
  max-width: 560px;
  margin: 0 auto;
  padding: 120px 24px;
  text-align: center;
  animation: fade-up 420ms var(--ease-out) both;
}

.notfound__code {
  font-size: 72px;
  font-weight: 500;
  line-height: 1;
  color: rgba(232, 185, 99, 0.22);
  letter-spacing: 0.08em;
}

.notfound__title {
  margin-top: var(--sp-4);
  font-size: var(--font-size-h1);
  font-weight: 500;
}

.notfound__hint {
  margin-top: var(--sp-2);
  color: var(--text-aux);
}

.notfound__actions {
  margin-top: var(--sp-8);
  display: flex;
  justify-content: center;
  gap: var(--sp-3);
}

@media (max-width: 560px) {
  .notfound {
    padding: 72px 16px;
  }

  .notfound__code {
    font-size: 56px;
  }

  .notfound__actions {
    flex-direction: column;
    gap: var(--sp-2);
  }

  .notfound__actions .el-button {
    width: 100%;
    margin-left: 0;
  }
}
</style>
