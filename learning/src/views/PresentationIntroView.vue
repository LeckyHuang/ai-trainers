<!-- ## 方案试讲介绍页：任务目标 + 材料阅读 + 开始录制入口 -->
<script setup lang="ts">
import { ref, onMounted, computed, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { tasksApi, filesApi } from '@/api'
import { showToast } from '@/composables/toast'
import type { FileItem } from '@/api/types'
import AppIcon from '@/components/AppIcon.vue'

const route = useRoute()
const router = useRouter()
const taskId = route.params.id as string

const windowWidth = ref(window.innerWidth)
const isPC = computed(() => windowWidth.value >= 768)
function onResize() { windowWidth.value = window.innerWidth }
onMounted(() => window.addEventListener('resize', onResize))
onUnmounted(() => window.removeEventListener('resize', onResize))

const loading = ref(true)
const task = ref<any>(null)
const materials = ref<FileItem[]>([])

onMounted(async () => {
  try {
    const taskRes = await tasksApi.get(taskId)
    task.value = taskRes
    if (taskRes.material_ids?.length) {
      const results = await Promise.all(
        taskRes.material_ids.map((fid: string) => filesApi.get(fid).catch(() => null))
      )
      materials.value = results.filter(Boolean) as FileItem[]
    }
  } catch {
    showToast('加载任务失败', 'error')
  }
  loading.value = false
})

function openPdf(fileId: string) {
  router.push(`/tasks/${taskId}/pdf?file_id=${fileId}`)
}

function startRecord() {
  router.push(`/tasks/${taskId}/presentation-record`)
}
</script>

<template>
  <!-- ========== PC Layout ========== -->
  <div v-if="isPC">
    <div v-if="loading" class="empty-state"><div class="spinner" /></div>
    <template v-else-if="task">
      <div class="pc-task-header">
        <div>
          <div class="pc-content-title">{{ task.title }}</div>
          <div class="pc-content-sub" v-if="task.description">{{ task.description }}</div>
        </div>
        <span class="badge badge-orange">
          <AppIcon name="mic" :size="14" style="margin-right:4px" />
          方案试讲
        </span>
      </div>

      <div class="pc-detail-grid" :class="{ 'no-sidebar': materials.length === 0 }">
        <!-- Left: materials -->
        <div class="pc-detail-main" v-if="materials.length > 0">
          <div class="pc-section-title" style="margin-bottom:12px">学习材料</div>
          <div class="material-list">
            <div
              v-for="m in materials"
              :key="m.id"
              class="material-item card"
              @click="openPdf(m.id)"
            >
              <span class="mat-icon"><AppIcon name="file" :size="18" /></span>
              <div class="mat-info">
                <span class="mat-name">{{ m.original_name }}</span>
                <span class="mat-size">{{ ((m.size_bytes || m.file_size || 0) / 1024).toFixed(0) }} KB</span>
              </div>
              <span class="mat-arrow">在线阅读 ›</span>
            </div>
          </div>
        </div>

        <!-- Right: action card -->
        <div class="pc-detail-aside">
          <div class="pc-action-card card">
            <div class="pc-action-icon">
              <AppIcon name="mic" :size="32" />
            </div>
            <div class="pc-action-title">方案试讲</div>

            <div v-if="task.config?.objective" class="objective-box">
              <div class="objective-label">任务目标</div>
              <div class="objective-text">{{ task.config.objective }}</div>
            </div>

            <div class="pc-action-desc">
              完整录制您的方案讲解，AI 将从表达清晰度、方案完整性、客户匹配度和专业性四个维度进行综合评分。
            </div>
            <div class="pc-action-btns">
              <button class="btn-orange" style="height:44px" @click="startRecord">开始录制</button>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>

  <!-- ========== Mobile Layout ========== -->
  <div v-else class="page-container">
    <div class="page-header">
      <button class="back-btn" @click="router.back()">‹</button>
      <span class="page-title">任务详情</span>
    </div>

    <div v-if="loading" class="empty-state"><div class="spinner" /></div>

    <template v-else-if="task">
      <div class="section">
        <div class="task-hero card">
          <div class="task-icon-big" style="color:#FF9500"><AppIcon name="mic" :size="36" /></div>
          <h2>{{ task.title }}</h2>
          <p v-if="task.description" class="desc">{{ task.description }}</p>
          <div class="tags">
            <span class="badge badge-orange">方案试讲</span>
          </div>
        </div>
      </div>

      <div v-if="task.config?.objective" class="section">
        <div class="section-title">任务目标</div>
        <div class="objective-card card">{{ task.config.objective }}</div>
      </div>

      <div class="section" v-if="materials.length > 0">
        <div class="section-title">学习材料</div>
        <div class="material-list">
          <div
            v-for="m in materials"
            :key="m.id"
            class="material-item card"
            @click="openPdf(m.id)"
          >
            <span class="mat-icon"><AppIcon name="file" :size="18" /></span>
            <div class="mat-info">
              <span class="mat-name">{{ m.original_name }}</span>
              <span class="mat-size">{{ ((m.size_bytes || m.file_size || 0) / 1024).toFixed(0) }} KB</span>
            </div>
            <span class="mat-arrow">›</span>
          </div>
        </div>
      </div>

      <div class="section" style="padding-bottom:120px">
        <button class="btn-orange action-btn" @click="startRecord">开始录制</button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.pc-task-header {
  display: flex; align-items: flex-start; justify-content: space-between;
  margin-bottom: 24px; gap: 20px;
}
.pc-detail-grid {
  display: grid;
  grid-template-columns: 1fr 300px;
  gap: 24px;
  align-items: start;
}
.pc-detail-grid.no-sidebar {
  grid-template-columns: 1fr;
  max-width: 480px;
  margin: 0 auto;
}
.pc-action-card {
  padding: 32px;
  display: flex; flex-direction: column; align-items: center; text-align: center;
}
.pc-detail-grid:not(.no-sidebar) .pc-action-card {
  align-items: flex-start; text-align: left;
}
.pc-action-icon {
  width: 56px; height: 56px; border-radius: 16px;
  background: rgba(255,149,0,0.12);
  display: flex; align-items: center; justify-content: center;
  margin-bottom: 16px; color: #FF9500;
}
.pc-detail-grid:not(.no-sidebar) .pc-action-icon { display: none; }
.pc-action-title { font-size: 18px; font-weight: 700; color: var(--text-primary); margin-bottom: 12px; }
.pc-action-desc { font-size: 13px; color: var(--text-secondary); line-height: 1.6; margin-bottom: 24px; }
.pc-action-btns { display: flex; flex-direction: column; gap: 10px; width: 100%; }

.objective-box {
  width: 100%;
  background: rgba(255,149,0,0.08);
  border: 1px solid rgba(255,149,0,0.25);
  border-radius: 12px;
  padding: 14px 16px;
  margin-bottom: 16px;
}
.objective-label { font-size: 11px; font-weight: 700; color: #FF9500; margin-bottom: 6px; letter-spacing: 0.3px; }
.objective-text { font-size: 13px; color: var(--text-primary); line-height: 1.6; }

.badge-orange {
  background: rgba(255,149,0,0.1); color: #FF9500;
  border: 1px solid rgba(255,149,0,0.3);
  border-radius: 20px; padding: 4px 12px;
  font-size: 12px; font-weight: 700;
  display: inline-flex; align-items: center;
}

.btn-orange {
  background: #FF9500; color: white;
  border: none; border-radius: 12px;
  font-size: 16px; font-weight: 700;
  cursor: pointer; transition: opacity 150ms;
  display: flex; align-items: center; justify-content: center;
}
.btn-orange:active { opacity: 0.85; }

/* Shared */
.task-hero {
  padding: 24px 20px; text-align: center;
  display: flex; flex-direction: column; align-items: center; gap: 10px;
}
.task-icon-big { font-size: 48px; }
h2 { font-size: 20px; font-weight: 800; color: var(--text-1); }
.desc { font-size: 14px; color: var(--text-3); line-height: 1.6; }
.tags { display: flex; gap: 6px; }

.objective-card {
  padding: 16px;
  font-size: 14px; color: var(--text-primary); line-height: 1.65;
  background: rgba(255,149,0,0.06);
  border: 1px solid rgba(255,149,0,0.2);
  border-radius: 14px;
  box-shadow: none;
}

.material-list { display: flex; flex-direction: column; gap: 8px; }
.material-item {
  display: flex; align-items: center; gap: 12px;
  padding: 14px 16px; cursor: pointer;
}
.material-item:active { transform: scale(0.98); }
.material-item:hover { background: var(--bg-grouped); }
.mat-icon { font-size: 24px; }
.mat-info { flex: 1; display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.mat-name { font-size: 14px; font-weight: 600; color: var(--text-1); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.mat-size { font-size: 12px; color: var(--text-3); }
.mat-arrow { font-size: 13px; color: #FF9500; font-weight: 500; white-space: nowrap; }

.action-btn { margin-top: 4px; height: 50px; font-size: 16px; border-radius: 12px; }
</style>
