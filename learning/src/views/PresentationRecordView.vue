<!-- ## 方案试讲录音页：全屏，MediaRecorder，橙色麦克风按钮，AI 评分 -->
<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { tasksApi } from '@/api'
import { presentationApi } from '@/api'
import { showToast } from '@/composables/toast'
import AppIcon from '@/components/AppIcon.vue'

const route = useRoute()
const router = useRouter()
const taskId = route.params.id as string

// 窗口尺寸
const windowWidth = ref(window.innerWidth)
const isPC = computed(() => windowWidth.value >= 768)
function onResize() { windowWidth.value = window.innerWidth }
onMounted(() => window.addEventListener('resize', onResize))
onUnmounted(() => window.removeEventListener('resize', onResize))

// 任务信息
const task = ref<any>(null)
onMounted(async () => {
  try {
    task.value = await tasksApi.get(taskId)
  } catch {}
})

// 录音状态
type RecordState = 'idle' | 'recording' | 'done' | 'uploading'
const recordState = ref<RecordState>('idle')
const elapsedSeconds = ref(0)
const MAX_SECONDS = 600 // 10 分钟

let mediaRecorder: MediaRecorder | null = null
let audioChunks: BlobPart[] = []
let audioBlob: Blob | null = null
let audioFormat = 'webm'
let timerInterval: ReturnType<typeof setInterval> | null = null
let audioUrl: string | null = null

// 处理中的文字提示轮换
const uploadHints = ['上传中...', '语音识别中...', 'AI 评分中...']
const hintIndex = ref(0)
let hintInterval: ReturnType<typeof setInterval> | null = null

const currentHint = computed(() => uploadHints[hintIndex.value])

const timeDisplay = computed(() => {
  const s = elapsedSeconds.value
  const mm = String(Math.floor(s / 60)).padStart(2, '0')
  const ss = String(s % 60).padStart(2, '0')
  return `${mm}:${ss}`
})

function startTimer() {
  elapsedSeconds.value = 0
  timerInterval = setInterval(() => {
    elapsedSeconds.value++
    if (elapsedSeconds.value >= MAX_SECONDS) {
      stopRecording()
    }
  }, 1000)
}

function stopTimer() {
  if (timerInterval) { clearInterval(timerInterval); timerInterval = null }
}

async function startRecording() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    audioChunks = []
    const mimeType = MediaRecorder.isTypeSupported('audio/mp4') ? 'audio/mp4' : 'audio/webm'
    audioFormat = mimeType === 'audio/mp4' ? 'mp4' : 'webm'
    mediaRecorder = new MediaRecorder(stream, { mimeType })
    mediaRecorder.ondataavailable = (e) => { if (e.data.size > 0) audioChunks.push(e.data) }
    mediaRecorder.onstop = () => {
      audioBlob = new Blob(audioChunks, { type: mimeType })
      if (audioUrl) URL.revokeObjectURL(audioUrl)
      audioUrl = URL.createObjectURL(audioBlob)
      stream.getTracks().forEach(t => t.stop())
      recordState.value = 'done'
    }
    mediaRecorder.start(500)
    recordState.value = 'recording'
    startTimer()
  } catch (err: any) {
    showToast('无法访问麦克风，请检查权限设置', 'error')
  }
}

function stopRecording() {
  if (mediaRecorder && mediaRecorder.state !== 'inactive') {
    mediaRecorder.stop()
  }
  stopTimer()
}

function handleMicClick() {
  if (recordState.value === 'idle') {
    startRecording()
  } else if (recordState.value === 'recording') {
    stopRecording()
  }
}

function retake() {
  audioBlob = null
  if (audioUrl) { URL.revokeObjectURL(audioUrl); audioUrl = null }
  elapsedSeconds.value = 0
  recordState.value = 'idle'
}

async function submitRecording() {
  if (!audioBlob) return
  recordState.value = 'uploading'
  hintIndex.value = 0
  hintInterval = setInterval(() => {
    hintIndex.value = (hintIndex.value + 1) % uploadHints.length
  }, 3000)

  try {
    const formData = new FormData()
    formData.append('task_id', taskId)
    formData.append('audio_format', audioFormat)
    formData.append('audio_file', audioBlob, `recording.${audioFormat}`)
    const result = await presentationApi.submit(formData)
    if (hintInterval) { clearInterval(hintInterval); hintInterval = null }
    router.push(`/tasks/${taskId}/presentation-result?submissionId=${result.submission_id}`)
  } catch (err: any) {
    if (hintInterval) { clearInterval(hintInterval); hintInterval = null }
    recordState.value = 'done'
    showToast(err?.response?.data?.detail || '提交失败，请重试', 'error')
  }
}

onUnmounted(() => {
  stopTimer()
  if (hintInterval) clearInterval(hintInterval)
  if (audioUrl) URL.revokeObjectURL(audioUrl)
  if (mediaRecorder && mediaRecorder.state !== 'inactive') {
    try { mediaRecorder.stop() } catch {}
  }
})
</script>

<template>
  <div class="record-page" :class="{ 'is-recording': recordState === 'recording' }">
    <!-- 顶栏 -->
    <div class="topbar">
      <button class="back-btn" @click="router.back()">‹</button>
      <span class="page-title">{{ task?.title || '方案试讲' }}</span>
      <div class="timer-badge" :class="{ 'timer-active': recordState === 'recording' }">
        {{ timeDisplay }}
      </div>
    </div>

    <!-- 主体 -->
    <div class="record-body">
      <!-- 任务目标 -->
      <div v-if="task?.config?.objective" class="objective-hint">
        {{ task.config.objective }}
      </div>

      <!-- 录音按钮区 -->
      <div class="mic-area">
        <!-- 波形环（录音中显示）-->
        <div v-if="recordState === 'recording'" class="pulse-rings">
          <div class="ring ring-1" />
          <div class="ring ring-2" />
          <div class="ring ring-3" />
        </div>

        <!-- 大按钮 -->
        <button
          class="mic-btn"
          :class="{
            'mic-idle': recordState === 'idle',
            'mic-recording': recordState === 'recording',
            'mic-done': recordState === 'done',
            'mic-disabled': recordState === 'uploading',
          }"
          :disabled="recordState === 'uploading'"
          @click="handleMicClick"
        >
          <span v-if="recordState === 'recording'" class="btn-timer">{{ timeDisplay }}</span>
          <AppIcon v-else-if="recordState === 'done'" name="volume" :size="isPC ? 44 : 36" />
          <AppIcon v-else-if="recordState === 'uploading'" name="timer" :size="isPC ? 44 : 36" />
          <AppIcon v-else name="mic" :size="isPC ? 44 : 36" />
        </button>

        <!-- 按钮下方文字 -->
        <div class="mic-label">
          <template v-if="recordState === 'idle'">点击开始录制</template>
          <template v-else-if="recordState === 'recording'">录音中，点击停止</template>
          <template v-else-if="recordState === 'done'">录音完成</template>
          <template v-else>
            <div class="uploading-hint">{{ currentHint }}</div>
            <div class="uploading-sub">长录音处理可能需要 30-60 秒，请耐心等待</div>
          </template>
        </div>
      </div>

      <!-- 录音完成后操作区 -->
      <div v-if="recordState === 'done'" class="done-actions">
        <button class="btn-ghost-orange" @click="retake">重新录制</button>
        <button class="btn-orange" @click="submitRecording">提交试讲</button>
      </div>
    </div>

    <!-- 录音中边缘光晕 -->
    <div v-if="recordState === 'recording'" class="edge-glow" />
  </div>
</template>

<style scoped>
.record-page {
  min-height: 100vh;
  background: #f2f2f7;
  display: flex; flex-direction: column;
  position: relative; overflow: hidden;
}
.record-page.is-recording {
  background: #fff5f5;
}

/* 顶栏 */
.topbar {
  position: sticky; top: 0; z-index: 20;
  display: flex; align-items: center; justify-content: space-between;
  padding: 14px 20px;
  background: rgba(242,242,247,0.95);
  backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
  border-bottom: 0.5px solid rgba(0,0,0,0.08);
}
.record-page.is-recording .topbar {
  background: rgba(255,245,245,0.95);
}
.back-btn {
  width: 32px; height: 32px; border-radius: 50%;
  background: rgba(0,0,0,0.06); border: none;
  font-size: 18px; cursor: pointer; color: var(--text-primary);
  display: flex; align-items: center; justify-content: center;
}
.page-title {
  font-size: 16px; font-weight: 700; color: var(--text-primary);
  flex: 1; text-align: center; margin: 0 8px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.timer-badge {
  font-size: 14px; font-weight: 700; font-variant-numeric: tabular-nums;
  color: var(--text-secondary);
  background: rgba(0,0,0,0.06); border-radius: 20px;
  padding: 4px 10px; min-width: 52px; text-align: center;
}
.timer-badge.timer-active {
  background: rgba(255,59,48,0.12); color: #FF3B30;
}

/* 主体 */
.record-body {
  flex: 1;
  display: flex; flex-direction: column;
  align-items: center; justify-content: center;
  padding: 32px 20px;
  gap: 32px;
}

/* 任务目标 */
.objective-hint {
  max-width: 480px; width: 100%;
  font-size: 13px; color: var(--text-secondary);
  line-height: 1.55;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
  overflow: hidden;
  text-align: center;
  padding: 10px 16px;
  background: rgba(0,0,0,0.04); border-radius: 10px;
}

/* 麦克风区 */
.mic-area {
  position: relative;
  display: flex; flex-direction: column; align-items: center;
  gap: 20px;
}

/* 波形脉冲环 */
.pulse-rings {
  position: absolute; inset: -60px;
  display: flex; align-items: center; justify-content: center;
  pointer-events: none;
}
.ring {
  position: absolute; border-radius: 50%;
  border: 2px solid rgba(255,59,48,0.3);
  animation: ring-expand 2s ease-out infinite;
}
.ring-1 { width: 180px; height: 180px; animation-delay: 0s; }
.ring-2 { width: 230px; height: 230px; animation-delay: 0.5s; }
.ring-3 { width: 280px; height: 280px; animation-delay: 1s; }
@keyframes ring-expand {
  0% { opacity: 0.6; transform: scale(0.85); }
  100% { opacity: 0; transform: scale(1.1); }
}

/* 麦克风按钮 */
.mic-btn {
  width: 120px; height: 120px; border-radius: 50%;
  border: none; cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  position: relative; z-index: 1;
  transition: transform 150ms, box-shadow 150ms;
  box-shadow: 0 8px 32px rgba(0,0,0,0.2);
}
.mic-btn:active:not(:disabled) { transform: scale(0.93); }
.mic-idle { background: #FF9500; color: white; }
.mic-recording { background: #FF3B30; color: white; }
.mic-done { background: #FF9500; color: white; }
.mic-disabled { background: #c7c7cc; color: white; cursor: not-allowed; }

.btn-timer {
  font-size: 24px; font-weight: 800; color: white;
  font-variant-numeric: tabular-nums;
}

@media (min-width: 768px) {
  .mic-btn { width: 160px; height: 160px; }
  .ring-1 { width: 220px; height: 220px; }
  .ring-2 { width: 280px; height: 280px; }
  .ring-3 { width: 340px; height: 340px; }
}

.mic-label {
  font-size: 14px; font-weight: 600; color: var(--text-secondary);
  text-align: center; display: flex; flex-direction: column; align-items: center; gap: 6px;
}
.uploading-hint { font-size: 15px; font-weight: 700; color: var(--text-primary); }
.uploading-sub { font-size: 12px; color: var(--text-3); }

/* 录音完成操作 */
.done-actions {
  display: flex; gap: 14px;
  width: 100%; max-width: 380px;
}
.btn-orange {
  flex: 1; height: 50px; border: none; border-radius: 12px;
  background: #FF9500; color: white;
  font-size: 15px; font-weight: 700; cursor: pointer;
  transition: opacity 150ms;
}
.btn-orange:active { opacity: 0.85; }
.btn-ghost-orange {
  flex: 1; height: 50px; border-radius: 12px;
  background: transparent; color: #FF9500;
  border: 1.5px solid #FF9500;
  font-size: 15px; font-weight: 600; cursor: pointer;
  transition: opacity 150ms;
}
.btn-ghost-orange:active { opacity: 0.7; }

/* 边缘光晕 */
.edge-glow {
  position: fixed; inset: 0; pointer-events: none; z-index: 0;
  border: 4px solid rgba(255,59,48,0.3);
  border-radius: 0;
  animation: glow-pulse 1.5s ease-in-out infinite;
}
@keyframes glow-pulse {
  0%, 100% { border-color: rgba(255,59,48,0.2); box-shadow: inset 0 0 40px rgba(255,59,48,0.05); }
  50% { border-color: rgba(255,59,48,0.5); box-shadow: inset 0 0 60px rgba(255,59,48,0.1); }
}
</style>
