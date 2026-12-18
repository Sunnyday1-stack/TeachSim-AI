<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

/**
 * 板书画布（S4）：盖在课件/黑板上方的一层透明 canvas，支持勾圈点画。
 *
 * 设计要点：
 * - 笔迹按 pageKey 分页保存（内存 Map）。翻页/切黑板再回来，笔迹还在；
 *   后端还没存板书，所以刷新页面会丢——等后端加 events/board 字段再接。
 * - 坐标存「归一化 0~1」而不是像素：窗口缩放、全屏切换后重画，笔迹不会错位。
 * - 橡皮用 destination-out 合成：在透明层上「擦掉」，而不是涂白盖住课件。
 * - enabled=false 时 pointer-events:none，画布不拦截点击，课件还能正常点。
 */
interface Point {
  x: number
  y: number
}

interface Stroke {
  points: Point[]
  color: string
  width: number
  eraser: boolean
}

const props = defineProps<{
  pageKey: string
  enabled: boolean
  color: string
  width: number
  eraser: boolean
}>()

const canvasEl = ref<HTMLCanvasElement | null>(null)
const strokes = new Map<string, Stroke[]>()
let current: Stroke | null = null
let observer: ResizeObserver | null = null

function getCtx(): CanvasRenderingContext2D | null {
  return canvasEl.value?.getContext('2d') ?? null
}

/** canvas 的 CSS 尺寸变了（列宽变化/全屏）就重设分辨率并重画 */
function resize(): void {
  const c = canvasEl.value
  if (!c) return
  const rect = c.getBoundingClientRect()
  const dpr = window.devicePixelRatio || 1
  c.width = Math.max(1, Math.round(rect.width * dpr))
  c.height = Math.max(1, Math.round(rect.height * dpr))
  redraw()
}

function drawStroke(s: Stroke): void {
  const c = canvasEl.value
  const g = getCtx()
  if (!c || !g || s.points.length === 0) return

  g.save()
  g.globalCompositeOperation = s.eraser ? 'destination-out' : 'source-over'
  g.strokeStyle = s.color
  g.lineWidth = s.width * (window.devicePixelRatio || 1)
  g.lineCap = 'round'
  g.lineJoin = 'round'
  g.beginPath()
  s.points.forEach((p, i) => {
    const x = p.x * c.width
    const y = p.y * c.height
    if (i === 0) g.moveTo(x, y)
    else g.lineTo(x, y)
  })
  // 单击（只有一个点）也要留个圆点：往右挪一点点再画
  if (s.points.length === 1) {
    g.lineTo(s.points[0].x * c.width + 0.01, s.points[0].y * c.height)
  }
  g.stroke()
  g.restore()
}

function redraw(): void {
  const c = canvasEl.value
  const g = getCtx()
  if (!c || !g) return
  g.clearRect(0, 0, c.width, c.height)
  for (const s of strokes.get(props.pageKey) ?? []) drawStroke(s)
  if (current) drawStroke(current)
}

/** 指针位置 → 归一化坐标 */
function toPoint(e: PointerEvent): Point | null {
  const c = canvasEl.value
  if (!c) return null
  const rect = c.getBoundingClientRect()
  if (rect.width === 0 || rect.height === 0) return null
  return {
    x: (e.clientX - rect.left) / rect.width,
    y: (e.clientY - rect.top) / rect.height,
  }
}

function onPointerDown(e: PointerEvent): void {
  if (!props.enabled) return
  const p = toPoint(e)
  if (!p) return
  canvasEl.value?.setPointerCapture(e.pointerId) // 拖出画布外也继续跟手
  current = { points: [p], color: props.color, width: props.width, eraser: props.eraser }
  drawStroke(current)
}

function onPointerMove(e: PointerEvent): void {
  if (!current) return
  const p = toPoint(e)
  if (!p) return
  current.points.push(p)
  redraw() // 整页重画：笔迹不多，够快；换来的是撤销/擦除逻辑永远一致
}

function onPointerUp(): void {
  if (!current) return
  const list = strokes.get(props.pageKey) ?? []
  list.push(current)
  strokes.set(props.pageKey, list)
  current = null
}

/** 撤销一笔（当前页） */
function undo(): void {
  const list = strokes.get(props.pageKey)
  if (!list?.length) return
  list.pop()
  redraw()
}

/** 清空当前页笔迹 */
function clear(): void {
  strokes.set(props.pageKey, [])
  redraw()
}

defineExpose({ undo, clear })

// 换页/切黑板：丢掉画到一半的笔画，重画新页的笔迹
watch(
  () => props.pageKey,
  () => {
    current = null
    redraw()
  },
)

onMounted(() => {
  resize()
  if (canvasEl.value) {
    observer = new ResizeObserver(resize)
    observer.observe(canvasEl.value)
  }
})

onBeforeUnmount(() => {
  observer?.disconnect()
  observer = null
})
</script>

<template>
  <canvas
    ref="canvasEl"
    class="board-canvas"
    :class="{ 'is-active': enabled }"
    @pointerdown="onPointerDown"
    @pointermove="onPointerMove"
    @pointerup="onPointerUp"
    @pointercancel="onPointerUp"
    @pointerleave="onPointerUp"
  />
</template>

<style scoped>
.board-canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none; /* 画笔关着时不挡课件的点击 */
  touch-action: none; /* 触屏上画线，不要触发页面滚动/缩放 */
  z-index: 3;
}

.board-canvas.is-active {
  pointer-events: auto;
  cursor: crosshair;
}
</style>
