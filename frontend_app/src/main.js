import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import Home from './views/Home.vue'
import PracticeRoom from './views/PracticeRoom.vue'
import Summary from './views/Summary.vue'
import './styles.css'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: Home },
    { path: '/practice', name: 'practice', component: PracticeRoom },
    { path: '/summary', name: 'summary', component: Summary }
  ],
  scrollBehavior() {
    return { top: 0 }
  }
})

createApp(App).use(createPinia()).use(router).mount('#app')
