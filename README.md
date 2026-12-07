# TeachSim AI

师范生虚拟课堂试讲训练系统。完整产品范围见 `产品设计书.docx`。

当前进度：**S0 项目骨架**（前后端可启动 + 健康检查），业务功能尚未实现。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vue 3 + TypeScript + Vite + Element Plus |
| 后端 | Python 3.11 + FastAPI + Pydantic |
| 数据库 | SQLite + SQLAlchemy（S2 起引入） |

## 目录结构

```
.
├── backend/
│   ├── app/
│   │   ├── api/          # 路由
│   │   ├── core/         # 配置
│   │   ├── schemas/      # Pydantic 模型
│   │   └── main.py       # 应用入口
│   ├── tests/            # pytest 测试
│   ├── pyproject.toml    # pytest 配置
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/          # 后端接口封装
│   │   ├── components/
│   │   ├── types/
│   │   ├── App.vue
│   │   └── main.ts
│   ├── vite.config.ts    # /api 代理到 127.0.0.1:8000
│   └── package.json
├── .env.example
└── .gitignore
```

## 环境要求

- Python 3.11+
- Node.js 20+ 与 npm

## 启动步骤

### 1. 后端

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

启动后访问 http://127.0.0.1:8000/api/health ，应返回：

```json
{ "status": "ok", "service": "TeachSim AI", "version": "0.1.0" }
```

### 2. 前端

另开一个终端：

```powershell
cd frontend
npm install
npm run dev
```

打开 http://localhost:5173 ，页面上的「后端连接状态」应显示 **在线**。

> 后端需在 8000 端口运行；前端通过 Vite 代理把 `/api` 转发到后端，因此不需要额外配置跨域。
> 如需直连后端，可在 `frontend/.env` 中设置 `VITE_API_BASE_URL=http://127.0.0.1:8000/api`。

### 3. 环境变量（可选）

根目录 `.env.example` 复制为 `.env` 后按需修改，默认值即可直接运行。
后端从 `backend/` 目录启动时读取 `backend/.env`；从仓库根目录启动时读取根目录 `.env`。

## 测试步骤

后端：

```powershell
cd backend
.\.venv\Scripts\python -m pytest -v
```

前端类型检查与构建：

```powershell
cd frontend
npm run typecheck
npm run build
```

## 已知限制（S0）

- 仅有 `GET /api/health` 一个接口，没有任何业务接口、页面或数据模型。
- 未接入数据库、文件解析、LLM、ASR、TTS。
- 前端只有健康检查面板，五个业务页面（工作台、课程准备、学生配置、试讲课堂、复盘报告）在 S1 实现。
- 仅面向桌面浏览器，未做移动端适配。
- 未提供删除、导出等数据管理能力。
