# 语音约碰面地点助手

说一句话，帮你和朋友找中间的碰面地点。

按住说话，例如：「我在杭州东站，朋友在蒋村地铁站，在哪碰面合适」。松开后，应用会自动完成语音识别、地址提取、中点搜索、推荐地点，并语音播报结果。

---

## 链路示意图

```mermaid
flowchart TD
    A[用户按住说话] --> B[浏览器录音 webm]
    B --> C[POST /upload 保存音频]
    C --> D[POST /asr 百炼 qwen3-asr-flash]
    D --> E[POST /extract DeepSeek 提取地址与类型]
    E --> F[POST /search 高德地理编码 + 中点 + POI]
    F --> G[POST /finalize DeepSeek 生成播报语]
    G --> H[百炼 qwen3-tts-flash 合成语音]
    H --> I[前端展示文字 / 地点 / 自动播放]

    C -.审核.-> C1{上传成功?}
    D -.审核.-> D1{识别到文字?}
    E -.审核.-> E1{两个地址齐全?}
    F -.审核.-> F1{高德返回有效?}
    G -.审核.-> G1{播报语与音频正常?}
```

**端到端步骤：**

1. 前端 `MediaRecorder` 录音（最长 1 分钟）
2. 上传音频到后端 `storage/`
3. 百炼 ASR 转文字
4. DeepSeek 提取 `address_a`、`address_b`、`category`
5. 高德 Web 服务：两地地理编码 → 算术中点 → 周边 POI（Top 3）
6. DeepSeek 整理自然播报语 → 百炼 TTS（Cherry 音色）→ base64 音频返回
7. 前端展示结果并自动播放

---

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | React、Vite、Axios、手写 CSS |
| 后端 | Python、FastAPI、uvicorn、httpx、aiofiles、python-dotenv |
| 语音识别 | 阿里百炼 `qwen3-asr-flash` |
| 信息提取 / 话术 | DeepSeek `deepseek-v4-flash` |
| 地图 | 高德 Web 服务 API（地理编码、周边搜索） |
| 语音合成 | 阿里百炼 `qwen3-tts-flash`（音色 Cherry） |

---

## 本地运行

### 前置要求

- Node.js 18+
- Python 3.9+（推荐 3.11）
- 百炼、DeepSeek、高德 Web 服务 API Key

### 1. 配置环境变量

```bash
cd backend
cp .env.example .env
```

编辑 `backend/.env`，填入各 Key（见下文「环境变量」）。

### 2. 启动后端（端口 8003）

**macOS / Linux：**

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8003
```

**Windows（PowerShell）：**

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --reload --port 8003
```

健康检查：http://localhost:8003/health  
API 文档：http://localhost:8003/docs

### 3. 启动前端（端口 5175）

新开一个终端：

```bash
cd frontend
npm install
npm run dev
```

浏览器打开：http://localhost:5175

> 前端已配置 `strictPort: true`，若 5175 被占用会直接报错，请先释放端口：`lsof -i :5175`

---

## 环境变量（`backend/.env`）

复制 `backend/.env.example` 后填写，**切勿将真实 Key 提交到 Git**。

```env
# 阿里百炼（ASR / TTS）
DASHSCOPE_API_KEY=your_dashscope_api_key_here
BAILIAN_BASE_URL=https://dashscope.aliyuncs.com

# DeepSeek
DEEPSEEK_API_KEY=your_deepseek_api_key_here
DEEPSEEK_BASE_URL=https://api.deepseek.com

# 高德地图 Web 服务
AMAP_API_KEY=your_amap_api_key_here

# 服务配置
BACKEND_PORT=8003
CORS_ORIGINS=http://localhost:5175
```

---

## API 一览

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/health` | 健康检查 |
| POST | `/upload` | 上传录音文件 |
| POST | `/asr` | 语音转文字 |
| POST | `/extract` | 提取地址与碰面类型 |
| POST | `/search` | 中点搜索推荐地点 |
| POST | `/finalize` | 生成播报语 + TTS 音频 |

---

## 已知限制

- **中点算法**：两地经纬度算术平均，非驾车路线中点；跨江场景可能不够精确。
- **地图展示**：当前仅文字列表，暂无静态地图嵌入。
- **音频格式**：浏览器录音为 webm，部分环境 ASR 识别率有差异。
- **Python 版本**：3.9 可用，Pydantic 类型注解需使用 `Optional` 等兼容写法。
- **CORS**：默认仅放行 `localhost:5175` 与 `127.0.0.1:5175`。
- **TTS**：返回 base64 内联 JSON，适合短播报；长文本需另行优化。
- **外部依赖**：ASR、LLM、地图、TTS 均依赖第三方 API 可用性与配额。

---

## 下一步计划

- [ ] 中点改为高德驾车路线中点
- [ ] 结果页增加高德静态地图
- [ ] 支持更多碰面场景与 POI 类型优化
- [ ] 合并为单一 `/meetup/plan` 编排接口，降低前端往返
- [ ] Python 升级至 3.11+，统一类型注解
- [ ] 部署方案（Docker / 云主机）与生产环境 CORS 配置

---

## 项目结构

```
audio_projects/
├── README.md
├── backend/
│   ├── main.py              # FastAPI 入口
│   ├── config.py            # 读取 backend/.env
│   ├── schemas.py           # 请求/响应模型
│   ├── services/
│   │   ├── asr.py           # 百炼语音识别
│   │   ├── extract.py       # DeepSeek 信息提取
│   │   ├── amap.py          # 高德搜索与中点
│   │   ├── finalize.py      # 播报语生成
│   │   └── tts.py           # 百炼语音合成
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    ├── src/
    │   ├── App.jsx
    │   └── api/             # upload / asr / extract / search / finalize
    ├── package.json
    └── vite.config.js
```
