import 'element-plus/dist/index.css'
// EP 官方深色变量包：必须在 index.css 之后、theme.css 之前——
// 顺序反了会被主题覆盖掉（或反过来把主题覆盖掉）
import 'element-plus/theme-chalk/dark/css-vars.css'
import ElementPlus from 'element-plus'
import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import router from './router'
import './styles/theme.css'

// 顺序：pinia（状态）→ router（路由）→ ElementPlus（组件库，MVP 全量引入）
createApp(App).use(createPinia()).use(router).use(ElementPlus).mount('#app')
