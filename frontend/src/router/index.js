import { createRouter, createWebHistory } from 'vue-router'

import Dashboard from '../views/Dashboard.vue'
import PaperLibrary from '../views/PaperLibrary.vue'
import PaperDetails from '../views/PaperDetails.vue'
import ResearchChat from '../views/ResearchChat.vue'

const routes = [
  {
    path: '/',
    name: 'Dashboard',
    component: Dashboard,
  },
  {
    path: '/papers',
    name: 'PaperLibrary',
    component: PaperLibrary,
  },
  {
  path: '/papers/:id',
  name: 'PaperDetails',
  component: PaperDetails
  },
  {
  path: '/chat',
  name: 'ResearchChat',
  component: ResearchChat
  },
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
})

export default router
