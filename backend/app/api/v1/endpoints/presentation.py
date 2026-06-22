# ## Imports ─────────────────────────────────────────────────────────────────
import asyncio
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.deps import get_current_user
from app.db.database import get_db
from app.models.task import Task, TaskSubmission, SubmissionAnswer, TaskAssignment
from app.models.user import User
from app.services.ai.asr_service import asr_service
from app.services.ai.llm_service import llm_service

router = APIRouter(prefix="/presentation", tags=["方案试讲"])
logger = logging.getLogger(__name__)


# ## Prompt 模板 ─────────────────────────────────────────────────────────────
PRESENTATION_SCORE_SYSTEM = """你是一位企业培训评估专家。请对以下方案讲解进行综合评分，返回 JSON 格式结果。
评分维度：表达清晰度、方案完整性、客户匹配度、专业性，每项 100 分。
返回格式：{"score": 总分(0-100), "max_score": 100, "dimensions": [{"name":"...","score":...,"max":100},...], "highlights": ["亮点1","亮点2"], "improvements": ["改进1","改进2"], "transcribed_text": "转写摘要（≤200字）"}"""

PRESENTATION_SCORE_USER = """任务目标：{objective}

学员讲解内容：
{transcribed_text}

请评分并给出具体、有建设性的反馈。"""


# ## 提交试讲录音 ──────────────────────────────────────────────────────────
@router.post("/submit")
async def submit_presentation(
    task_id: str = Form(...),
    audio_format: str = Form("webm"),
    text_override: Optional[str] = Form(None),
    audio_file: Optional[UploadFile] = File(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # 验证任务
    task = await db.get(Task, task_id)
    if not task:
        raise HTTPException(404, "任务不存在")
    if task.type != "presentation":
        raise HTTPException(400, "该任务不是方案试讲类型")
    if task.status != "active":
        raise HTTPException(403, "任务未发布，无法提交")
    # 校验指派关系：非管理员仅能提交指派给自己的任务
    if current_user.role not in ("admin", "superadmin"):
        assign_res = await db.execute(
            select(TaskAssignment).where(
                TaskAssignment.task_id == task_id,
                TaskAssignment.user_id == current_user.id,
            )
        )
        if not assign_res.scalars().first():
            raise HTTPException(403, "该任务未指派给您")

    objective = (task.config or {}).get("objective", "方案讲解与客户沟通")

    # 保存音频文件
    audio_path: Optional[str] = None
    if not text_override:
        if not audio_file:
            raise HTTPException(400, "请上传录音文件或提供文本内容")
        upload_dir = Path(settings.UPLOAD_DIR) / "presentation"
        upload_dir.mkdir(parents=True, exist_ok=True)
        safe_format = audio_format.lower().strip(".")
        if safe_format not in ("mp4", "webm", "mp3", "m4a", "wav", "ogg"):
            safe_format = "webm"
        filename = f"{uuid.uuid4()}.{safe_format}"
        file_path = upload_dir / filename
        content = await audio_file.read()
        file_path.write_bytes(content)
        audio_path = str(file_path)

    async def _do_transcribe_and_score() -> dict:
        # ASR
        if text_override:
            transcribed = text_override.strip()
        else:
            asr_result = await asr_service.transcribe_long(audio_path)
            if not asr_result.get("success"):
                raise HTTPException(503, f"语音识别失败: {asr_result.get('error', '未知错误')}")
            transcribed = asr_result["text"]

        # LLM 评分
        messages = [
            {"role": "system", "content": PRESENTATION_SCORE_SYSTEM},
            {"role": "user", "content": PRESENTATION_SCORE_USER.format(
                objective=objective,
                transcribed_text=transcribed,
            )},
        ]
        try:
            score_result = await llm_service.chat_json(messages)
        except Exception as e:
            raise HTTPException(503, f"AI评分失败: {str(e)}")

        return {"transcribed": transcribed, "score_result": score_result}

    # 超时保护：120 秒
    try:
        result = await asyncio.wait_for(_do_transcribe_and_score(), timeout=120)
    except asyncio.TimeoutError:
        raise HTTPException(503, "处理超时，请重试")

    transcribed = result["transcribed"]
    score_result = result["score_result"]

    total_score = score_result.get("score", 0)
    max_score = score_result.get("max_score", 100)

    # 保存到数据库
    submission = TaskSubmission(
        id=str(uuid.uuid4()),
        task_id=task_id,
        user_id=current_user.id,
        mode="practice",
        status="completed",
        score=total_score,
        max_score=max_score,
        ai_feedback=score_result,
        completed_at=datetime.now(timezone.utc),
    )
    db.add(submission)

    answer = SubmissionAnswer(
        id=str(uuid.uuid4()),
        submission_id=submission.id,
        transcribed_text=transcribed,
        ai_feedback=str(score_result),
    )
    db.add(answer)

    await db.commit()

    return {
        "submission_id": submission.id,
        "score": total_score,
        "max_score": max_score,
        "dimensions": score_result.get("dimensions", []),
        "highlights": score_result.get("highlights", []),
        "improvements": score_result.get("improvements", []),
        "transcribed_text": score_result.get("transcribed_text", transcribed[:200] if transcribed else ""),
    }


# ## 查询试讲结果 ──────────────────────────────────────────────────────────
@router.get("/{submission_id}/result")
async def get_presentation_result(
    submission_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    submission = await db.get(TaskSubmission, submission_id)
    if not submission:
        raise HTTPException(404, "提交记录不存在")
    if submission.user_id != current_user.id and current_user.role not in ("admin", "superadmin"):
        raise HTTPException(403, "无权限访问该提交记录")

    feedback = submission.ai_feedback or {}
    transcribed = ""
    if submission.answers:
        transcribed = submission.answers[0].transcribed_text or ""

    return {
        "submission_id": submission.id,
        "task_id": submission.task_id,
        "score": float(submission.score) if submission.score is not None else 0,
        "max_score": float(submission.max_score) if submission.max_score is not None else 100,
        "dimensions": feedback.get("dimensions", []),
        "highlights": feedback.get("highlights", []),
        "improvements": feedback.get("improvements", []),
        "transcribed_text": feedback.get("transcribed_text", transcribed),
        "completed_at": submission.completed_at.isoformat() if submission.completed_at else None,
    }
