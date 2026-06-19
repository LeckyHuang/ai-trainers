# AI 陪练平台 · 部署指南 v2

> 适用版本：v1.1（含方案试讲模式）  
> 适用场景：单机独立部署（standalone 模式），Ubuntu 22.04 LTS  
> 面向读者：负责服务器部署的开发同事，可配合 vibe coding 工具执行  
> 关联文档：`DEPLOYMENT.md`（v1 基础参考）、`dev-plan.md`（完整技术设计）

---

## 0. 本次版本变更速览

| 类别 | 内容 |
|------|------|
| 新功能 | 方案试讲模式（presentation）：录音 → ASR → 4 维 LLM 评分 |
| 新文件 | `backend/app/api/v1/endpoints/presentation.py` |
| 修改文件 | `asr_service.py`（新增 `transcribe_long` 长音频方法）、`router.py`、前端多处 |
| 新依赖 | 无新增 Python 包；服务器需安装 `ffmpeg`（ASR 音频格式转换必需） |
| 数据库 | **无 schema 变更**，方案试讲复用现有 `task_submissions` + `submission_answers` 表 |

---

## 一、前置检查（上线前必读）

在执行任何更新操作前，先确认以下状态：

```bash
# 1. 当前服务是否正常运行
sudo systemctl status ai-trainer-api

# 2. 确认当前数据库类型
grep DATABASE_URL /opt/ai-trainer/backend/.env

# 3. 确认已有数据量（决定是否需要做数据迁移）
# SQLite 情况：
ls -lh /opt/ai-trainer/backend/data/ai_trainer.db

# MySQL 情况：
mysql -u aitrainer -p ai_trainer -e "SELECT COUNT(*) FROM users;"

# 4. 备份现有数据（无论如何先备份）
cp -r /opt/ai-trainer/backend/data /opt/ai-trainer/backup-$(date +%Y%m%d)
mysqldump -u aitrainer -p ai_trainer > /opt/ai-trainer/backup-$(date +%Y%m%d)/mysql_dump.sql 2>/dev/null || echo "MySQL未启用，跳过"
```

---

## 二、SQLite → MySQL 迁移（如服务器仍在用 SQLite）

> **跳过条件**：如果 `grep DATABASE_URL /opt/ai-trainer/backend/.env` 已经是 `mysql+aiomysql://...`，跳过本节。

### 2.1 安装并配置 MySQL

```bash
sudo apt update
sudo apt install -y mysql-server

# 安全初始化（设置 root 密码，删除匿名用户）
sudo mysql_secure_installation

# 创建业务库和账号
sudo mysql -u root -p << 'EOF'
CREATE DATABASE ai_trainer CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'aitrainer'@'localhost' IDENTIFIED BY '请替换为强密码';
GRANT ALL PRIVILEGES ON ai_trainer.* TO 'aitrainer'@'localhost';
FLUSH PRIVILEGES;
EOF
```

### 2.2 导出 SQLite 数据

在服务器上运行以下脚本，将 SQLite 数据导出为 JSON：

```bash
cd /opt/ai-trainer/backend
source venv/bin/activate

python3 << 'PYEOF'
import asyncio, json
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy import text

SQLITE_URL = "sqlite+aiosqlite:///./data/ai_trainer.db"
TABLES = [
    "users", "files", "question_banks", "questions",
    "personas", "tasks", "task_materials", "task_question_banks",
    "task_personas", "task_assignments", "task_submissions",
    "submission_answers", "roleplay_sessions",
    "material_reading_progress", "notifications",
    "audit_logs", "system_configs",
]

async def export():
    engine = create_async_engine(SQLITE_URL)
    Session = async_sessionmaker(engine)
    data = {}
    async with Session() as db:
        for table in TABLES:
            try:
                result = await db.execute(text(f"SELECT * FROM {table}"))
                rows = [dict(r._mapping) for r in result]
                data[table] = rows
                print(f"  {table}: {len(rows)} 条")
            except Exception as e:
                print(f"  {table}: 跳过（{e}）")
    with open("/tmp/sqlite_export.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, default=str, indent=2)
    print(f"\n导出完成 → /tmp/sqlite_export.json")
    await engine.dispose()

asyncio.run(export())
PYEOF
```

### 2.3 切换到 MySQL 并建表

```bash
# 修改 .env
sed -i 's|DATABASE_URL=sqlite.*|DATABASE_URL=mysql+aiomysql://aitrainer:请替换为强密码@127.0.0.1:3306/ai_trainer?charset=utf8mb4|' \
    /opt/ai-trainer/backend/.env

# 验证
grep DATABASE_URL /opt/ai-trainer/backend/.env

# 建表（create_all 会根据 ORM models 自动建所有表）
cd /opt/ai-trainer/backend
source venv/bin/activate
python3 -c "
import asyncio
from app.db.database import init_db
asyncio.run(init_db())
print('MySQL 建表完成')
"
```

### 2.4 导入数据到 MySQL

```bash
python3 << 'PYEOF'
import asyncio, json
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy import text
from app.core.config import settings

async def import_data():
    with open("/tmp/sqlite_export.json", encoding="utf-8") as f:
        data = json.load(f)

    engine = create_async_engine(settings.DATABASE_URL)
    Session = async_sessionmaker(engine)

    # 导入顺序（遵循外键依赖）
    ORDER = [
        "users", "files", "question_banks", "questions",
        "personas", "tasks", "task_materials", "task_question_banks",
        "task_personas", "task_assignments", "task_submissions",
        "submission_answers", "roleplay_sessions",
        "material_reading_progress", "notifications",
        "audit_logs", "system_configs",
    ]

    async with Session() as db:
        await db.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for table in ORDER:
            rows = data.get(table, [])
            if not rows:
                continue
            cols = list(rows[0].keys())
            col_str = ", ".join(f"`{c}`" for c in cols)
            ph_str = ", ".join(f":{c}" for c in cols)
            stmt = text(f"INSERT IGNORE INTO `{table}` ({col_str}) VALUES ({ph_str})")
            for row in rows:
                try:
                    await db.execute(stmt, row)
                except Exception as e:
                    print(f"  跳过 {table} 一行: {e}")
            await db.commit()
            print(f"  {table}: {len(rows)} 条导入完成")
        await db.execute(text("SET FOREIGN_KEY_CHECKS=1"))
        await db.commit()
    await engine.dispose()
    print("\n数据导入完成")

asyncio.run(import_data())
PYEOF
```

### 2.5 验证迁移结果

```bash
mysql -u aitrainer -p ai_trainer -e "
SELECT 'users' AS t, COUNT(*) AS n FROM users
UNION ALL SELECT 'tasks', COUNT(*) FROM tasks
UNION ALL SELECT 'task_submissions', COUNT(*) FROM task_submissions;
"
```

数量与 SQLite 导出时一致即可。

---

## 三、安装 ffmpeg（新依赖，方案试讲必需）

方案试讲的长音频 ASR 需要 ffmpeg 做格式转换（webm/mp4 → mp3）：

```bash
sudo apt install -y ffmpeg

# 验证
ffmpeg -version | head -1
# 期望输出：ffmpeg version 4.x 或 6.x
```

---

## 四、更新代码并重启服务

### 4.1 拉取最新代码

```bash
cd /opt/ai-trainer
git pull origin main   # 或你的主分支名

# 如果是压缩包部署，上传新包后解压覆盖
```

### 4.2 更新 Python 依赖

```bash
cd /opt/ai-trainer/backend
source venv/bin/activate
pip install -r requirements.txt   # aiomysql 等依赖此前已有，确认无新包缺失
```

### 4.3 方案试讲：创建音频上传目录

```bash
mkdir -p /opt/ai-trainer/data/uploads/presentation
# 如果 UPLOAD_DIR 配置了自定义路径，相应修改：
# mkdir -p ${UPLOAD_DIR}/presentation
```

### 4.4 重启后端服务

```bash
sudo systemctl restart ai-trainer-api
sudo systemctl status ai-trainer-api   # 确认 active (running)

# 观察启动日志（等 5 秒看有无报错）
sudo journalctl -u ai-trainer-api -n 30 --no-pager
```

### 4.5 重建前端并更新静态文件

```bash
# 管理后台
cd /opt/ai-trainer/admin
pnpm install
pnpm build
sudo rsync -a --delete dist/ /var/www/ai-trainer/admin/

# 学员端
cd /opt/ai-trainer/learning
pnpm install
pnpm build
sudo rsync -a --delete dist/ /var/www/ai-trainer/app/

# 重载 Nginx（静态文件立即生效）
sudo nginx -t && sudo systemctl reload nginx
```

---

## 五、Docker 生产配置（可选，推荐新客户使用）

> 如果服务器已经用 systemd + 裸机部署且运行稳定，**可以跳过本节，保持现状**。  
> Docker 方案适合：全新服务器部署、多客户实例隔离、需要更方便的迁移能力。

### 5.1 服务器安装 Docker

```bash
curl -fsSL https://get.docker.com | bash
sudo usermod -aG docker $USER
newgrp docker

# 安装 Docker Compose v2
sudo apt install -y docker-compose-plugin
docker compose version   # 确认 v2.x
```

### 5.2 项目目录结构（Docker 模式）

```
/opt/ai-trainer/
├── docker-compose.yml        ← 主编排文件
├── .env                      ← 所有密钥（chmod 600）
├── nginx/
│   └── default.conf          ← Nginx 配置
├── backend/                  ← 代码目录（git clone 的内容）
│   ├── Dockerfile
│   └── ...
├── admin/                    ← 管理后台代码
├── learning/                 ← 学员端代码
└── data/
    ├── mysql/                ← MySQL 数据卷（自动创建）
    └── uploads/              ← 上传文件持久化
```

### 5.3 创建 backend/Dockerfile

```bash
cat > /opt/ai-trainer/backend/Dockerfile << 'EOF'
FROM python:3.11-slim

# 安装 ffmpeg（方案试讲 ASR 音频格式转换必需）
RUN apt-get update && apt-get install -y ffmpeg && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
EOF
```

### 5.4 创建 nginx/default.conf

```bash
mkdir -p /opt/ai-trainer/nginx
cat > /opt/ai-trainer/nginx/default.conf << 'EOF'
# HTTP → HTTPS 重定向
server {
    listen 80;
    server_name _;
    return 301 https://$host$request_uri;
}

# 学员端
server {
    listen 443 ssl http2;
    server_name 你的域名.com;

    ssl_certificate     /etc/nginx/ssl/fullchain.pem;
    ssl_certificate_key /etc/nginx/ssl/privkey.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;

    gzip on;
    gzip_types text/plain text/css application/json application/javascript;
    gzip_min_length 1024;

    location / {
        root /var/www/app;
        try_files $uri $uri/ /index.html;
        expires 1h;
    }

    location ~* \.(js|css|woff2|png|jpg)$ {
        root /var/www/app;
        expires 7d;
        add_header Cache-Control "public, immutable";
    }

    # API（含方案试讲 /api/v1/presentation/）
    location /api/v1/ {
        proxy_pass http://api:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 180s;      # 方案试讲 ASR+LLM 最长约 120s
        proxy_send_timeout 180s;
        client_max_body_size 200M;    # 方案试讲支持最长 10 分钟录音，约 50-100MB
    }

    # WebSocket（模拟对练）
    location /ws/ {
        proxy_pass http://api:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 3600s;
    }
}

# 管理后台
server {
    listen 443 ssl http2;
    server_name admin.你的域名.com;

    ssl_certificate     /etc/nginx/ssl/fullchain.pem;
    ssl_certificate_key /etc/nginx/ssl/privkey.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;

    gzip on;
    gzip_types text/plain text/css application/json application/javascript;

    location / {
        root /var/www/admin;
        try_files $uri $uri/ /index.html;
        expires 1h;
    }

    location ~* \.(js|css|woff2)$ {
        root /var/www/admin;
        expires 7d;
        add_header Cache-Control "public, immutable";
    }

    location /api/v1/ {
        proxy_pass http://api:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 180s;
        client_max_body_size 200M;
    }
}
EOF
```

将 SSL 证书复制到指定位置：

```bash
mkdir -p /opt/ai-trainer/nginx/ssl
# Let's Encrypt 证书路径（certbot 申请后）：
cp /etc/letsencrypt/live/你的域名.com/fullchain.pem /opt/ai-trainer/nginx/ssl/
cp /etc/letsencrypt/live/你的域名.com/privkey.pem  /opt/ai-trainer/nginx/ssl/
chmod 600 /opt/ai-trainer/nginx/ssl/privkey.pem
```

### 5.5 创建 docker-compose.yml

```bash
cat > /opt/ai-trainer/docker-compose.yml << 'EOF'
services:

  db:
    image: mysql:8.0
    restart: always
    environment:
      MYSQL_DATABASE: ai_trainer
      MYSQL_USER: aitrainer
      MYSQL_PASSWORD: ${DB_PASSWORD}
      MYSQL_ROOT_PASSWORD: ${DB_ROOT_PASSWORD}
    command: >
      --character-set-server=utf8mb4
      --collation-server=utf8mb4_unicode_ci
      --default-authentication-plugin=mysql_native_password
    volumes:
      - ./data/mysql:/var/lib/mysql
    healthcheck:
      test: ["CMD", "mysqladmin", "ping", "-h", "localhost", "-u", "aitrainer", "-p${DB_PASSWORD}"]
      interval: 10s
      timeout: 5s
      retries: 5

  api:
    build: ./backend
    restart: always
    env_file: .env
    environment:
      DATABASE_URL: mysql+aiomysql://aitrainer:${DB_PASSWORD}@db:3306/ai_trainer?charset=utf8mb4
    volumes:
      - ./data/uploads:/app/uploads
    depends_on:
      db:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "python3", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"]
      interval: 30s
      timeout: 10s
      retries: 3

  nginx:
    image: nginx:alpine
    restart: always
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx/default.conf:/etc/nginx/conf.d/default.conf:ro
      - ./nginx/ssl:/etc/nginx/ssl:ro
      - ./data/admin-dist:/var/www/admin:ro
      - ./data/app-dist:/var/www/app:ro
    depends_on:
      - api

EOF
```

### 5.6 创建 .env（Docker 模式）

```bash
cat > /opt/ai-trainer/.env << 'EOF'
# ── 数据库密码（Docker Compose 变量） ────────────────────────
DB_PASSWORD=请替换为强密码_至少16位
DB_ROOT_PASSWORD=请替换为root强密码

# ── 应用配置 ─────────────────────────────────────────────────
DEPLOYMENT_MODE=standalone
SECRET_KEY=请用下方命令生成: python3 -c "import secrets; print(secrets.token_hex(32))"
ACCESS_TOKEN_EXPIRE_MINUTES=60
REFRESH_TOKEN_EXPIRE_DAYS=7

# ── 文件存储 ─────────────────────────────────────────────────
UPLOAD_DIR=/app/uploads

# ── LLM ─────────────────────────────────────────────────────
LLM_PROVIDER=qwen
QWEN_API_KEY=你的Qwen_API_Key
QWEN_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
QWEN_MODEL=qwen-plus

# ── ASR ─────────────────────────────────────────────────────
ASR_PROVIDER=doubao
DOUBAO_APP_ID=你的APP_ID
DOUBAO_ACCESS_KEY=你的ACCESS_KEY
DOUBAO_SECRET_KEY=你的SECRET_KEY

# ── TTS ─────────────────────────────────────────────────────
TTS_PROVIDER=browser
# TTS_PROVIDER=minimax
# MINIMAX_API_KEY=你的MiniMax_API_Key

# ── CORS（填写实际对外域名）─────────────────────────────────
CORS_ORIGINS=https://你的域名.com,https://admin.你的域名.com
EOF

chmod 600 /opt/ai-trainer/.env
```

### 5.7 构建前端并放到 data 目录

```bash
# 管理后台
cd /opt/ai-trainer/admin
cat > .env.production << EOF
VITE_API_BASE_URL=https://你的域名.com/api/v1
EOF
pnpm install && pnpm build
mkdir -p /opt/ai-trainer/data/admin-dist
rsync -a --delete dist/ /opt/ai-trainer/data/admin-dist/

# 学员端
cd /opt/ai-trainer/learning
cat > .env.production << EOF
VITE_API_BASE_URL=https://你的域名.com/api/v1
EOF
pnpm install && pnpm build
mkdir -p /opt/ai-trainer/data/app-dist
rsync -a --delete dist/ /opt/ai-trainer/data/app-dist/
```

### 5.8 首次启动

```bash
cd /opt/ai-trainer

# 构建并启动所有服务
docker compose up -d --build

# 等待 db 健康检查通过（约 30s）
docker compose ps

# 初始化数据库（首次）
docker compose exec api python3 -c "
import asyncio
from app.db.database import init_db
asyncio.run(init_db())
print('数据库初始化完成')
"

# 创建超管账号（首次）
docker compose exec api python3 -c "
import asyncio, uuid
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.core.config import settings
from app.core.security import hash_password
from app.models.user import User

async def create():
    engine = create_async_engine(settings.DATABASE_URL)
    Session = async_sessionmaker(engine)
    async with Session() as db:
        admin = User(
            id=str(uuid.uuid4()),
            username='admin',
            password_hash=hash_password('初始密码请立即修改'),
            role='superadmin',
            display_name='超级管理员',
            is_active=True,
        )
        db.add(admin)
        await db.commit()
    print('超管账号创建完成')
    await engine.dispose()

asyncio.run(create())
"
```

### 5.9 常用 Docker 运维命令

```bash
# 查看所有服务状态
docker compose ps

# 查看 API 日志
docker compose logs -f api

# 查看 Nginx 日志
docker compose logs -f nginx

# 重启单个服务
docker compose restart api

# 更新代码后重新构建 API
git pull
docker compose up -d --build api

# 完全停止
docker compose down

# 停止并清除数据卷（危险！会删除数据库数据）
# docker compose down -v   # 慎用，会删 MySQL 数据
```

---

## 六、方案试讲功能验证

部署完成后，验证新功能正常工作：

```bash
# 1. 确认新 endpoint 已注册
curl https://你的域名.com/api/v1/docs | grep -i presentation
# 或直接访问 https://你的域名.com/api/v1/docs 查看 Swagger

# 2. 确认 ffmpeg 可用（Docker 模式）
docker compose exec api ffmpeg -version | head -1

# 3. 确认 ffmpeg 可用（裸机模式）
/opt/ai-trainer/backend/venv/bin/python3 -c "import shutil; print(shutil.which('ffmpeg'))"
# 期望输出：/usr/bin/ffmpeg（非 None）
```

**前端验证路径**：

1. 管理后台 → 创建任务 → 应看到「知识问答 / 模拟对练 / **方案试讲**」三个选项
2. 学员端 → 首页任务列表 → 方案试讲任务应显示**橙色**麦克风图标
3. 点击进入 → 任务介绍页 → 开始录制页（橙色大按钮）→ 完成后自动跳转评分结果页

---

## 七、上线前最终 Checklist

以下每项都需要人工确认，打钩后方可对外开放：

### 安全
- [ ] `.env` 文件权限为 600：`stat /opt/ai-trainer/backend/.env | grep "Uid\|Gid\|Access"`
- [ ] `SECRET_KEY` 已改为随机生成的 64 位 hex（不是默认的 `changeme`）
- [ ] `DEFAULT_ADMIN_PASSWORD` 已在首次登录后修改
- [ ] MySQL 账号未使用 root，且密码强度足够（12位以上含大小写数字特殊字符）
- [ ] 数据库端口（3306）未对公网开放：`sudo ufw status | grep 3306`（应为 DENY 或不存在）
- [ ] 服务器防火墙仅开放 80/443/22：`sudo ufw status`

### API 与功能
- [ ] `GET /health` 返回 200：`curl -s https://你的域名.com/health | python3 -m json.tool`
- [ ] 管理后台可登录：`https://admin.你的域名.com`
- [ ] 学员端可登录：`https://你的域名.com`
- [ ] WebSocket 对练功能正常（Nginx proxy 已配置 `Upgrade`）
- [ ] 方案试讲：能录音、能上传、能返回评分结果
- [ ] AI API Keys 已填写且可用（Qwen + 豆包 ASR，最低必需）

### 文件上传
- [ ] 上传目录存在且权限正确：
  ```bash
  ls -la /opt/ai-trainer/data/uploads/
  # presentation/ 子目录必须存在
  ```
- [ ] Nginx `client_max_body_size` 已设为 200M（方案试讲长录音）

### 性能与超时
- [ ] Nginx `proxy_read_timeout` 已设为 180s 以上（方案试讲 ASR+LLM 约 60-120s）
- [ ] systemd 或 Docker Compose 已配置 `restart: always`（服务崩溃自动恢复）

### 数据
- [ ] 如果做了 SQLite→MySQL 迁移：验证用户数量与原库一致
- [ ] 历史上传文件已迁移到新 `UPLOAD_DIR`：
  ```bash
  # 如路径有变化，从旧路径 rsync：
  rsync -a /旧路径/uploads/ /新路径/uploads/
  ```

### SSL
- [ ] HTTPS 证书有效：`curl -vI https://你的域名.com 2>&1 | grep "SSL certificate"`
- [ ] 证书自动续期已配置（Let's Encrypt）：
  ```bash
  sudo systemctl status certbot.timer   # 应为 active
  # 或 Docker 模式手动续期加 cron
  ```

---

## 八、日常运维快查

### 裸机模式

```bash
# 重启 API
sudo systemctl restart ai-trainer-api

# 查看实时日志
sudo journalctl -u ai-trainer-api -f

# 更新代码（标准流程）
cd /opt/ai-trainer && git pull
cd backend && source venv/bin/activate && pip install -r requirements.txt
sudo systemctl restart ai-trainer-api
cd ../admin && pnpm build && sudo rsync -a --delete dist/ /var/www/ai-trainer/admin/
cd ../learning && pnpm build && sudo rsync -a --delete dist/ /var/www/ai-trainer/app/
sudo systemctl reload nginx

# 数据库备份
mysqldump -u aitrainer -p ai_trainer | gzip > /opt/ai-trainer/backup/$(date +%Y%m%d_%H%M).sql.gz
```

### Docker 模式

```bash
# 更新代码
cd /opt/ai-trainer && git pull
docker compose up -d --build api
cd admin && pnpm build && rsync -a --delete dist/ ../data/admin-dist/
cd ../learning && pnpm build && rsync -a --delete dist/ ../data/app-dist/
docker compose restart nginx

# 数据库备份
docker compose exec db mysqldump -u aitrainer -p${DB_PASSWORD} ai_trainer \
    | gzip > /opt/ai-trainer/backup/$(date +%Y%m%d_%H%M).sql.gz
```

---

## 九、常见问题

**Q: 方案试讲提交后一直转圈，最终报错**  
A: 检查 ffmpeg 是否安装（`which ffmpeg`），检查 ASR API Key 是否配置正确，检查 Nginx timeout 是否够长（180s+）。

**Q: 模拟对练 WebSocket 连接失败**  
A: 检查 Nginx 是否配置了 `proxy_http_version 1.1` 和 `Upgrade/Connection` header，见第五节 Nginx 配置。

**Q: 上传文件提示 413 Request Entity Too Large**  
A: Nginx `client_max_body_size` 需设为 200M，见第五节配置。

**Q: MySQL 迁移后登录提示密码错误**  
A: 密码 hash 是平台内部 bcrypt，与 MySQL 密码无关。检查导入数据时 users 表是否正确导入（`SELECT COUNT(*) FROM users;`）。

**Q: Docker 模式下 API 容器启动后立即退出**  
A: 运行 `docker compose logs api` 查看具体错误。常见原因：.env 变量缺失、MySQL 未健康就连接（已通过 `depends_on: condition: service_healthy` 缓解，若仍失败等待 db 完全启动后再 `docker compose restart api`）。

---

> 此文档对应版本：v1.1（含方案试讲）  
> 如需继续开发（MySQL 迁移自动化、Docker CI/CD、多租户 SaaS 模式），参见 `dev-plan.md` Phase E 及后续版本路线图。
