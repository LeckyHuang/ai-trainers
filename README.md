# AI 陪练平台

> 企业内训 AI 练习平台 · 三种陪练模式 · 管理后台 + 学员端双应用

面向企业内训场景的 AI 对话练习平台。企业管理员通过后台配置培训任务并推送给学员，学员通过语音交互完成练习与考核，全程由 AI 提供评分与反馈。支持 SaaS 多租户和私有化独立部署双模式。

---

## 三种陪练模式

| 模式 | 描述 | 状态 |
|------|------|------|
| **知识问答** | 阅读材料 → 语音作答 → AI 即时评分 → 限时考核 | ✅ 已上线 |
| **模拟对练** | AI 扮演虚拟客户，多轮语音对话，结束后多维评分 | ✅ 已上线 |
| **方案试讲** | 录制方案讲解（最长10分钟），AI 从4个维度评估 | ✅ 已上线 |

---

## 技术栈

**后端**
- Python 3.13 + FastAPI + SQLAlchemy 2.0 async
- SQLite（开发）/ MySQL（生产）
- LLM：通义千问（Qwen）
- ASR：豆包（短音频）/ 阿里云百炼 Fun-ASR（长音频）
- TTS：豆包
- WebSocket（模拟对练实时对话）

**前端**
- Vue 3 + Vite + TypeScript + pnpm
- 两个独立应用：`admin/`（管理后台）+ `learning/`（学员端）
- PC + Mobile 双布局，学员端 Mobile-first

**基础设施**
- Nginx（反向代理 + WebSocket 支持）
- Docker / Docker Compose（生产部署）
- ffmpeg（音频格式转换，方案试讲依赖）

---

## 本地开发

### 环境要求

- Python 3.11+
- Node.js 18+，pnpm 8+
- ffmpeg（方案试讲功能需要）

### 启动步骤

```bash
# 1. 克隆项目
git clone https://github.com/LeckyHuang/ai-trainers.git
cd ai-trainers

# 2. 后端依赖
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 3. 配置环境变量
cp .env.example .env
# 编辑 .env，填入 API Key 等必要配置

# 4. 启动后端
uvicorn app.main:app --reload --port 8000

# 5. 启动前端（另开两个终端）
cd admin && pnpm install && pnpm dev
cd learning && pnpm install && pnpm dev --host
```

或直接使用一键启动脚本：

```bash
./start.sh
```

### 服务地址

| 服务 | 地址 |
|------|------|
| 后端 API + 文档 | http://127.0.0.1:8000/docs |
| 管理后台 | http://localhost:5173 |
| 学员端 | http://localhost:5179 |

### 测试账号

| 账号 | 密码 | 角色 |
|------|------|------|
| admin | admin123 | 超级管理员 |
| ceshi | ceshi123 | 企业管理员 |
| lucky | lucky123 | 学员 |

---

## 项目结构

```
ai-trainer-project/
├── backend/                    # FastAPI 后端
│   ├── app/
│   │   ├── api/v1/endpoints/   # 各模块接口（含 presentation.py）
│   │   ├── models/             # SQLAlchemy 数据模型
│   │   ├── services/ai/        # LLM / ASR / TTS 服务层
│   │   └── core/               # 配置、鉴权、中间件
│   ├── requirements.txt
│   └── .env.example
├── admin/                      # 管理后台（Vue 3）
│   └── src/views/              # A01-A15 页面 + SA01-SA03 超管页面
├── learning/                   # 学员端（Vue 3）
│   └── src/views/              # L01-L11 页面 + Presentation 系列
├── DEPLOY-v2.md                # 完整部署指南（含 MySQL 迁移 + Docker 生产）
├── DEPLOYMENT.md               # 原始部署文档
├── frontend-design.md          # UI 设计规范
└── dev-plan.md                 # 完整开发计划与 Roadmap
```

---

## 部署

见 [DEPLOY-v2.md](./DEPLOY-v2.md)，涵盖：

- 裸机（systemd）+ Docker Compose 两套方案
- SQLite → MySQL 迁移脚本
- Nginx 配置（WebSocket 支持、200M 上传限制）
- 方案试讲功能验证步骤
- 上线前 15 项 Checklist

---

## Roadmap

### v1.0（已完成）

- [x] 三级角色体系（超管 / 企业管理员 / 学员）
- [x] 多租户数据隔离
- [x] 知识问答全流程（材料阅读 → 练习 → 考核 → 结果）
- [x] 模拟对练全流程（WebSocket 实时对话 + AI 扮演客户 + 多维评分）
- [x] 方案试讲全流程（10分钟录音 → 长音频 ASR → 4维 LLM 评分）
- [x] AI 题库生成（上传文件 → 自动出题）
- [x] AI 角色画像生成（6维大五人格）
- [x] 任务结果 Excel 导出
- [x] 审计日志
- [x] 站内通知
- [x] 管理后台 PC 端（A01-A15 + SA01）
- [x] 学员端 PC + Mobile 双布局（L01-L11 + Presentation 系列）

### v1.1 待续

- [ ] Prompt 模板管理页（SA02）：代码编辑器 + 版本历史 + 测试沙箱
- [ ] 全局 AI Provider 配置页（SA03）
- [ ] 企业设置页 AI Provider 覆盖（A15）
- [ ] AI 生成任务改为 Celery 异步（防超时）

### 后续版本

- [ ] 流式 WebSocket ASR 降延迟（M2）
- [ ] 支付接入 + License 机制（M3）
- [ ] i18n 国际化（M3）
- [ ] 勋章/成就体系（M3）
- [ ] 打断式语音（M4）

---

## License

Private — 版权归作者所有，未经授权不得用于商业用途。
