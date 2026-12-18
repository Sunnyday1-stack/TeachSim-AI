import { createRouter, createWebHistory } from 'vue-router'

/**
 * 路由表：五页面骨架（M6 逐个填充实现）
 * - /                          工作台（沉浸首屏：大标题 + 新建试讲 + 最近试讲）
 * - /courses/new               课程创建
 * - /courses/:courseId/students 学生配置（3-5 人名单）
 * - /sessions/:sessionId/classroom 课堂页（核心：发言 → 学生回应 → 事件时间线）
 * - /sessions/:sessionId/report 报告页
 */
const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      name: 'workbench',
      component: () => import('@/views/WorkbenchView.vue'),
    },
    {
      path: '/courses',
      name: 'course-list',
      component: () => import('@/views/CourseListView.vue'),
    },
    {
      path: '/courses/new',
      name: 'course-create',
      component: () => import('@/views/CourseCreateView.vue'),
    },
    {
      path: '/courses/:courseId/students',
      name: 'student-config',
      component: () => import('@/views/StudentConfigView.vue'),
    },
    {
      path: '/courses/:courseId/slides',
      name: 'slide-upload',
      component: () => import('@/views/SlideUploadView.vue'),
    },
    {
      path: '/sessions/:sessionId/classroom',
      name: 'classroom',
      component: () => import('@/views/ClassroomView.vue'),
    },
    {
      path: '/sessions/:sessionId/report',
      name: 'report',
      component: () => import('@/views/ReportView.vue'),
    },
    // 兜底路由：敲错地址/资源已删时进 404 页，而不是停在空白页（S4：消灭死路）
    {
      path: '/:pathMatch(.*)*',
      name: 'not-found',
      component: () => import('@/views/NotFoundView.vue'),
    },
  ],
  // 跳转后回到页顶——沉浸首屏往下滚后进别的页，不重置会停在半截
  scrollBehavior() {
    return { top: 0 }
  },
})

// 每页设置浏览器标题：多标签页时也能一眼区分（展示/录屏更利落）
const ROUTE_TITLES: Record<string, string> = {
  workbench: '工作台',
  'course-list': '课程管理',
  'course-create': '新建试讲',
  'slide-upload': '课件与步骤',
  'student-config': '学生配置',
  classroom: '课堂',
  report: '试讲报告',
  'not-found': '页面不存在',
}

router.afterEach((to) => {
  const title = ROUTE_TITLES[String(to.name)]
  document.title = title ? `${title} · TeachSim AI` : 'TeachSim AI'
})

export default router
