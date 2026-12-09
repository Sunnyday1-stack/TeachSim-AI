// 统一的 fetch 封装：所有 API 模块共用
// 职责：拼 URL → 带 JSON 头 → 非成功状态抛 ApiError（带后端 detail 中文提示）

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? '/api'

/** 带状态码的错误：页面据此区分 404（资源不存在）和 409（状态冲突）等 */
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      // 只有 JSON 字符串体才带 Content-Type；FormData 必须让浏览器自己设
      // （multipart 要带 boundary 分隔符，手动设 application/json 会把文件搞坏）
      ...(typeof options.body === 'string' ? { 'Content-Type': 'application/json' } : {}),
      ...options.headers,
    },
  })

  if (!response.ok) {
    // FastAPI 校验失败/HTTPException 的响应体是 { detail: "..." }，直接透传给用户看
    let detail = `请求失败：HTTP ${response.status}`
    try {
      const data = (await response.json()) as { detail?: unknown }
      if (data?.detail) detail = String(data.detail)
    } catch {
      // 响应不是 JSON（如 502 网关错误页），保留默认提示
    }
    throw new ApiError(response.status, detail)
  }

  // 204 No Content：删除等操作的应答没有 body，response.json() 会抛异常，先短路返回
  if (response.status === 204) return undefined as T

  return (await response.json()) as T
}
