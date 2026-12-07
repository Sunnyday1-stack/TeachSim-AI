<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { fetchHealth } from '@/api/health'

// 极简导航：左侧品牌名（点回工作台），右侧后端状态点
// 首页是沉浸式首屏，导航不放业务链接，保持纸墨的「留白」感
const backendOnline = ref<boolean | null>(null) // null = 检测中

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
    <header class="app__nav">
      <router-link to="/" class="app__brand">TeachSim AI</router-link>
      <span class="app__status" :class="`app__status--${String(backendOnline)}`">
        <i class="app__status-dot" />
        {{
          backendOnline === null ? '检测后端中' : backendOnline ? '后端在线' : '后端离线'
        }}
      </span>
    </header>

    <main class="app__main">
      <router-view v-slot="{ Component }">
        <transition name="page">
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
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 16px 32px;
  border-bottom: 1px solid var(--border);
  background: var(--bg-base);
}

.app__brand {
  font-size: var(--font-size-body);
  font-weight: 500;
  letter-spacing: 0.04em;
  transition: color var(--duration-hover);
}

.app__brand:hover {
  color: var(--gold-600);
}

.app__status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--font-size-aux);
  color: var(--ink-400);
}

.app__status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ink-400);
}

.app__status--true .app__status-dot {
  background: var(--gold-600);
}

.app__status--true {
  color: var(--ink-600);
}

.app__main {
  flex: 1;
}
</style>
