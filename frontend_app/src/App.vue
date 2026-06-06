<template>
  <div class="app-shell">
    <header class="topbar">
      <RouterLink class="brand" to="/" aria-label="返回场景选择">
        <span class="brand-mark">AI</span>
        <span>
          <strong>Spoken English Partner</strong>
          <small>Real-time speaking practice</small>
        </span>
      </RouterLink>

      <nav class="topnav" aria-label="主导航">
        <RouterLink to="/" class="nav-link">
          <LayoutGrid :size="17" />
          <span>场景</span>
        </RouterLink>
        <RouterLink to="/practice" class="nav-link">
          <Mic :size="17" />
          <span>练习</span>
        </RouterLink>
        <RouterLink to="/summary" class="nav-link">
          <ChartNoAxesColumnIncreasing :size="17" />
          <span>总结</span>
        </RouterLink>
      </nav>
    </header>

    <main class="page-shell">
      <RouterView />
    </main>
  </div>
</template>

<script setup>
import { ChartNoAxesColumnIncreasing, LayoutGrid, Mic } from 'lucide-vue-next'
</script>
