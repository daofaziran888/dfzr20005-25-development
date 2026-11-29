import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import RefillView from '@/views/RefillView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/refill', name: 'refill', component: RefillView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
