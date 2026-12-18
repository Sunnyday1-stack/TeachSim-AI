# TeachSim AI

面向师范生的 AI 虚拟课堂试讲训练系统：**建课备课 → 配置学生 → 模拟课堂 → 可追溯复盘报告**，在浏览器里完成一次完整的模拟试讲。

- 后端：Python 3.11 + FastAPI + SQLAlchemy + SQLite
- 前端：Vue 3 + TypeScript + Vite + Element Plus（深色「夜课 · 黑板」主题）
- AI 能力：DeepSeek 大模型（AI 学生智能体 / 教案步骤建议）+ 本地 faster-whisper（中文语音转写）
- 测试：后端 79 个 pytest 用例全部通过

> 完整产品范围与设计见 [产品设计书.docx](产品设计书.docx)，开发过程、技术决策与踩坑记录见 [开发笔记.md](开发笔记.md)。

## 功能概览

### 1. 三步建课

- **新建课程**：填写课程名称、学科、年级、时长、课堂模式（普通 / 语言课堂）、教学目标、核心知识点、教学步骤；提供「填入示例」按钮用于快速演示
- **课件与步骤**：上传图片或 HTML 课件（带真实缩略图与大图预览，支持替换确认、单页删除）；上传 `.docx / .txt / .md` 教案，AI 生成教学目标、知识点与教学步骤建议，可预览并一键采用
- **学生配置**：配置 3~5 名学生（姓名、知识水平、参与度、提问倾向、性格标签、人设提示词）；内置全局预设学生库，按低 / 中 / 高三档展示 6 个预设，支持「导入」和「存为预设」

### 2. 模拟课堂

- **规则调度引擎**：识别教师发言类型（提问 / 点名 / 陈述 / 回答），按规则选择回应学生，维护每个学生的理解与误解状态
- **AI 学生智能体**：三层提示词（课堂骨架规则 + 学生人设 + 最近对话 / 当前步骤 / 教学目标 / 核心知识点）；当 LLM 返回异常、超时或未配置密钥时自动回退到模板回应
- **语音输入**：浏览器 MediaRecorder 录音 → 上传后端由本地 faster-whisper 转写为中文 → 自动填入发言框（不依赖 Google 语音服务）
- **课堂演示**：课件页与黑板模式一键切换；画笔、橡皮、撤销、清空；全屏演示；← / → 翻页
- **学生朗读**：使用浏览器内置语音合成朗读学生回应（可开关、可单条重读）
- **即时反馈**：学生气泡（头像、理解 / 未理解标签）、三点思考动画、「学生正在思考中…」提示、事件时间线

### 3. 复盘报告

- **结论优先**：改进建议与课堂亮点并排展示
- **课堂摘要**：8 项课堂指标（发言次数、学生回应次数、理解次数、误解次数等）
- **知识点覆盖**：按核心知识点展示覆盖情况与对应标签
- **课堂流程复现**：按时间顺序还原教师发言、触发类型、命中知识点、回应学生及回应结果、翻页记录
- **学生表现**：每位学生的知识水平、人设、回应次数、理解 / 误解统计、已掌握与曾误解概念、回应原话列表
- **导出**：支持浏览器打印 / 另存为 PDF（打印时自动切换浅色纸面样式）

### 4. 体验细节

- 全站顶部导航、面包屑与每页返回入口、404 兜底
- 路由转场、列表错峰入场、按钮悬停反馈、骨架屏与错误重试
- 响应式适配移动端（≤760px）

## 快速开始

环境要求：Python 3.11+、Node.js 20+。

### 后端（8000）

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
Copy-Item ..\.env.example .env
# 编辑 backend\.env，填写 TEACHSIM_DEEPSEEK_API_KEY（不填也能启动，学生回应会回退模板）
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

> 请在 `backend` 目录内启动：配置文件、SQLite 数据库、上传目录与模型目录均使用相对路径。
> 首次启动会创建 `backend/teachsim.db` 并自动播种 6 个预设学生。

macOS / Linux 将激活与 Python 路径替换为 `source .venv/bin/activate`、`.venv/bin/python`。

### 前端（5173）

```powershell
cd frontend
npm install
npm run dev
```

打开 <http://localhost:5173>，Vite 已将 `/api` 代理到 `http://127.0.0.1:8000`；后端健康检查见 <http://127.0.0.1:8000/api/health>。

### 环境变量（`backend/.env`）

| 变量 | 说明 | 默认值 |
|---|---|---|
| `TEACHSIM_DEEPSEEK_API_KEY` | DeepSeek API Key；留空时 AI 学生回退模板 | 空 |
| `TEACHSIM_LLM_MODEL` | 对话模型 | `deepseek-chat` |
| `TEACHSIM_WHISPER_MODEL` | 本地语音转写模型：`small` / `base` / `tiny` | `small` |
| `TEACHSIM_CORS_ORIGINS` | 允许跨域的前端地址 JSON 数组 | `["http://localhost:5173","http://127.0.0.1:5173"]` |

### 语音转写模型

默认使用 `small`（约 483MB）。首次点「说话」时，后端会优先加载本地目录 `backend/models/faster-whisper-small/`（需包含 `model.bin` 等文件）；若目录不存在，则通过 `hf-mirror.com` 自动下载（需联网）。

国内网络推荐提前从 ModelScope 下载 `Systran/faster-whisper-small` 到 `backend/models/faster-whisper-small/`。内存较小的机器（如 2GB 内存服务器）建议设置 `TEACHSIM_WHISPER_MODEL=base`。

## 演示素材

`test_assets/` 提供一套「光的直线传播（物理 · 初二）」演示文件：

- `slide01_导入.html`、`slide02_实验探究.html`、`slide03_小结.html`：三页 HTML 课件
- `教案_光的直线传播.docx`：可上传用于体验 AI 教案分析

在「新建试讲」页点击「填入示例」，课程名填 `光的直线传播`、学科 `物理`、年级 `初二`，即可与上述素材配套演示。

## 测试与构建

```powershell
# 后端测试（79 passed）
cd backend
.\.venv\Scripts\python -m pytest -q

# 前端类型检查与生产构建
cd frontend
npm run typecheck
npm run build
```

## 目录结构

```
.
├── backend/
│   ├── app/
│   │   ├── api/          # 课程、会话、教师发言、报告、预设学生、语音转写路由
│   │   ├── core/         # 配置、数据库与预设播种
│   │   ├── models/       # SQLAlchemy 模型
│   │   ├── schemas/      # Pydantic 面单
│   │   ├── services/     # 调度、AI 学生回应、提示词、LLM 客户端、语音转写、报告生成
│   │   └── main.py
│   ├── tests/            # 79 个 pytest 用例
│   └── requirements.txt
├── frontend/
│   ├── public/
│   └── src/
│       ├── api/          # 接口封装
│       ├── components/   # 导航、页面面包屑、标签编辑器、画笔黑板
│       ├── composables/  # 录音与朗读
│       ├── styles/       # 夜课 · 黑板主题 token
│       ├── views/        # 8 个页面
│       └── router/
├── test_assets/          # 演示课件与教案
├── 产品设计书.docx
├── 开发笔记.md
└── .env.example
```

## 已知限制

- **语言课堂模式**：目前为前端演示态（标识、提示语与界面差异），未做专门落库与课堂行为分支
- **板书笔迹**：按页保存在浏览器内存，刷新页面会丢失，尚未持久化到后端
- **语音转写**：本地 CPU 推理，第一次加载模型需数秒；无麦克风或拒绝授权时自动回退打字输入
- **学生朗读**：依赖浏览器 Web Speech Synthesis（Chrome 支持最好），不是服务端 TTS
- **单机单用户**：未实现登录与多租户隔离，定位为个人试讲训练工具
