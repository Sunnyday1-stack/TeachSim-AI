import 'element-plus/dist/index.css'
import ElementPlus from 'element-plus'
import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import router from './router'
import './styles/theme.css'

// 顺序：pinia（状态）→ router（路由）→ ElementPlus（组件库，MVP 全量引入）
createApp(App).use(createPinia()).use(router).use(ElementPlus).mount('#app')
