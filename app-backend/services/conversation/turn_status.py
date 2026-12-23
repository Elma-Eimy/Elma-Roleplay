"""单聊候选共用的关系起点。只在保存候选时补写旧数据。"""
from core.models import ChatMessage, MessageRole


def initial_status(persona):
    return {"score": persona.affection_score or 0, "mood": persona.current_mood}


def turn_status(user, persona, active, db):
    if user.turn_status is not None:
        return user.turn_status
    if active is None:
        return initial_status(persona)
    # 旧库没有保存封顶前的分数，只能按历史扣减规则近似恢复。
    previous = db.query(ChatMessage).filter(
        ChatMessage.session_id == user.session_id, ChatMessage.id < user.id,
        ChatMessage.role == MessageRole.assistant, ChatMessage.is_active.is_(True),
    ).order_by(ChatMessage.id.desc()).first()
    score = (persona.affection_score or 0) - (active.affection_change or 0)
    return {"score": max(0, min(100, score)), "mood": previous.emotion_tag if previous else "平静"}


def apply_candidate(persona, status, reply):
    delta = (reply.affection_change or 0) if reply else 0
    persona.affection_score = max(0, min(100, status["score"] + delta))
    persona.current_mood = (reply.emotion_tag or "平静") if reply else status["mood"]
