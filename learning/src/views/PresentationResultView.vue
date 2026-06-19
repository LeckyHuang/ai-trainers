<!-- ## 方案试讲结果页：综合评分 + 4 维度进度条 + 亮点/改进 + 转写文本 -->
<script setup lang="ts">
import { ref, onMounted, computed, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { presentationApi } from '@/api'
import { showToast } from '@/composables/toast'

const route = useRoute()
const router = useRouter()
const taskId = route.params.id as string
const submissionId = route.query.submissionId as string

const windowWidth = ref(window.innerWidth)
const isPC = computed(() => windowWidth.value >= 768)
function onResize() { windowWidth.value = window.innerWidth }
onMounted(() => window.addEventListener('resize', onResize))
onUnmounted(() => window.removeEventListener('resize', onResize))

const loading = ref(true)
const result = ref<any>(null)
const displayScore = ref(0)
const transcriptOpen = ref(false)

onMounted(async () => {
  if (!submissionId) {
    showToast('缺少提交记录', 'error')
    router.back()
    return
  }
  try {
    result.value = await presentationApi.getResult(submissionId)
  } catch {
    showToast('加载结果失败', 'error')
  }
  loading.value = false
  if (!loading.value && result.value) runCountUp()
})

function runCountUp() {
  const target = result.value?.score || 0
  const start = performance.now()
  const dur = 900
  function tick(now: number) {
    const p = Math.min((now - start) / dur, 1)
    const ease = 1 - Math.pow(1 - p, 3)
    displayScore.value = Math.round(ease * target)
    if (p < 1) requestAnimationFrame(tick)
  }
  requestAnimationFrame(tick)
}

function getGradeLabel(score: number): string {
  if (score >= 90) return '优秀'
  if (score >= 75) return '良好'
  if (score >= 60) return '合格'
  return '待提升'
}

function dimColor(score: number, max: number): string {
  const pct = max > 0 ? (score / max) * 100 : 0
  if (pct >= 85) return '#34C759'
  if (pct >= 60) return '#FF9500'
  return '#FF3B30'
}
function dimGradient(score: number, max: number): string {
  const c = dimColor(score, max)
  return `linear-gradient(90deg, ${c}, ${c}bb)`
}
</script>

<template>
  <!-- ========== PC Layout ========== -->
  <div v-if="isPC">
    <div v-if="loading" class="empty-state"><div class="spinner" /></div>
    <template v-else-if="result">

      <!-- 分数头部（橙色渐变）-->
      <div class="result-header">
        <div class="rh-score-wrap">
          <div class="rh-score">{{ displayScore }}<span class="rh-max">/100</span></div>
          <div class="rh-grade">{{ getGradeLabel(result.score) }}</div>
        </div>
        <div class="rh-stats">
          <div class="rh-stat">
            <div class="rh-stat-val">{{ result.dimensions?.length || 4 }}</div>
            <div class="rh-stat-label">评估维度</div>
          </div>
          <div class="rh-stat-div" />
          <div class="rh-stat">
            <div class="rh-stat-val">{{ result.highlights?.length || 0 }}</div>
            <div class="rh-stat-label">亮点数</div>
          </div>
          <div class="rh-stat-div" />
          <div class="rh-stat">
            <div class="rh-stat-val">{{ result.improvements?.length || 0 }}</div>
            <div class="rh-stat-label">改进项</div>
          </div>
        </div>
      </div>

      <div class="pc-result-body">
        <!-- Left -->
        <div class="pc-result-left">
          <!-- 维度评分 -->
          <div v-if="result.dimensions?.length" class="result-card">
            <div class="rc-title">维度评分</div>
            <div class="dim-list">
              <div v-for="d in result.dimensions" :key="d.name" class="dim-row">
                <div class="dim-top">
                  <span class="dim-name">{{ d.name }}</span>
                  <span class="dim-val" :style="{ color: dimColor(d.score, d.max) }">
                    {{ d.score }}<span class="dim-maxlabel">/{{ d.max }}</span>
                  </span>
                </div>
                <div class="dim-track">
                  <div class="dim-fill" :style="{ width: (d.score / d.max * 100) + '%', background: dimGradient(d.score, d.max) }" />
                </div>
              </div>
            </div>
          </div>

          <!-- 操作按钮 -->
          <div class="result-actions">
            <button class="btn-ghost-orange" style="height:44px" @click="router.push(`/tasks/${taskId}/presentation-record`)">再试一次</button>
            <button class="btn-orange" style="height:44px" @click="router.push('/home')">返回任务列表</button>
          </div>
        </div>

        <!-- Right -->
        <div class="pc-result-right">
          <!-- 亮点 + 改进双列 -->
          <div v-if="result.highlights?.length || result.improvements?.length" class="dual-col">
            <div v-if="result.highlights?.length" class="result-card strengths-card">
              <div class="rc-title-colored green">亮点表现</div>
              <ul class="point-list">
                <li v-for="h in result.highlights" :key="h">{{ h }}</li>
              </ul>
            </div>
            <div v-if="result.improvements?.length" class="result-card improve-card">
              <div class="rc-title-colored orange">改进建议</div>
              <ul class="point-list">
                <li v-for="imp in result.improvements" :key="imp">{{ imp }}</li>
              </ul>
            </div>
          </div>

          <!-- 转写文本 -->
          <div v-if="result.transcribed_text" class="result-card">
            <button class="transcript-toggle" @click="transcriptOpen = !transcriptOpen">
              <span class="rc-title" style="margin-bottom:0">查看转写文本</span>
              <span class="chevron" :class="{ open: transcriptOpen }">›</span>
            </button>
            <div v-show="transcriptOpen" class="transcript-body">
              {{ result.transcribed_text }}
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>

  <!-- ========== Mobile Layout ========== -->
  <div v-else class="page-container">
    <div class="mobile-rr-topbar">
      <button class="back-btn" @click="router.push('/home')">‹</button>
      <span class="page-title">试讲评分报告</span>
      <div style="width:32px" />
    </div>

    <div v-if="loading" class="empty-state"><div class="spinner" /></div>

    <div v-else-if="result" class="mobile-rr-body">
      <!-- 评分卡 -->
      <div class="mobile-score-card">
        <div class="msc-score" style="color:#FF9500">{{ displayScore }}</div>
        <div class="msc-score-label">/ 100 分</div>
        <span class="msc-badge">{{ getGradeLabel(result.score) }}</span>
      </div>

      <!-- 维度评分 -->
      <div class="mrr-section" v-if="result.dimensions?.length">
        <div class="mrr-section-title">维度评分</div>
        <div class="mrr-card">
          <div class="dim-list">
            <div v-for="d in result.dimensions" :key="d.name" class="dim-row">
              <div class="dim-top">
                <span class="dim-name">{{ d.name }}</span>
                <span class="dim-val" :style="{ color: dimColor(d.score, d.max) }">
                  {{ d.score }}<span class="dim-maxlabel">/{{ d.max }}</span>
                </span>
              </div>
              <div class="dim-track">
                <div class="dim-fill" :style="{ width: (d.score / d.max * 100) + '%', background: dimGradient(d.score, d.max) }" />
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- 亮点 -->
      <div class="mrr-section" v-if="result.highlights?.length">
        <div class="result-card strengths-card">
          <div class="rc-title-colored green">亮点表现</div>
          <ul class="point-list">
            <li v-for="h in result.highlights" :key="h">{{ h }}</li>
          </ul>
        </div>
      </div>

      <!-- 改进建议 -->
      <div class="mrr-section" v-if="result.improvements?.length">
        <div class="result-card improve-card">
          <div class="rc-title-colored orange">改进建议</div>
          <ul class="point-list">
            <li v-for="imp in result.improvements" :key="imp">{{ imp }}</li>
          </ul>
        </div>
      </div>

      <!-- 转写文本 -->
      <div class="mrr-section" v-if="result.transcribed_text">
        <button class="transcript-toggle-btn" @click="transcriptOpen = !transcriptOpen">
          <span>查看转写文本</span>
          <span class="chevron" :class="{ open: transcriptOpen }">›</span>
        </button>
        <div v-show="transcriptOpen" class="mrr-card transcript-body" style="margin-top:8px">
          {{ result.transcribed_text }}
        </div>
      </div>
    </div>

    <!-- 固定底部按钮 -->
    <div class="mobile-rr-footer">
      <button class="btn-ghost-orange" style="flex:1;height:46px" @click="router.push(`/tasks/${taskId}/presentation-record`)">再试一次</button>
      <button class="btn-orange" style="flex:1;height:46px" @click="router.push('/home')">返回任务列表</button>
    </div>
  </div>
</template>

<style scoped>
/* ── PC Header ── */
.result-header {
  background: linear-gradient(135deg, #FF9500 0%, #FF6B00 100%);
  border-radius: 20px; padding: 28px 32px;
  display: flex; align-items: center; justify-content: space-between;
  margin-bottom: 24px;
}
.rh-score-wrap { display: flex; flex-direction: column; gap: 8px; }
.rh-score { font-size: 52px; font-weight: 900; color: white; line-height: 1; letter-spacing: -2px; }
.rh-max { font-size: 24px; font-weight: 500; opacity: 0.7; letter-spacing: 0; }
.rh-grade {
  display: inline-block; font-size: 14px; font-weight: 700;
  padding: 4px 14px; border-radius: 20px;
  background: rgba(255,255,255,0.25); color: white; width: fit-content;
}
.rh-stats { display: flex; align-items: center; gap: 24px; }
.rh-stat { text-align: center; }
.rh-stat-val { font-size: 28px; font-weight: 800; color: white; line-height: 1; }
.rh-stat-label { font-size: 11px; color: rgba(255,255,255,0.7); margin-top: 4px; font-weight: 500; }
.rh-stat-div { width: 1px; height: 36px; background: rgba(255,255,255,0.25); }

/* ── PC Body ── */
.pc-result-body { display: grid; grid-template-columns: 300px 1fr; gap: 24px; align-items: start; }
.pc-result-left { display: flex; flex-direction: column; gap: 16px; position: sticky; top: 20px; }
.pc-result-right { display: flex; flex-direction: column; gap: 16px; }

.result-card { background: white; border-radius: 16px; box-shadow: var(--shadow-1); padding: 20px; }
.rc-title { font-size: 14px; font-weight: 700; color: var(--text-primary); margin-bottom: 14px; }

/* 维度评分 */
.dim-list { display: flex; flex-direction: column; gap: 12px; }
.dim-row { display: flex; flex-direction: column; gap: 6px; }
.dim-top { display: flex; justify-content: space-between; align-items: baseline; }
.dim-name { font-size: 13px; font-weight: 600; color: var(--text-primary); }
.dim-val { font-size: 14px; font-weight: 800; }
.dim-maxlabel { font-size: 11px; color: var(--text-3); font-weight: 500; }
.dim-track { height: 7px; background: var(--bg-grouped); border-radius: 4px; overflow: hidden; }
.dim-fill { height: 100%; border-radius: 4px; transition: width 0.6s ease; }

/* 亮点/改进 */
.dual-col { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.strengths-card { background: rgba(52,199,89,0.05); border: 1px solid rgba(52,199,89,0.2); box-shadow: none; }
.improve-card { background: rgba(255,149,0,0.05); border: 1px solid rgba(255,149,0,0.2); box-shadow: none; }
.rc-title-colored { font-size: 14px; font-weight: 700; margin-bottom: 12px; }
.rc-title-colored.green { color: #34C759; }
.rc-title-colored.orange { color: #FF9500; }
.point-list { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 6px; }
.point-list li { font-size: 13px; color: var(--text-primary); line-height: 1.55; padding-left: 12px; position: relative; }
.point-list li::before { content: '•'; position: absolute; left: 0; top: 0; }
.strengths-card .point-list li::before { color: #34C759; }
.improve-card .point-list li::before { color: #FF9500; }

/* 转写文本 */
.transcript-toggle {
  width: 100%; display: flex; align-items: center; justify-content: space-between;
  background: none; border: none; cursor: pointer; padding: 0;
}
.transcript-body {
  margin-top: 12px;
  font-size: 13px; color: var(--text-secondary); line-height: 1.7;
  white-space: pre-wrap;
}
.chevron { font-size: 16px; transition: transform 200ms; display: inline-block; color: var(--text-secondary); }
.chevron.open { transform: rotate(90deg); }

/* 操作 */
.result-actions { display: flex; gap: 10px; }
.btn-orange {
  flex: 1; border: none; border-radius: 10px;
  background: #FF9500; color: white;
  font-size: 14px; font-weight: 700; cursor: pointer; transition: opacity 150ms;
}
.btn-orange:active { opacity: 0.85; }
.btn-ghost-orange {
  flex: 1; border-radius: 10px;
  background: transparent; color: #FF9500;
  border: 1.5px solid #FF9500;
  font-size: 14px; font-weight: 600; cursor: pointer; transition: opacity 150ms;
}
.btn-ghost-orange:active { opacity: 0.7; }

/* ── Mobile ── */
.mobile-rr-topbar {
  position: sticky; top: 0; z-index: 10;
  display: flex; align-items: center; justify-content: space-between;
  padding: 12px 16px; background: rgba(242,242,247,0.96);
  backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
}
.mobile-rr-topbar .page-title { font-size: 16px; font-weight: 700; }
.mobile-rr-body { padding: 12px 16px 140px; }
.mobile-rr-footer {
  position: fixed;
  bottom: calc(var(--nav-height, 56px) + var(--safe-bottom, 0px));
  left: 0; right: 0;
  display: flex; gap: 10px; padding: 10px 16px;
  background: rgba(242,242,247,0.96); backdrop-filter: blur(10px);
  border-top: 0.5px solid rgba(0,0,0,0.08); z-index: 50;
}

.mobile-score-card {
  background: white; border-radius: 20px; padding: 28px 20px 24px;
  display: flex; flex-direction: column; align-items: center; gap: 6px;
  box-shadow: 0 2px 12px rgba(0,0,0,0.06); margin-bottom: 14px;
}
.msc-score { font-size: 64px; font-weight: 900; line-height: 1; letter-spacing: -2px; }
.msc-score-label { font-size: 14px; color: var(--text-secondary); font-weight: 500; }
.msc-badge {
  font-size: 13px; font-weight: 700; padding: 4px 16px; border-radius: 20px; margin-top: 4px;
  background: rgba(255,149,0,0.1); color: #FF9500;
}

.mrr-section { margin-bottom: 14px; }
.mrr-section-title { font-size: 13px; font-weight: 700; color: var(--text-secondary); margin-bottom: 8px; padding-left: 2px; }
.mrr-card { background: white; border-radius: 14px; padding: 16px; box-shadow: 0 1px 6px rgba(0,0,0,0.05); }

.transcript-toggle-btn {
  width: 100%; display: flex; align-items: center; justify-content: space-between;
  padding: 12px 16px; border-radius: 14px;
  background: rgba(255,149,0,0.07); border: 1px solid rgba(255,149,0,0.2);
  cursor: pointer; font-size: 14px; font-weight: 600; color: #FF9500;
}
</style>
