from __future__ import annotations

import json
from typing import Any

from app.schemas.model import (
    CONFIDENCE_VALUES,
    DIMENSION_KEYS,
    DIMENSION_NAMES,
    DISCLAIMER,
    OUTFIT_CATEGORIES,
    OUTFIT_CATEGORY_ALIASES,
    PRIORITY_VALUES,
)


class ModelResultError(ValueError):
    pass


def _as_int_score(value: Any, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ModelResultError(f"{field} is not a number")
    if isinstance(value, float) and not value.is_integer():
        raise ModelResultError(f"{field} is not an integer")
    score = int(value)
    if score < 0 or score > 100:
        raise ModelResultError(f"{field} out of range")
    return score


def _as_nonempty_str(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ModelResultError(f"{field} is empty")
    return value.strip()


def parse_model_json(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if not text:
        raise ModelResultError("empty json")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ModelResultError("invalid json") from exc
    if not isinstance(data, dict):
        raise ModelResultError("json is not an object")
    return data


def validate_model_result(data: dict[str, Any]) -> dict[str, Any]:
    analyzable = data.get("analyzable")
    if not isinstance(analyzable, bool):
        raise ModelResultError("analyzable must be boolean")

    if not analyzable:
        return {
            "analyzable": False,
            "occasion": str(data.get("occasion") or "不确定"),
            "confidence": data.get("confidence") if data.get("confidence") in CONFIDENCE_VALUES else "low",
            "disclaimer": DISCLAIMER,
        }

    dimensions_in = data.get("dimensions")
    if not isinstance(dimensions_in, list) or len(dimensions_in) != 4:
        raise ModelResultError("dimensions must contain 4 items")

    seen: set[str] = set()
    dimensions: list[dict[str, Any]] = []
    for item in dimensions_in:
        if not isinstance(item, dict):
            raise ModelResultError("dimension item invalid")
        key = item.get("key")
        if key not in DIMENSION_KEYS or key in seen:
            raise ModelResultError("dimension key invalid")
        seen.add(key)
        dimensions.append(
            {
                "key": key,
                "name": _as_nonempty_str(item.get("name") or DIMENSION_NAMES[key], f"{key}.name"),
                "score": _as_int_score(item.get("score"), f"{key}.score"),
                "comment": _as_nonempty_str(item.get("comment"), f"{key}.comment"),
            }
        )
    if seen != set(DIMENSION_KEYS):
        raise ModelResultError("dimension keys incomplete")
    dimensions.sort(key=lambda item: DIMENSION_KEYS.index(item["key"]))

    outfit_in = data.get("outfitItems")
    if not isinstance(outfit_in, list):
        raise ModelResultError("outfitItems must be an array")
    outfit_items: list[dict[str, Any]] = []
    for item in outfit_in:
        if not isinstance(item, dict):
            raise ModelResultError("outfit item invalid")
        category = item.get("category")
        # 先按别名归一化（外套→上装、围巾→配饰等），仍未命中的归入配饰兜底
        category = OUTFIT_CATEGORY_ALIASES.get(category, category)
        if category not in OUTFIT_CATEGORIES:
            category = "配饰"
        visible = item.get("visible")
        if not isinstance(visible, bool):
            raise ModelResultError("outfit visible invalid")
        outfit_items.append(
            {
                "category": category,
                "description": _as_nonempty_str(item.get("description"), "outfit.description"),
                "visible": visible,
            }
        )

    highlights_in = data.get("highlights")
    if not isinstance(highlights_in, list) or not (2 <= len(highlights_in) <= 3):
        raise ModelResultError("highlights must contain 2 to 3 items")
    highlights = [_as_nonempty_str(item, "highlight") for item in highlights_in]

    suggestions_in = data.get("suggestions")
    if not isinstance(suggestions_in, list) or not (2 <= len(suggestions_in) <= 4):
        raise ModelResultError("suggestions must contain 2 to 4 items")
    suggestions: list[dict[str, Any]] = []
    for item in suggestions_in:
        if not isinstance(item, dict):
            raise ModelResultError("suggestion invalid")
        priority = item.get("priority")
        if priority not in PRIORITY_VALUES:
            raise ModelResultError("suggestion priority invalid")
        suggestions.append(
            {
                "title": _as_nonempty_str(item.get("title"), "suggestion.title"),
                "detail": _as_nonempty_str(item.get("detail"), "suggestion.detail"),
                "priority": priority,
            }
        )

    confidence = data.get("confidence")
    if confidence not in CONFIDENCE_VALUES:
        raise ModelResultError("confidence invalid")

    return {
        "analyzable": True,
        "score": _as_int_score(data.get("score"), "score"),
        "scoreLabel": _as_nonempty_str(data.get("scoreLabel"), "scoreLabel"),
        "summary": _as_nonempty_str(data.get("summary"), "summary"),
        "dimensions": dimensions,
        "outfitItems": outfit_items,
        "highlights": highlights,
        "suggestions": suggestions,
        "occasion": _as_nonempty_str(data.get("occasion"), "occasion"),
        "confidence": confidence,
        "disclaimer": DISCLAIMER,
    }
