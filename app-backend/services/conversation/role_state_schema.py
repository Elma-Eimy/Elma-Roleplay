"""角色状态增量的纯校验；不接受模型自由扩展字段或猜测空值。"""

import copy
import json

CLEARABLE_FIELDS = {"activity", "holding", "intent", "plans"}
RELATIONSHIP_FIELDS = {"relationship", "feelings", "attitude"}
ACTOR_FIELDS = CLEARABLE_FIELDS | RELATIONSHIP_FIELDS | {"posture", "clothing", "location"}
MAX_ACTORS = 8
# 新卡从量表中点起步，原卡的关系事实独立于计分。
INITIAL_AFFECTION = 50


def _relationship_value(key, value):
    """只用于计分比较，存储仍保留原文和情感词顺序。"""
    if not isinstance(value, str):
        return value
    value = value.removesuffix("。").rstrip()
    if key == "feelings":
        # 协议规定持续情感为并列词。关系定位和现状是自由文本，不能重排。
        words = [word.strip() for word in value.split("、")]
        if 1 <= len(words) <= 3 and all(words):
            return frozenset(words)
    return value


def has_relationship_change(state, patch):
    """按回合起点核对关系字段，重复写回同一值不能再次计分。"""
    actors = state.get("characters", {})
    return any(
        _relationship_value(key, fields[key]) != _relationship_value(key, actors.get(name, {}).get(key))
        for name, fields in patch.get("characters", {}).items()
        for key in RELATIONSHIP_FIELDS.intersection(fields)
    )


def validate_patch(value, manual=False):
    if not isinstance(value, dict) or set(value) - {"scene", "time", "characters"}:
        raise ValueError("状态只支持 scene、time 和 characters 字段")
    if len(json.dumps(value, ensure_ascii=False)) > 12000:
        raise ValueError("状态更新过长")

    def text(raw, limit):
        if manual and (raw is None or raw == ""):
            return None
        if not isinstance(raw, str) or not raw.strip() or len(raw.strip()) > limit:
            raise ValueError(f"状态字段必须是 1–{limit} 字的文本")
        if any(ord(char) < 32 and char not in "\n\t" for char in raw):
            raise ValueError("状态字段不能包含控制字符")
        return raw.strip()

    result = {}
    if "scene" in value:
        result["scene"] = text(value["scene"], 300)
    if "time" in value:
        result["time"] = text(value["time"], 50)
    if "characters" in value:
        actors = value["characters"]
        if not isinstance(actors, dict) or len(actors) > (MAX_ACTORS * 2 if manual else MAX_ACTORS):
            raise ValueError("状态最多包含 8 名受控角色")
        result["characters"] = {}
        for name, fields in actors.items():
            if not isinstance(name, str) or not name.strip() or len(name) > 50 or name != name.strip() or any(ord(char) < 32 for char in name):
                raise ValueError("角色名称必须是 1–50 字且不能有首尾空白")
            if not isinstance(fields, dict) or set(fields) - ACTOR_FIELDS:
                raise ValueError("角色状态包含未知字段")
            result["characters"][name] = {
                key: None if raw is None and key in CLEARABLE_FIELDS else text(raw, 200)
                for key, raw in fields.items()
            }
    return result


def normalize_model_patch(value):
    """仅清理模型常见的附加键与空占位。手动编辑始终严格校验。"""
    if not isinstance(value, dict) or len(json.dumps(value, ensure_ascii=False)) > 12000:
        raise ValueError("状态增量格式或长度错误")
    clean = {}
    skipped = bool(value.keys() - {"scene", "time", "characters"})
    for key in ("scene", "time"):
        if key in value:
            if value[key] in (None, ""):
                skipped = True
            else:
                clean[key] = value[key]
    actors = value.get("characters", {})
    if not isinstance(actors, dict) or len(actors) > MAX_ACTORS:
        raise ValueError("人物列表无效")
    for name, fields in actors.items():
        if not isinstance(fields, dict):
            raise ValueError("人物状态无效")
        kept = {}
        for key, raw in fields.items():
            if key not in ACTOR_FIELDS or raw == "" or (
                raw is None and key not in CLEARABLE_FIELDS
            ):
                skipped = True
                continue
            if key == "location" and isinstance(raw, dict):
                # 同场人物可能重复提交同一场景；只合并完全一致的值，不猜测冲突时谁是焦点。
                if (set(raw) != {"scene", "position"}
                        or ("scene" in clean and clean["scene"] != raw["scene"])):
                    raise ValueError("场景和人物位置必须唯一且一致")
                clean["scene"] = raw["scene"]
                raw = raw["position"]
            if (key == "feelings" and isinstance(raw, list) and 1 <= len(raw) <= 3
                    and all(isinstance(word, str) and word.strip() for word in raw)):
                raw = "、".join(word.strip() for word in raw)
            kept[key] = raw
        if kept:
            clean.setdefault("characters", {})[name] = kept
    if skipped and not clean:
        raise ValueError("没有有效状态字段")
    return validate_patch(clean), skipped


def merge_state(state, patch, check_limit=True):
    result = copy.deepcopy(state)
    if "scene" in patch:
        # 手动清空后保持明确的未知，不能退回角色卡里的初始地点。
        result["scene"] = patch["scene"]
    if "time" in patch:
        result["time"] = patch["time"]
    actors = result.setdefault("characters", {})
    for name, fields in patch.get("characters", {}).items():
        actor = actors.setdefault(name, {})
        for key, value in fields.items():
            if value is None:
                actor.pop(key, None)
            else:
                actor[key] = value
        if not actor:
            actors.pop(name, None)
    if not actors:
        result.pop("characters", None)
    if check_limit and len(actors) > MAX_ACTORS:
        raise ValueError("当前状态最多保留 8 名受控角色，请先清除不再需要的人物状态")
    return result


def decode_state(value):
    return json.loads(value) if value else {}


def encode_state(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)
