"""V1.10.0 夜灯 GUI 灯组管理批（计划书 20261220-fumiha-lighting-夜灯GUI灯组管理）
的回归钉：/anl/config lights 分节（改灯三联动：撞名预检/裁剪/CI 归还）、
snapshot candidates、/anl/group 建组串 flow、/anl/group/delete 删组。

复用 test_web 的 REST 桩（FakeHass/FakeRequest/_anl_bucket/_config_entry
家族）与 conftest 新桩（ConfigEntriesStub/_FlowManagerStub/
seed_registry_entity）——桩语义对齐 wheel homeassistant-2026.12.1 源码
（锚点行号见计划书 §2 实证表）。
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import conftest as stubs
from test_web import (
    FakeHass,
    FakeRequest,
    _anl_bucket,
    _config_entry,
    _config_manager,
    run,
)

from custom_components.fumiha_lighting import web
from custom_components.fumiha_lighting.anl.const import (
    CONF_DAY_CI_ENABLED,
    CONF_DAY_CI_LIGHTS,
    CONF_DAY_ENABLED,
    CONF_LIGHTS,
    CONF_OVERRIDES,
)
from custom_components.fumiha_lighting.const import DOMAIN, KIND_ANL
from homeassistant.data_entry_flow import InvalidData

# 与向导 _time_details_schema/_settings_schema 同键集（web 建组视图按四步
# 透传，桩环境不跑 vol 校验；键集正确性由 create_entry 产物断言钉住）
_FULL_TIMES = {
    "start_mode": "fixed",
    "end_mode": "fixed",
    "trigger_time": "22:00:00",
    "end_time": "06:00:00",
    "start_offset": 0,
    "end_offset": 0,
    "sun_entity": "sun.sun",
    "start_transition": 0,
    "end_transition": 0,
    "transition_interval": 5,
}
_FULL_PARAMS = {
    "day_enabled": False,
    "brightness": 25,
    "color_temp_kelvin": 2200,
    "day_brightness": 100,
    "day_color_temp_kelvin": 4000,
    "tolerance_brightness": 4,
    "tolerance_kelvin": 150,
    "verify_delay": 5,
    "settle_delay": 1,
    "turn_on_listen": True,
    "only_when_on": False,
    "respect_manual": True,
}


def _stub_ce_hass(entry=None):
    """lights/建组/删组用例的 hass：ConfigEntriesStub（真实写回
    data/options/unique_id，FL-F-011 教训——只记录不写回的桩会让顺序
    依赖用例失真）。"""
    hass = FakeHass()
    entries = [entry] if entry is not None else []
    hass.config_entries = stubs.ConfigEntriesStub(hass, entries=entries)
    return hass


def _domain_entry(
    entry_id="anl1", data=None, options=None, unique_id=None, title=None
):
    """带 domain/unique_id 的条目桩（真机 ConfigEntry 恒有——撞名反查与
    async_entries 过滤按这两键）。"""
    e = _config_entry(entry_id=entry_id, data=data, options=options)
    e.domain = DOMAIN
    e.unique_id = unique_id
    if title is not None:
        e.title = title
    return e


def _post_config(hass, patch):
    return run(
        web.AnlConfigView().post(FakeRequest(hass, {"entry_id": "anl1",
                                                    "patch": patch}))
    )


# ---------------------------------------------------------------------------
# 步骤 1：/anl/config lights 分节
# ---------------------------------------------------------------------------


def test_lights_section_success_writes_data_options_uid():
    """改灯主路径：形状/存在性/F-064/撞名全过 → data 落新灯集（坑 2）+
    options 全镜像 + unique_id 重绑；条目桩真实写回。"""
    hass = _stub_ce_hass()
    entry = _domain_entry(
        entry_id="anl1",
        data={"kind": KIND_ANL, CONF_LIGHTS: ["light.a"]},
        unique_id="anl:light.a",
    )
    hass.config_entries.add(entry)
    _anl_bucket(hass, _config_manager(entry))
    stubs.seed_registry_entity("light.a")
    stubs.seed_registry_entity("light.b")
    resp = _post_config(hass, {CONF_LIGHTS: ["light.a", "light.b"]})
    assert resp.payload["ok"] is True
    (target, kw), = hass.config_entries.updates
    assert target is entry
    assert kw["data"][CONF_LIGHTS] == ["light.a", "light.b"]
    assert kw["unique_id"] == "anl:light.a,light.b"
    assert kw["options"][CONF_LIGHTS] == ["light.a", "light.b"]  # 全镜像语义
    assert entry.unique_id == "anl:light.a,light.b"


def test_lights_section_shape_rejections():
    """形状族：空灯集（组至少一盏灯）/重复实体/非列表 → 400，零写盘。"""
    for bad, needle in (
        ([], "至少一盏灯"),
        (["light.a", "light.a"], "重复"),
        ("light.a", "需为实体 ID 字符串列表"),
        (["  "], "空实体 ID"),
    ):
        hass = _stub_ce_hass()
        entry = _domain_entry(data={"kind": KIND_ANL, CONF_LIGHTS: ["light.a"]})
        hass.config_entries.add(entry)
        _anl_bucket(hass, _config_manager(entry))
        stubs.seed_registry_entity("light.a")
        resp = _post_config(hass, {CONF_LIGHTS: bad})
        assert resp.status == 400, bad
        assert needle in resp.payload["error"], bad
        assert hass.config_entries.updates == [], bad


def test_lights_section_rejects_unknown_and_non_light():
    """存在性：registry 查无 → 未知灯具；非 light 域 → 400。"""
    hass = _stub_ce_hass()
    entry = _domain_entry(data={"kind": KIND_ANL, CONF_LIGHTS: ["light.a"]})
    hass.config_entries.add(entry)
    _anl_bucket(hass, _config_manager(entry))
    stubs.seed_registry_entity("light.a")
    stubs.seed_registry_entity("sensor.x", domain="sensor")
    resp = _post_config(hass, {CONF_LIGHTS: ["light.a", "light.ghost"]})
    assert resp.status == 400 and "未知灯具" in resp.payload["error"]
    resp = _post_config(hass, {CONF_LIGHTS: ["sensor.x"]})
    assert resp.status == 400 and "不是灯具实体" in resp.payload["error"]
    assert hass.config_entries.updates == []


def test_lights_section_rejects_virtual_light():
    """F-064（改灯入口）：本集成虚拟灯（platform==DOMAIN 且 domain==light）
    拒绝——判据与向导灯具步同一函数（first_virtual_light 单一来源）。"""
    hass = _stub_ce_hass()
    entry = _domain_entry(data={"kind": KIND_ANL, CONF_LIGHTS: ["light.a"]})
    hass.config_entries.add(entry)
    _anl_bucket(hass, _config_manager(entry))
    stubs.seed_registry_entity("light.a")
    stubs.seed_registry_entity(
        "light.virt", platform="fumiha_lighting"
    )
    resp = _post_config(hass, {CONF_LIGHTS: ["light.a", "light.virt"]})
    assert resp.status == 400 and "light.virt" in resp.payload["error"]
    assert "虚拟灯" in resp.payload["error"]
    assert hass.config_entries.updates == []


def test_lights_section_rejects_unique_id_clash():
    """坑 1：HA 2026.12.1 改 unique_id 撞名只打 ERROR 不拦
    （config_entries.py:2824-2836）——预检自做：他条目占用目标灯集 →
    400 报撞名条目标题。"""
    hass = _stub_ce_hass()
    entry = _domain_entry(
        entry_id="anl1",
        data={"kind": KIND_ANL, CONF_LIGHTS: ["light.a"]},
        unique_id="anl:light.a",
    )
    other = _domain_entry(
        entry_id="anl2",
        data={"kind": KIND_ANL, CONF_LIGHTS: ["light.b"]},
        unique_id="anl:light.b",
        title="别的夜灯组",
    )
    hass.config_entries.add(entry)
    hass.config_entries.add(other)
    _anl_bucket(hass, _config_manager(entry))
    stubs.seed_registry_entity("light.a")
    stubs.seed_registry_entity("light.b")
    resp = _post_config(hass, {CONF_LIGHTS: ["light.b"]})
    assert resp.status == 400
    assert "已被其他条目使用" in resp.payload["error"]
    assert "别的夜灯组" in resp.payload["error"]  # 撞名条目标题可见
    assert hass.config_entries.updates == []


def test_lights_section_shrinks_trims_overrides_and_ci():
    """坑 4 裁剪：灯集收缩 → overrides 键 ⊆ 新灯集、day_ci_lights ⊆ 新
    灯集（_carry_gui_keys 同语义），落盘一次完成。"""
    hass = _stub_ce_hass()
    entry = _domain_entry(
        entry_id="anl1",
        data={
            "kind": KIND_ANL,
            CONF_LIGHTS: ["light.a", "light.b"],
            CONF_OVERRIDES: {
                "light.a": {"brightness": 10, "color_temp_kelvin": 2700},
                "light.b": {"brightness": 20, "color_temp_kelvin": 2500},
            },
            CONF_DAY_ENABLED: True,
            CONF_DAY_CI_LIGHTS: ["light.b"],
        },
        unique_id="anl:light.a,light.b",
    )
    hass.config_entries.add(entry)
    _anl_bucket(hass, _config_manager(entry))
    stubs.seed_registry_entity("light.a")
    resp = _post_config(hass, {CONF_LIGHTS: ["light.a"]})
    assert resp.payload["ok"] is True
    options = hass.config_entries.updates[0][1]["options"]
    assert options[CONF_OVERRIDES] == {
        "light.a": {"brightness": 10, "color_temp_kelvin": 2700}
    }
    assert options[CONF_DAY_CI_LIGHTS] == []
    assert options[CONF_LIGHTS] == ["light.a"]
    assert hass.config_entries.updates[0][1]["unique_id"] == "anl:light.a"
    assert hass.config_entries.updates[0][1]["data"][CONF_LIGHTS] == [
        "light.a"
    ]


def test_lights_section_shrink_releases_removed_ci_virtual():
    """坑 4 归还联动：CI 灯被移出灯集 → 既有归还差集链吃裁剪后的新值，
    旧 zone 虚拟灯 best-effort turn_off（async_release_virtual_light 单一
    来源）。"""
    hass = _stub_ce_hass()
    entry = _domain_entry(
        entry_id="anl1",
        data={
            "kind": KIND_ANL,
            CONF_LIGHTS: ["light.a", "light.b"],
            CONF_DAY_ENABLED: True,
            CONF_DAY_CI_LIGHTS: ["light.b"],
        },
        unique_id="anl:light.a,light.b",
    )
    hass.config_entries.add(entry)
    _anl_bucket(hass, _config_manager(entry))
    stubs.seed_light_zone(hass, "lux-x", "light.b", "卫生间", "light.b_virt")
    stubs.seed_registry_entity("light.a")
    hass.states = SimpleNamespace(
        get=lambda eid: SimpleNamespace(attributes={"mode": "active"})
    )
    resp = _post_config(hass, {CONF_LIGHTS: ["light.a"]})
    assert resp.payload["ok"] is True
    assert ("light", "turn_off", {"entity_id": "light.b_virt"}) in (
        hass.services.calls
    )


def test_lights_section_grow_then_ci_same_patch():
    """坑 3 patch 自洽：lights 扩容 + params.day_ci_lights 引新灯 → 同请求
    组合提交以新灯集校验（validate_params 吃 set(clean)），200 落盘。"""
    hass = _stub_ce_hass()
    entry = _domain_entry(
        entry_id="anl1",
        data={"kind": KIND_ANL, CONF_LIGHTS: ["light.a"]},
        unique_id="anl:light.a",
    )
    hass.config_entries.add(entry)
    _anl_bucket(hass, _config_manager(entry))
    stubs.seed_registry_entity("light.a")
    stubs.seed_registry_entity("light.b")
    stubs.seed_light_zone(hass, "lux-x", "light.b", "卫生间", "light.b_virt")
    resp = _post_config(
        hass,
        {
            CONF_LIGHTS: ["light.a", "light.b"],
            "params": {CONF_DAY_ENABLED: True, CONF_DAY_CI_LIGHTS: ["light.b"]},
        },
    )
    assert resp.payload["ok"] is True
    kw = hass.config_entries.updates[0][1]
    assert kw["data"][CONF_LIGHTS] == ["light.a", "light.b"]
    assert kw["options"][CONF_DAY_CI_LIGHTS] == ["light.b"]


def test_lights_section_absent_keeps_options_only_write():
    """lights 分节缺席 → 既有 options-only 落盘路径不变（回归钉）。"""
    hass = _stub_ce_hass()
    entry = _domain_entry(
        entry_id="anl1",
        data={"kind": KIND_ANL, CONF_LIGHTS: ["light.a"]},
        unique_id="anl:light.a",
    )
    hass.config_entries.add(entry)
    _anl_bucket(hass, _config_manager(entry))
    resp = _post_config(hass, {"params": {"brightness": 40}})
    assert resp.payload["ok"] is True
    kw = hass.config_entries.updates[0][1]
    assert "data" not in kw and "unique_id" not in kw
    assert kw["options"]["brightness"] == 40


def test_lights_section_ci_entry_params_only_writes_options_alone():
    """ANL-F-184 分叉一判别钉：带 CI 条目（显式键与 legacy 两种存量形状）
    仅改 params → 归还块只算差集、不得触碰 new_lights 哨兵，落盘走
    options-only（kw 无 data/unique_id）。修复前归还块把哨兵覆盖成 CI
    清单 → 双写分支把 data.lights 改写成 CI 清单且 unique_id=None。"""
    for extra, label in (
        ({CONF_DAY_CI_LIGHTS: ["light.a"]}, "显式键"),
        ({CONF_DAY_CI_ENABLED: True}, "legacy day_ci_enabled"),
    ):
        hass = _stub_ce_hass()
        entry = _domain_entry(
            entry_id="anl1",
            data={"kind": KIND_ANL, CONF_LIGHTS: ["light.a"], **extra},
            unique_id="anl:light.a",
        )
        hass.config_entries.add(entry)
        _anl_bucket(hass, _config_manager(entry))
        resp = _post_config(hass, {"params": {"brightness": 40}})
        assert resp.payload["ok"] is True, label
        kw = hass.config_entries.updates[0][1]
        assert "data" not in kw and "unique_id" not in kw, label
        assert kw["options"]["brightness"] == 40, label


def test_lights_section_legacy_ci_shrink_trims_and_releases():
    """ANL-F-185 判别钉：legacy 形状（day_ci_enabled=true、无显式键）收缩
    灯集 → 写侧迁移对偶把改前生效清单展开裁剪物化（_carry_gui_keys 同
    构，⊆ 新灯集），被移除灯的虚拟灯归还 turn_off，data.lights/unique_id
    同步重绑。修复前裁剪跳过 → 回填未裁剪旧全集残留存储、归还差集吃旧
    值静默不归还。"""
    hass = _stub_ce_hass()
    entry = _domain_entry(
        entry_id="anl1",
        data={
            "kind": KIND_ANL,
            CONF_LIGHTS: ["light.a", "light.b"],
            CONF_DAY_ENABLED: True,
            CONF_DAY_CI_ENABLED: True,
        },
        unique_id="anl:light.a,light.b",
    )
    hass.config_entries.add(entry)
    _anl_bucket(hass, _config_manager(entry))
    stubs.seed_light_zone(hass, "lux-x", "light.b", "卫生间", "light.b_virt")
    stubs.seed_registry_entity("light.a")
    hass.states = SimpleNamespace(
        get=lambda eid: SimpleNamespace(attributes={"mode": "active"})
    )
    resp = _post_config(hass, {CONF_LIGHTS: ["light.a"]})
    assert resp.payload["ok"] is True
    kw = hass.config_entries.updates[0][1]
    assert kw["options"][CONF_DAY_CI_LIGHTS] == ["light.a"]
    assert kw["data"][CONF_LIGHTS] == ["light.a"]
    assert kw["unique_id"] == "anl:light.a"
    assert ("light", "turn_off", {"entity_id": "light.b_virt"}) in (
        hass.services.calls
    )


def test_lights_section_legacy_ci_grow_freezes_old_set():
    """ANL-F-185 语义选型钉：legacy 形状扩容 → 物化值=改前生效清单∩新灯
    集（_carry_gui_keys 对偶语义），新灯不自动入 CI——与向导改灯同构。
    防按「新灯集全集」重写（那会让扩容静默扩 CI）。"""
    hass = _stub_ce_hass()
    entry = _domain_entry(
        entry_id="anl1",
        data={
            "kind": KIND_ANL,
            CONF_LIGHTS: ["light.a", "light.b"],
            CONF_DAY_ENABLED: True,
            CONF_DAY_CI_ENABLED: True,
        },
        unique_id="anl:light.a,light.b",
    )
    hass.config_entries.add(entry)
    _anl_bucket(hass, _config_manager(entry))
    stubs.seed_registry_entity("light.a")
    stubs.seed_registry_entity("light.b")
    stubs.seed_registry_entity("light.c")
    resp = _post_config(
        hass, {CONF_LIGHTS: ["light.a", "light.b", "light.c"]}
    )
    assert resp.payload["ok"] is True
    kw = hass.config_entries.updates[0][1]
    assert kw["options"][CONF_DAY_CI_LIGHTS] == ["light.a", "light.b"]
    assert kw["data"][CONF_LIGHTS] == ["light.a", "light.b", "light.c"]
    assert kw["unique_id"] == "anl:light.a,light.b,light.c"


# ---------------------------------------------------------------------------
# 步骤 2：snapshot candidates
# ---------------------------------------------------------------------------


def test_snapshot_candidates_filters():
    """候选清单：registry 全量 light 遍历，排除本集成虚拟灯（F-064）/
    disabled_by/hidden_by/非 light 域；名称 name→original_name→entity_id
    兜底；entity_id 排序。"""
    hass = FakeHass()
    _anl_bucket(hass)
    stubs.seed_registry_entity("light.b")
    stubs.seed_registry_entity("light.a", original_name="客厅灯")
    stubs.seed_registry_entity("light.named", name="书房灯")
    stubs.seed_registry_entity(
        "light.virt", platform="fumiha_lighting"
    )
    stubs.seed_registry_entity("light.dis", disabled_by="user")
    stubs.seed_registry_entity("light.hid", hidden_by="user")
    stubs.seed_registry_entity("sensor.x", domain="sensor")
    resp = run(web.AnlSnapshotView().get(FakeRequest(hass)))
    assert resp.payload["candidates"] == [
        {"entity_id": "light.a", "name": "客厅灯"},
        {"entity_id": "light.b", "name": "light.b"},
        {"entity_id": "light.named", "name": "书房灯"},
    ]


def test_snapshot_candidates_empty_registry():
    hass = FakeHass()
    _anl_bucket(hass)
    resp = run(web.AnlSnapshotView().get(FakeRequest(hass)))
    assert resp.payload["candidates"] == []
    assert resp.payload["managers"] == []


# ---------------------------------------------------------------------------
# 步骤 3：/anl/group 建组串 flow
# ---------------------------------------------------------------------------


def test_group_create_success():
    """主路径：4 步串行（kind→lights→times→params）→ create_entry →
    HA 内部 fabricate 条目（服务端只读 entry_id）→ progress 清空。"""
    hass = _stub_ce_hass()
    stubs.seed_registry_entity("light.a")
    stubs.seed_registry_entity("light.b")
    resp = run(
        web.AnlGroupCreateView().post(
            FakeRequest(
                hass,
                {
                    "lights": ["light.a", "light.b"],
                    "times": dict(_FULL_TIMES),
                    "params": dict(_FULL_PARAMS),
                },
            )
        )
    )
    assert resp.payload["ok"] is True
    created = hass.config_entries.get(resp.payload["entry_id"])
    assert created is not None
    assert created.data["kind"] == KIND_ANL
    assert created.data[CONF_LIGHTS] == ["light.a", "light.b"]
    assert created.data["brightness"] == 25
    assert created.data["transition_enabled"] is False  # 两过渡全 0 派生
    assert created.unique_id == "anl:light.a,light.b"
    assert hass.config_entries.flow.in_progress() == []
    assert hass.config_entries.flow.aborted == []  # 成功路径零手动 abort


def test_group_create_virtual_light_form_passthrough():
    """坑 5/7：F-064 在向导灯具步就地拦截（校验零重实现）——form 弹回 →
    400 透传 step_id+errors + async_abort 清 progress。"""
    hass = _stub_ce_hass()
    stubs.seed_registry_entity(
        "light.virt", platform="fumiha_lighting"
    )
    resp = run(
        web.AnlGroupCreateView().post(
            FakeRequest(
                hass,
                {
                    "lights": ["light.virt"],
                    "times": dict(_FULL_TIMES),
                    "params": dict(_FULL_PARAMS),
                },
            )
        )
    )
    assert resp.status == 400
    assert resp.payload["step_id"] == "anl_user"
    assert resp.payload["errors"] == {"base": "light_is_virtual"}
    # REST 面单点映射文案（向导侧同错误走 HA 流程翻译）
    assert resp.payload["error"] == (
        "所选灯具含本集成生成的恒照度虚拟灯，请改选真实灯具"
    )
    assert hass.config_entries.flow.in_progress() == []  # 泄漏清理
    assert len(hass.config_entries.flow.aborted) == 1


def test_group_create_abort_unique_id_conflict():
    """abort 透传（坑 6）：unique_id 冲突在 _finish abort → 400 透传
    reason；HA 已移出 progress，视图不得再 abort（再 abort=UnknownFlow）。"""
    hass = _stub_ce_hass()
    stubs.seed_registry_entity("light.a")
    hass.config_entries.flow.conflict_uid = True
    resp = run(
        web.AnlGroupCreateView().post(
            FakeRequest(
                hass,
                {
                    "lights": ["light.a"],
                    "times": dict(_FULL_TIMES),
                    "params": dict(_FULL_PARAMS),
                },
            )
        )
    )
    assert resp.status == 400
    # reason 单点映射（未登记 reason 才透传原文）
    assert "该灯具集合已被其他夜灯组条目使用" in resp.payload["error"]
    assert hass.config_entries.flow.in_progress() == []
    assert hass.config_entries.flow.aborted == []


def test_group_create_missing_sections_short_circuit():
    """分节缺失 → 400 且不启动 flow（零 flow 泄漏面）。"""
    hass = _stub_ce_hass()
    resp = run(
        web.AnlGroupCreateView().post(
            FakeRequest(hass, {"lights": ["light.a"], "times": {}})
        )
    )
    assert resp.status == 400
    assert "params" in resp.payload["error"]
    assert hass.config_entries.flow.in_progress() == []


def test_group_create_invalid_data_cleanup():
    """schema 形状拒绝（InvalidData）→ 400 + 清 progress（flow 仍在
    progress，必须手动 abort）。"""
    hass = _stub_ce_hass()
    stubs.seed_registry_entity("light.a")
    hass.config_entries.flow.fail_next_configure = InvalidData(
        "Schema validation failed"
    )
    resp = run(
        web.AnlGroupCreateView().post(
            FakeRequest(
                hass,
                {
                    "lights": ["light.a"],
                    "times": dict(_FULL_TIMES),
                    "params": dict(_FULL_PARAMS),
                },
            )
        )
    )
    assert resp.status == 400
    assert "表单校验失败" in resp.payload["error"]
    assert hass.config_entries.flow.in_progress() == []
    assert len(hass.config_entries.flow.aborted) == 1


def test_group_create_schema_reject_stale_shape():
    """桩真 schema 校验判别钉（ANL-F-189）：载荷带 schema 外键 →
    vol.Invalid → InvalidData 路径真触发（不再只能 fail_next_configure
    注入）→ 400「表单校验失败」+ async_abort 清 progress。"""
    hass = _stub_ce_hass()
    stubs.seed_registry_entity("light.a")
    stale_times = dict(_FULL_TIMES)
    stale_times["stale_key"] = 1  # schema 外键 → extra keys not allowed
    resp = run(
        web.AnlGroupCreateView().post(
            FakeRequest(
                hass,
                {
                    "lights": ["light.a"],
                    "times": stale_times,
                    "params": dict(_FULL_PARAMS),
                },
            )
        )
    )
    assert resp.status == 400
    assert "表单校验失败" in resp.payload["error"]
    assert hass.config_entries.flow.in_progress() == []
    assert len(hass.config_entries.flow.aborted) == 1


# ---------------------------------------------------------------------------
# 步骤 4：/anl/group/delete
# ---------------------------------------------------------------------------


def test_group_delete_success():
    """删组主路径：桶内命中 → 原生 async_remove（坑 8：unload→manager
    清理→虚拟灯实体随条目删除，无额外归还动作）。"""
    hass = _stub_ce_hass()
    entry = _domain_entry(
        entry_id="anl1",
        data={"kind": KIND_ANL, CONF_LIGHTS: ["light.a"]},
        unique_id="anl:light.a",
    )
    hass.config_entries.add(entry)
    _anl_bucket(hass, _config_manager(entry))
    resp = run(
        web.AnlGroupDeleteView().post(FakeRequest(hass, {"entry_id": "anl1"}))
    )
    assert resp.payload == {"ok": True, "require_restart": False}
    assert hass.config_entries.removed == ["anl1"]


def test_group_delete_unknown_entry():
    hass = _stub_ce_hass()
    resp = run(
        web.AnlGroupDeleteView().post(FakeRequest(hass, {"entry_id": "nope"}))
    )
    assert resp.status == 404
    assert hass.config_entries.removed == []


def test_group_delete_race_double_submit():
    """并发双击第二发：桶仍命中但 registry 已删 → UnknownEntry → 404
    （错误必须响，不静默装成功）。"""
    hass = _stub_ce_hass()
    entry = _domain_entry(entry_id="anl1", data={"kind": KIND_ANL})
    _anl_bucket(hass, _config_manager(entry))  # 桶有、config_entries 无
    resp = run(
        web.AnlGroupDeleteView().post(FakeRequest(hass, {"entry_id": "anl1"}))
    )
    assert resp.status == 404


# ---------------------------------------------------------------------------
# 注册面
# ---------------------------------------------------------------------------


def test_setup_web_registers_group_views():
    hass = FakeHass()
    run(web.async_setup_web(hass))
    names = {type(v).__name__ for v in hass.http.views}
    assert "AnlGroupCreateView" in names
    assert "AnlGroupDeleteView" in names


def test_limits_payload_has_create_dialog_defaults():
    """建组弹窗表单默认值单一来源（limits_payload）：times_time +
    enum_defaults 与向导选择器默认同值——前端不硬编码。"""
    payload = web.limits_payload()
    assert payload["times_time"] == {
        "trigger_time": "22:00:00",
        "end_time": "06:00:00",
    }
    assert payload["enum_defaults"] == {
        "start_mode": "sunset",
        "end_mode": "sunrise",
    }


def test_json_roundtrip_candidates_payload():
    """snapshot 响应走真 json 序列化（ANL-F-021 同款防线：候选面含中文
    名称，不可序列化对象在桩里就炸）。"""
    hass = FakeHass()
    _anl_bucket(hass)
    stubs.seed_registry_entity("light.a", original_name="客厅灯")
    resp = run(web.AnlSnapshotView().get(FakeRequest(hass)))
    text = json.dumps(resp.payload, ensure_ascii=False)
    assert "客厅灯" in text
