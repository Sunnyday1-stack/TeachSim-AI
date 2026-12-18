<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { fetchHealth } from '@/api/health'

// 全局导航栏（S4 视觉升级）：玻璃拟态悬浮层 + 品牌印章 + 主导航（当前页高亮下划线）
// 每一页都能从这里跳走——导航是消灭「进去就出不来」的最后一层兜底
const route = useRoute()
const backendOnline = ref<boolean | null>(null) // null = 检测中

const NAV_ITEMS = [
  { name: 'workbench', label: '工作台', to: { name: 'workbench' } },
  { name: 'course-list', label: '课程管理', to: { name: 'course-list' } },
  { name: 'course-create', label: '新建试讲', to: { name: 'course-create' } },
] as const

/** 流程页（课件/学生/课堂/报告）没有专属导航项：按「课程管理」高亮，符合它们归属课程的心智 */
function isActive(name: string): boolean {
  if (route.name === name) return true
  const inCourseFlow = ['slide-upload', 'student-config', 'classroom', 'report']
  return name === 'course-list' && inCourseFlow.includes(String(route.name))
}

onMounted(async () => {
  try {
    await fetchHealth()
    backendOnline.value = true
  } catch {
    backendOnline.value = false
  }
})
</script>

<template>
  <div class="app">
    <header class="app__nav glass">
      <router-link to="/" class="app__brand">
        <!-- 印章式标志：方框 + 单字，纸墨主题的「落款」 -->
        <span class="app__seal" aria-hidden="true">试</span>
        <span class="app__brand-text">
          <strong>TeachSim AI</strong>
          <em>师范生虚拟课堂</em>
        </span>
      </router-link>

      <nav class="app__links">
        <router-link
          v-for="item in NAV_ITEMS"
          :key="item.name"
          :to="item.to"
          class="app__link"
          :class="{ 'is-active': isActive(item.name) }"
        >
          {{ item.label }}
        </router-link>
      </nav>

      <span class="app__status" :class="`app__status--${String(backendOnline)}`">
        <i class="app__status-dot" />
        {{
          backendOnline === null ? '检测后端中' : backendOnline ? '后端在线' : '后端离线'
        }}
      </span>
    </header>

    <main class="app__main">
      <!-- mode="out-in"：旧页先淡出、新页再进场，避免两页同时在画面里叠影 -->
      <router-view v-slot="{ Component }">
        <transition name="page" mode="out-in" appear>
          <component :is="Component" />
        </transition>
      </router-view>
    </main>
  </div>
</template>

<style scoped>
.app {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.app__nav {
  position: sticky;
  top: 0;
  z-index: 100;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 12px 32px;
  border-bottom: 1px solid var(--border);
}

.app__brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}

.app__seal {
  width: 30px;
  height: 30px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--gold);
  border-radius: var(--radius-panel);
  background: transparent; /* 深色下实心金块太重：默认金描边金字，hover 才填金 */
  color: var(--gold);
  font-size: 16px;
  font-weight: 500;
  line-height: 1;
  transition:
    transform var(--dur-hover) var(--ease-out),
    background-color var(--dur-hover) var(--ease-page),
    color var(--dur-hover) var(--ease-page);
}

.app__brand:hover .app__seal {
  transform: rotate(-6deg) scale(1.06); /* 印章轻微歪一下，像盖章的手感 */
  background: var(--gold);
  color: var(--ink-on-gold);
}

.app__brand-text {
  display: flex;
  flex-direction: column;
  line-height: 1.25;
}

.app__brand-text strong {
  font-weight: 500;
  letter-spacing: 0.04em;
}

.app__brand-text em {
  font-style: normal;
  font-size: var(--font-size-aux);
  color: var(--text-aux);
}

.app__links {
  display: flex;
  align-items: center;
  gap: 28px;
}

.app__link {
  position: relative;
  padding: 4px 0;
  color: var(--text-secondary);
  transition: color var(--dur-hover) var(--ease-page);
}

.app__link::after {
  content: '';
  position: absolute;
  left: 0;
  bottom: -2px;
  width: 100%;
  height: 2px;
  background: var(--gold);
  transform: scaleX(0);
  transform-origin: right; /* 离开时从右往左收，进场时从左往右展开 */
  transition: transform var(--dur-hover) var(--ease-out);
}

.app__link:hover {
  color: var(--text-primary);
}

.app__link:hover::after,
.app__link.is-active::after {
  transform: scaleX(1);
  transform-origin: left;
}

.app__link.is-active {
  color: var(--text-primary);
  font-weight: 500;
}

.app__status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: var(--bg-surface);
  font-size: var(--font-size-aux);
  color: var(--text-aux);
  white-space: nowrap;
}

.app__status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--text-placeholder); /* 检测中：灰点 */
}

.app__status--true .app__status-dot {
  background: var(--green);
  animation: fade-in 600ms var(--ease-page) both;
}

.app__status--true {
  color: var(--text-secondary);
}

.app__status--false .app__status-dot {
  background: var(--red);
}

.app__status--false {
  color: var(--text-secondary);
}

.app__main {
  flex: 1;
}

@media (max-width: 760px) {
  .app__nav {
    flex-wrap: wrap;
    padding: 10px 14px;
    gap: 8px 12px;
  }

  .app__seal {
    width: 26px;
    height: 26px;
    font-size: 14px;
  }

  .app__brand-text strong {
    font-size: 14px;
  }

  .app__brand-text em {
    display: none;
  }

  .app__status {
    padding: 3px 8px;
    font-size: 11px;
  }

  .app__links {
    order: 3;
    width: 100%;
    justify-content: space-between;
    gap: 8px;
  }

  .app__link {
    font-size: 14px;
  }
}
</style>
