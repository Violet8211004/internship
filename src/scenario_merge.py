"""多份 scenario_mini 结果语义合并。"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .scenario_lora import _coalesce_into, _is_empty, align_to_template, filter_partial_to_template
from .scenario_template import empty_scenario


def merge_scenarios(parts: list[dict[str, Any]]) -> dict[str, Any]:
    """将多份抽取结果合并为单一 scenario_mini 结构。"""
    if not parts:
        return empty_scenario()
    if len(parts) == 1:
        return align_to_template(parts[0])

    result = align_to_template(deepcopy(parts[0]))
    for part in parts[1:]:
        _merge_into(result, align_to_template(part))
    result["provenance"] = _collect_provenance(parts)
    return result


def _merge_into(base: dict[str, Any], overlay: dict[str, Any]) -> None:
    base_basic = base.get("scenario_basic_description") or {}
    overlay_basic = overlay.get("scenario_basic_description") or {}
    _coalesce_into(base_basic, filter_partial_to_template(overlay_basic, base_basic))
    base["scenario_basic_description"] = base_basic

    base_meteo = base.get("meteorological_information") or {}
    overlay_meteo = overlay.get("meteorological_information") or {}
    _coalesce_into(base_meteo, filter_partial_to_template(overlay_meteo, base_meteo))
    base["meteorological_information"] = base_meteo

    base_entities = base.setdefault("entities", {})
    overlay_entities = overlay.get("entities") or {}
    for key in ("squads", "grid_line", "grid_facilities", "enterprises"):
        merged = _merge_entity_list(
            base_entities.get(key) or [],
            overlay_entities.get(key) or [],
            key,
        )
        if merged:
            base_entities[key] = merged


def _merge_entity_list(
    base_list: list[dict[str, Any]],
    overlay_list: list[dict[str, Any]],
    key: str,
) -> list[dict[str, Any]]:
    if not overlay_list:
        return base_list
    if not base_list:
        return overlay_list

    if key == "grid_line":
        return _dedupe_grid_lines(base_list + overlay_list)
    if key == "squads":
        return _dedupe_squads(base_list + overlay_list)
    return base_list + overlay_list


def _dedupe_grid_lines(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, str | None]] = set()
    merged: list[dict[str, Any]] = []
    for item in items:
        name = item.get("grid_line_name") or ""
        fault_time = None
        records = item.get("fault_records") or []
        if records:
            fault_time = records[0].get("fault_time")
        token = (name, fault_time)
        if token in seen:
            continue
        seen.add(token)
        merged.append(item)
    return merged


def _dedupe_squads(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    merged: list[dict[str, Any]] = []
    for item in items:
        name = item.get("squad_name") or item.get("squad_id") or ""
        if not name or name in seen:
            continue
        seen.add(name)
        merged.append(item)
    return merged


def _collect_provenance(parts: list[dict[str, Any]]) -> dict[str, Any]:
    sources: list[dict[str, Any]] = []
    for part in parts:
        prov = part.get("_provenance") or {}
        source_file = prov.get("source_file")
        if not source_file:
            continue
        sources.append(
            {
                "file": source_file,
                "kind": prov.get("source_kind"),
                "grid_line_count": prov.get("grid_line_count"),
                "squad_count": prov.get("squad_count"),
            }
        )
    return {"sources": sources, "merged_parts": len(parts)}


def strip_internal_fields(scenario: dict[str, Any]) -> dict[str, Any]:
    """移除内部辅助字段，保留 provenance。"""
    cleaned = deepcopy(scenario)
    cleaned.pop("_provenance", None)
    return cleaned
