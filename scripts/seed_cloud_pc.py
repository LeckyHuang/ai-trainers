#!/usr/bin/env python3
"""
种子脚本：导入"云电脑销售"AI陪练的示范题库与虚拟客户角色。

特点：
- 幂等：题库/任务/角色均按名称判重，已存在则跳过，可反复运行。
- 走 ORM，兼容 SQLite 与 MySQL（读取 backend/.env 的 DATABASE_URL）。
- created_by 取 admin、任务指派对象取 lucky，均按「用户名」在目标库解析。

用法（在项目根目录执行）：
    python scripts/seed_cloud_pc.py

数据来源：
- scripts/cloud_pc_bank_fixture.json   （题库+题目+任务，由同主题 Agent 维护）
- scripts/cloud_pc_personas_fixture.json （虚拟客户角色）
"""
import asyncio
import json
import os
import sys
from pathlib import Path

# ── 让脚本能 import 到后端 app.*，并把工作目录切到 backend/ ──
#    （SQLite 的相对路径 ./data/ai_trainer.db 依赖 CWD=backend）
ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)

from sqlalchemy import select  # noqa: E402
from app.db.database import AsyncSessionLocal  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.question import QuestionBank, Question  # noqa: E402
from app.models.task import Task, TaskQuestionBank, TaskAssignment, TaskPersona  # noqa: E402
from app.models.persona import Persona  # noqa: E402
from app.models.file import File  # noqa: E402  # 仅为解析 personas.avatar_file_id 外键

BANK_FIXTURE = ROOT / "scripts" / "cloud_pc_bank_fixture.json"
PERSONA_FIXTURE = ROOT / "scripts" / "cloud_pc_personas_fixture.json"
ADMIN_USERNAME = "admin"      # 题库/任务/角色的 created_by
LEARNER_USERNAME = "lucky"    # 任务指派对象（客户体验账号）


async def _get_user_id(db, username: str) -> str | None:
    row = (await db.execute(select(User).where(User.username == username))).scalar_one_or_none()
    return row.id if row else None


async def _seed_banks_and_tasks(db, data: dict, admin_id: str | None, learner_id: str | None) -> dict:
    stats = {"banks_new": 0, "banks_skip": 0, "tasks_new": 0, "tasks_skip": 0}

    for b in data.get("banks", []):
        exists = (await db.execute(
            select(QuestionBank).where(QuestionBank.name == b["name"])
        )).scalar_one_or_none()
        if exists:
            print(f"= 题库已存在，跳过：{b['name']}")
            stats["banks_skip"] += 1
            continue
        bank = QuestionBank(
            id=b["id"], name=b["name"], description=b.get("description"),
            source=b.get("source") or "manual", created_by=admin_id,
        )
        db.add(bank)
        for q in b.get("questions", []):
            db.add(Question(
                id=q["id"], bank_id=b["id"],
                question_text=q["question_text"], answer_text=q["answer_text"],
                score_points=q.get("score_points") or [],
                max_score=q.get("max_score", 100), difficulty=q.get("difficulty"),
                is_active=q.get("is_active", True),
            ))
        print(f"+ 新建题库：{b['name']}（{len(b.get('questions', []))} 题）")
        stats["banks_new"] += 1

    for t in data.get("tasks", []):
        exists = (await db.execute(
            select(Task).where(Task.title == t["title"])
        )).scalar_one_or_none()
        if exists:
            print(f"= 任务已存在，跳过：{t['title']}")
            stats["tasks_skip"] += 1
            continue
        db.add(Task(
            id=t["id"], title=t["title"], description=t.get("description"),
            type=t["type"], status=t.get("status", "active"),
            config=t.get("config") or {}, created_by=admin_id,
        ))
        for bank_id in t.get("bank_ids", []):
            db.add(TaskQuestionBank(task_id=t["id"], bank_id=bank_id))
        for persona_id in t.get("persona_ids", []):
            db.add(TaskPersona(task_id=t["id"], persona_id=persona_id))
        if learner_id:
            db.add(TaskAssignment(task_id=t["id"], user_id=learner_id))
        print(f"+ 新建任务：{t['title']}"
              + (f" → 已指派 {LEARNER_USERNAME}" if learner_id else "（未指派）"))
        stats["tasks_new"] += 1

    return stats


async def _seed_personas(db, data: dict, admin_id: str | None) -> dict:
    stats = {"personas_new": 0, "personas_skip": 0}

    for p in data.get("personas", []):
        exists = (await db.execute(
            select(Persona).where(Persona.name == p["name"])
        )).scalar_one_or_none()
        if exists:
            print(f"= 角色已存在，跳过：{p['name']}")
            stats["personas_skip"] += 1
            continue
        db.add(Persona(
            id=p["id"], name=p["name"], gender=p.get("gender"),
            age=p.get("age"), industry=p.get("industry"),
            position=p.get("position"), experience_years=p.get("experience_years"),
            big_five=p.get("big_five") or {},
            background=p.get("background") or {},
            persona_card=p.get("persona_card") or {},
            is_active=p.get("is_active", True),
            created_by=admin_id,
        ))
        print(f"+ 新建角色：{p['name']}（{p.get('position', '')}）")
        stats["personas_new"] += 1

    return stats


async def seed():
    async with AsyncSessionLocal() as db:
        admin_id = await _get_user_id(db, ADMIN_USERNAME)
        learner_id = await _get_user_id(db, LEARNER_USERNAME)
        if not admin_id:
            print(f"⚠ 找不到用户 {ADMIN_USERNAME}，created_by 将留空")
        if not learner_id:
            print(f"⚠ 找不到学员 {LEARNER_USERNAME}，任务将不指派（客户需自行在后台指派）")

        total = {
            "banks_new": 0, "banks_skip": 0,
            "tasks_new": 0, "tasks_skip": 0,
            "personas_new": 0, "personas_skip": 0,
        }

        if BANK_FIXTURE.exists():
            bank_data = json.loads(BANK_FIXTURE.read_text(encoding="utf-8"))
            bank_stats = await _seed_banks_and_tasks(db, bank_data, admin_id, learner_id)
            total.update(bank_stats)
        else:
            print(f"⚠ 题库文件不存在，跳过：{BANK_FIXTURE}")

        if PERSONA_FIXTURE.exists():
            persona_data = json.loads(PERSONA_FIXTURE.read_text(encoding="utf-8"))
            persona_stats = await _seed_personas(db, persona_data, admin_id)
            total.update(persona_stats)
        else:
            print(f"⚠ 角色文件不存在，跳过：{PERSONA_FIXTURE}")

        await db.commit()

    print(
        "\n✔ 云电脑陪练种子导入完成\n"
        f"  题库：新建 {total['banks_new']} / 跳过 {total['banks_skip']}\n"
        f"  任务：新建 {total['tasks_new']} / 跳过 {total['tasks_skip']}\n"
        f"  角色：新建 {total['personas_new']} / 跳过 {total['personas_skip']}"
    )


if __name__ == "__main__":
    asyncio.run(seed())
