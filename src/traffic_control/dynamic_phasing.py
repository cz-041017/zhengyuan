"""Dynamic phase composition: 8-movement demand → 4-phase structure.

识别层始终按 8 个 movement（每向直行/左转）独立统计排队；本模块只在
「组合层」把 8 个 movement 每周期动态合成 4 个放行相位。

判断规则（同轴，两条轴独立）：
  * 对向直行和 ``D`` 与 对向左转和 ``L`` 明显不均衡（谁多谁少都算）
    → 对向合并（直行+对向直行 一组、左转+对向左转 一组）；
  * 否则 → 同向合并（每向直行+左转一组）。

本模块只做「软优化」，不触碰最小绿 / 最大绿 / P0 截止 / 冲突矩阵等硬约束；
那些仍由 ``state_machine.PhaseStateMachine`` 在选出的结构上强制执行。
绿波路段不应使用本模块（动态改相位会打乱绿波 offset），由调用方豁免。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from traffic_control.phasing import (
    CROSSINGS,
    EAST_LEFT,
    EAST_THROUGH,
    NORTH_LEFT,
    NORTH_THROUGH,
    NEXT_SIDE_CROSSING,
    SOUTH_LEFT,
    SOUTH_THROUGH,
    WEST_LEFT,
    WEST_THROUGH,
    PhaseGroup,
)

# 8 个规范 movement，识别层按此独立计数。
ALL_MOVEMENTS = (
    NORTH_THROUGH,
    NORTH_LEFT,
    EAST_THROUGH,
    EAST_LEFT,
    SOUTH_THROUGH,
    SOUTH_LEFT,
    WEST_THROUGH,
    WEST_LEFT,
)


@dataclass(frozen=True)
class DynamicPhasingConfig:
    """可调参数：动态组合（相对不均衡度 + 重判周期）。"""

    enabled: bool = False
    split_ratio: float = 2.0   # max/min >= split_ratio 判失衡
    min_diff: int = 1          # 至少差几辆才拆（防空相位瞎折腾）
    rejudge_cycles: int = 2    # 每 N 个信号周期重判一次结构

    def __post_init__(self) -> None:
        if self.split_ratio < 1.0:
            raise ValueError("split_ratio must be >= 1.0")
        if self.min_diff < 0:
            raise ValueError("min_diff must be non-negative")
        if self.rejudge_cycles < 1:
            raise ValueError("rejudge_cycles must be a positive integer")


def is_imbalanced(
    through: int, left: int, config: DynamicPhasingConfig
) -> bool:
    """同轴直行/左转是否明显不均衡（两侧对称）。

    ``through`` / ``left`` 是同一轴对向的和；只要差达到 ``min_diff`` 且
    较大一方是较小一方的 ``split_ratio`` 倍以上（或较小一方为 0），即失衡。
    """
    bigger = max(through, left)
    smaller = min(through, left)
    if bigger - smaller < config.min_diff:
        return False
    if smaller == 0:
        return True
    return bigger >= config.split_ratio * smaller


def _crosswalks(*approaches: str) -> frozenset[str]:
    """来向的顺时针相邻人行横道并集。"""
    return frozenset({CROSSINGS[NEXT_SIDE_CROSSING[a]] for a in approaches})


def compose_phases(
    movement_demands: Mapping[str, int],
    config: DynamicPhasingConfig | None = None,
) -> tuple[PhaseGroup, ...]:
    """把 8 个 movement 的实时排队合成当前最优的 4 相位结构。

    缺省视为 0（无车）。返回 4 个 ``PhaseGroup``，顺序固定为
    [东西轴相位…, 南北轴相位…]；每轴内：对向合并时「直行在前、左转在后」，
    同向合并时按 E/W、N/S 顺序。
    """
    cfg = config or DynamicPhasingConfig()
    d = {m: int(movement_demands.get(m, 0)) for m in ALL_MOVEMENTS}

    # 东西轴
    ew_through = d[EAST_THROUGH] + d[WEST_THROUGH]
    ew_left = d[EAST_LEFT] + d[WEST_LEFT]
    if is_imbalanced(ew_through, ew_left, cfg):
        groups = [
            PhaseGroup(
                "P_EWT",
                frozenset({EAST_THROUGH, WEST_THROUGH}),
                crosswalk_ids=_crosswalks("E", "W"),
            ),
            PhaseGroup(
                "P_EWL",
                frozenset({EAST_LEFT, WEST_LEFT}),
                crosswalk_ids=frozenset(),
            ),
        ]
    else:
        groups = [
            PhaseGroup(
                "P_E",
                frozenset({EAST_THROUGH, EAST_LEFT}),
                crosswalk_ids=_crosswalks("E"),
            ),
            PhaseGroup(
                "P_W",
                frozenset({WEST_THROUGH, WEST_LEFT}),
                crosswalk_ids=_crosswalks("W"),
            ),
        ]

    # 南北轴
    ns_through = d[NORTH_THROUGH] + d[SOUTH_THROUGH]
    ns_left = d[NORTH_LEFT] + d[SOUTH_LEFT]
    if is_imbalanced(ns_through, ns_left, cfg):
        groups += [
            PhaseGroup(
                "P_NST",
                frozenset({NORTH_THROUGH, SOUTH_THROUGH}),
                crosswalk_ids=_crosswalks("N", "S"),
            ),
            PhaseGroup(
                "P_NSL",
                frozenset({NORTH_LEFT, SOUTH_LEFT}),
                crosswalk_ids=frozenset(),
            ),
        ]
    else:
        groups += [
            PhaseGroup(
                "P_N",
                frozenset({NORTH_THROUGH, NORTH_LEFT}),
                crosswalk_ids=_crosswalks("N"),
            ),
            PhaseGroup(
                "P_S",
                frozenset({SOUTH_THROUGH, SOUTH_LEFT}),
                crosswalk_ids=_crosswalks("S"),
            ),
        ]

    return tuple(groups)
