<script setup lang="ts">
import { useRouter, type RouteLocationRaw } from 'vue-router'

/**
 * 页面级导航条（S4 视觉升级）：返回按钮 + 面包屑。
 * 消灭「进去就出不来」的页面：每一页顶部都有明确的退路和位置感。
 * 用法：<PageNav back-to="/" back-label="返回工作台" :crumbs="[{ label: '课程管理', to: { name: 'course-list' } }]" current="课件与步骤" />
 */
defineProps<{
  backTo?: RouteLocationRaw
  backLabel?: string
  crumbs?: { label: string; to?: RouteLocationRaw }[]
  current?: string
}>()

const router = useRouter()

function go(to?: RouteLocationRaw): void {
  if (to) router.push(to)
}
</script>

<template>
  <nav class="page-nav">
    <el-button v-if="backTo" text class="page-nav__back" @click="go(backTo)">
      <span class="page-nav__arrow" aria-hidden="true">←</span>
      {{ backLabel ?? '返回' }}
    </el-button>

    <ol v-if="crumbs?.length || current" class="page-nav__crumbs">
      <li v-for="(c, i) in crumbs ?? []" :key="i" class="page-nav__crumb-item">
        <button v-if="c.to" type="button" class="page-nav__crumb" @click="go(c.to)">
          {{ c.label }}
        </button>
        <span v-else>{{ c.label }}</span>
        <i class="page-nav__sep" aria-hidden="true">/</i>
      </li>
      <li class="page-nav__current" aria-current="page">{{ current }}</li>
    </ol>

    <div class="page-nav__extra">
      <slot name="extra" />
    </div>
  </nav>
</template>

<style scoped>
.page-nav {
  display: flex;
  align-items: center;
  gap: var(--sp-4);
  margin-bottom: var(--sp-4);
  min-height: 32px;
  animation: fade-up 360ms var(--ease-out) both;
}

.page-nav__back {
  padding: 4px 10px 4px 6px;
  color: var(--text-secondary);
}

.page-nav__arrow {
  display: inline-block;
  margin-right: 4px;
  transition: transform var(--dur-hover) var(--ease-out);
}

.page-nav__back:hover .page-nav__arrow {
  transform: translateX(-4px); /* hover 时箭头往左探一下，暗示「往回走」 */
}

.page-nav__crumbs {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.page-nav__crumb-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.page-nav__crumb {
  padding: 0;
  border: none;
  background: none;
  font: inherit;
  color: var(--text-aux);
  cursor: pointer;
  transition: color var(--dur-hover) var(--ease-page);
}

.page-nav__crumb:hover {
  color: var(--gold);
  text-decoration: underline;
  text-underline-offset: 3px;
}

.page-nav__sep {
  font-style: normal;
  color: var(--border);
}

.page-nav__current {
  color: var(--text-primary);
}

.page-nav__extra {
  margin-left: auto;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

/* 手机：返回/按钮占第一行，面包屑换到第二行，避免挤成一条 */
@media (max-width: 640px) {
  .page-nav {
    flex-wrap: wrap;
    gap: 6px var(--sp-3);
  }

  .page-nav__crumbs {
    order: 3;
    flex-basis: 100%;
  }

  .page-nav__extra {
    margin-left: auto;
  }
}
</style>
