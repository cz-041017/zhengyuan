import pytest

from traffic_control.dynamic_phasing import (
    DynamicPhasingConfig,
    compose_phases,
    is_imbalanced,
)


def _demands(
    nt=0, nl=0, et=0, el=0, st=0, sl=0, wt=0, wl=0,
) -> dict[str, int]:
    return {
        "north_through": nt,
        "north_left": nl,
        "east_through": et,
        "east_left": el,
        "south_through": st,
        "south_left": sl,
        "west_through": wt,
        "west_left": wl,
    }


def _ids(groups) -> list[str]:
    return [g.phase_id for g in groups]


def test_is_imbalanced_through_dominant() -> None:
    cfg = DynamicPhasingConfig()
    assert is_imbalanced(6, 2, cfg) is True      # 6 >= 2*2 且差 4 >= 1
    assert is_imbalanced(3, 2, cfg) is False     # 3 < 2*2
    assert is_imbalanced(5, 0, cfg) is True      # 一方为 0 且差 >= min_diff
    assert is_imbalanced(0, 0, cfg) is False     # 都空：均衡


def test_is_imbalanced_left_dominant_is_symmetric() -> None:
    cfg = DynamicPhasingConfig()
    # 左转 >> 直行，同样判失衡（规则对称）
    assert is_imbalanced(2, 6, cfg) is True
    assert is_imbalanced(0, 5, cfg) is True


def test_is_imbalanced_min_diff_boundary() -> None:
    cfg = DynamicPhasingConfig(min_diff=2)
    # 差 1 < min_diff=2：即使比例 2/1 >= split_ratio，也被 min_diff 拦截
    assert is_imbalanced(2, 1, cfg) is False


def test_compose_through_dominant_splits_axis() -> None:
    # 东西轴直行 8 >> 左转 1 → 对向合并；南北轴 1:1 均衡 → 同向合并
    groups = compose_phases(
        _demands(nt=1, nl=1, et=4, el=0, st=1, sl=1, wt=4, wl=1)
    )
    assert _ids(groups) == ["P_EWT", "P_EWL", "P_N", "P_S"]


def test_compose_left_dominant_splits_axis() -> None:
    # 左转 >> 直行（对称）：东西轴左转 8 >> 直行 1 → 对向合并
    groups = compose_phases(
        _demands(nt=1, nl=1, et=0, el=4, st=1, sl=1, wt=1, wl=4)
    )
    assert _ids(groups) == ["P_EWT", "P_EWL", "P_N", "P_S"]


def test_compose_balanced_keeps_same_direction_merge() -> None:
    # 两轴都 1:1 均衡 → 完全同向合并（等价 minor_only 4 相位）
    groups = compose_phases(
        _demands(nt=1, nl=1, et=1, el=1, st=1, sl=1, wt=1, wl=1)
    )
    assert _ids(groups) == ["P_E", "P_W", "P_N", "P_S"]


def test_compose_all_empty_keeps_same_direction_merge() -> None:
    groups = compose_phases(_demands())
    assert _ids(groups) == ["P_E", "P_W", "P_N", "P_S"]


def test_compose_covers_all_eight_movements_once() -> None:
    # 任意结构下，4 相位必须把 8 个 movement 覆盖完整、且不重复
    groups = compose_phases(
        _demands(nt=0, nl=9, et=5, el=1, st=2, sl=2, wt=1, wl=1)
    )
    all_movements: set[str] = set()
    for g in groups:
        assert not (g.movement_ids & all_movements), "movement 重复归属"
        all_movements |= g.movement_ids
    assert all_movements == {
        "north_through", "north_left", "east_through", "east_left",
        "south_through", "south_left", "west_through", "west_left",
    }


def test_compose_none_are_green_wave_eligible() -> None:
    groups = compose_phases(_demands(nt=5, nl=1, et=2, el=1, st=2, sl=1, wt=2, wl=1))
    assert all(g.green_wave_eligible is False for g in groups)


def test_config_rejects_bad_split_ratio() -> None:
    with pytest.raises(ValueError):
        DynamicPhasingConfig(split_ratio=0.5)


def test_config_rejects_bad_rejudge_cycles() -> None:
    with pytest.raises(ValueError):
        DynamicPhasingConfig(rejudge_cycles=0)
