"""Pytest configuration for the Fumiha Lighting integration tests.

Merged stub of the homeassistant module tree: the lux super-set (web/storage/
entity-registry/frontend/http/loader/aiohttp) plus the anl additions
(controllable clock, sun canary, point-in-time recording). Packages added to
sys.path so the carried-over tests can import both by package path
(custom_components.fumiha_lighting.*) and by bare module (logic / manager /
schedule).

这套测试是「桩模式专用」：即使环境里装了真实 HA 也使用桩。
"""

import enum as _enum
import json as _json
import sys as _sys
import types as _types
from datetime import datetime as _datetime
from datetime import time as _time
from pathlib import Path
from typing import Any as _Any

import pytest as _pytest
import voluptuous as vol

Any = _Any  # 桩记录列表的注解用

# light_registry.seed_light_zone 消费（与 lux/const.py DOMAIN 同值；conftest
# 不 import 项目代码，字面量单一来源注释挂靠）
DOMAIN = "fumiha_lighting"

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT
LUX_PKG = ROOT / "custom_components" / "fumiha_lighting" / "lux"
ANL_PKG = ROOT / "custom_components" / "fumiha_lighting" / "anl"
for _p in (REPO_ROOT, LUX_PKG, ANL_PKG):
    _sys.path.insert(0, str(_p))


def _ha_module(name: str, **attrs: _Any) -> _types.ModuleType:
    mod = _types.ModuleType(name)
    for key, value in attrs.items():
        setattr(mod, key, value)
    _sys.modules[name] = mod
    return mod


def _identity(x):
    return x


class _ConfigEntry:
    pass


class AbortFlowStub(Exception):
    """HA AbortFlow 的桩：unique_id 冲突等中止场景（ANL-F-030）。"""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class _UnknownEntry(Exception):
    """HA UnknownEntry 桩：async_remove 对不存在 entry_id 抛出
    （wheel config_entries.py:259；桩只保异常身份与消息）。"""


class _ConfigFlowBase:
    """Base providing the flow helpers config_flow.py calls."""

    # 真 HA 由 flow manager 注入 flow.source；子类 __init__ 可能不调本基类
    # （根 config_flow 只初始化 anl 半边），类属性兜底，测试按需覆盖实例属性
    # shortcut: 桩基类 source 仍是类属性而非 context 派生 property（wheel
    # data_entry_flow.py:707-709 实态是后者；本桩 async_init 已挂 flow.context，
    # 派生链材料就位），集成出现第二个 self.source 消费点或复验触及
    # reconfigure 流 source 语义时升级
    source = "user"

    def __init_subclass__(cls, **kwargs):
        # 吞掉 HA 的 domain= 等类关键字，不转发给 object
        super().__init_subclass__()

    def __init__(self) -> None:
        self.context: dict = {}
        self.unique_id = None
        self._reconfigure_entry = None
        self.source = "user"
        self._abort_calls: list = []
        # 置 True 模拟 unique_id 已被其他条目占用（_abort_if_unique_id_
        # configured 抛 AbortFlowStub）；缺省无冲突
        self._conflict_uid = False

    def add_suggested_values_to_schema(self, schema, suggested_values):
        return schema

    async def async_set_unique_id(self, unique_id, raise_on_progress=True):
        self.unique_id = unique_id

    def _abort_if_unique_id_configured(self, error=None):
        # 记录调用（error 关键字写错即红）；注入冲突时按真 HA 语义中止。
        # getattr 兜底：根 config_flow 的 __init__ 只初始化 anl 半边，
        # 不经本基类 __init__（source 同款问题）
        calls = getattr(self, "_abort_calls", None)
        if calls is None:
            calls = self._abort_calls = []
        calls.append(error)
        if getattr(self, "_conflict_uid", False):
            raise AbortFlowStub(error or "already_configured")
        return None

    # HA 真源码里这些是 @callback 同步方法（集成代码不带 await 直接 return）
    def async_show_form(
        self, step_id, data_schema=None, errors=None, description_placeholders=None
    ):
        # description_placeholders 透传（真 HA 契约）：V1.7.0 A2 查重错误带
        # zone_name 占位，测试断言消费
        return {
            "type": "form",
            "step_id": step_id,
            "errors": errors,
            "data_schema": data_schema,
            "description_placeholders": description_placeholders,
        }

    def async_create_entry(self, title, data):
        return {"type": "create_entry", "title": title, "data": data}

    def async_update_reload_and_abort(
        self, entry, data=None, unique_id=None, title=None, options=None
    ):
        if isinstance(entry, dict):
            entry["data"] = data
            entry["unique_id"] = unique_id
            entry["title"] = title
            if options is not None:
                entry["options"] = options
        else:
            if data is not None:
                entry.data = data
            if unique_id is not None:
                entry.unique_id = unique_id
            if title is not None:
                entry.title = title
            if options is not None:
                entry.options = options
        return {"type": "abort", "reason": "reconfigure_successful"}

    def _get_reconfigure_entry(self):
        return self._reconfigure_entry


class _Store:
    def __init__(self, hass, version, key, **kwargs):
        self.hass = hass
        self.version = version
        self.key = key

    async def async_load(self):
        return None

    async def async_save(self, data):
        return None

    async def async_remove(self):
        return None


class _Selector:
    def __init__(self, *args, **kwargs):
        pass

    def __call__(self, *args, **kwargs):
        # 可调用：让 voluptuous 把桩实例当作普通 validator 编译；透传原值
        # （identity）——_FlowManagerStub 真 schema 校验（R1-fix）的校验产物
        # 回填 handler，返回 None 会把所有 selector 字段值炸成 None，透传
        # 才是「selector 校验合法值原样通过」的桩语义
        return args[0] if args else None


class _SelectorMode:
    BOX = "box"
    SLIDER = "slider"
    DROPDOWN = "dropdown"
    LIST = "list"


class _HomeAssistantError(Exception):
    pass


_ha_module("homeassistant")
_sys.modules["homeassistant"].__path__ = []
_ha_module("homeassistant.components")
_sys.modules["homeassistant.components"].__path__ = []
_ha_module(
    "homeassistant.components.light",
    ATTR_BRIGHTNESS="brightness",
    ATTR_BRIGHTNESS_PCT="brightness_pct",
    ATTR_COLOR_TEMP_KELVIN="color_temp_kelvin",
    ATTR_TRANSITION="transition",
    DOMAIN="light",
    ColorMode=_types.SimpleNamespace(BRIGHTNESS="brightness"),
    LightEntity=type("LightEntity", (), {}),
)
class _ConfigEntryState(_enum.Enum):
    """HA 2026.1.0 homeassistant/config_entries.py:141-159 实证成员集：
    value 是 (str, bool) 元组（recoverable 标记），并非 str-Enum——
    生产代码必须以枚举成员身份比较，禁止裸字符串（真机恒 False）。
    无 "loading" 成员（R8 复验疑点已实证排除）。"""

    LOADED = ("loaded", True)
    SETUP_ERROR = ("setup_error", True)
    MIGRATION_ERROR = ("migration_error", False)
    SETUP_RETRY = ("setup_retry", True)
    NOT_LOADED = ("not_loaded", True)
    FAILED_UNLOAD = ("failed_unload", False)
    SETUP_IN_PROGRESS = ("setup_in_progress", False)
    UNLOAD_IN_PROGRESS = ("unload_in_progress", False)


# 公开别名：测试以 stubs.ConfigEntryState.X 构造条目桩
ConfigEntryState = _ConfigEntryState


_ha_module(
    "homeassistant.config_entries",
    ConfigEntry=_ConfigEntry,
    ConfigEntryState=_ConfigEntryState,
    ConfigFlow=type("ConfigFlow", (_ConfigFlowBase,), {}),
    ConfigFlowResult=dict,
    OptionsFlow=type(
        "OptionsFlow",
        (_ConfigFlowBase,),
        {"__init__": lambda self, config_entry=None: _ConfigFlowBase.__init__(self)},
    ),
    SOURCE_RECONFIGURE="reconfigure",
    SOURCE_USER="user",
    UnknownEntry=_UnknownEntry,
)


class _InvalidData(Exception):
    """HA InvalidData 桩（data_entry_flow.py:130，real=probatio.Invalid 子类）。

    桩不依赖 probatio（本环境未装）：只保异常面与 schema_errors 属性——
    web 建组视图的 except InvalidData 分支与 400 清理面在桩环境可测。
    """

    def __init__(self, message, schema_errors=None):
        super().__init__(message)
        self.schema_errors = schema_errors or {}


_ha_module("homeassistant.data_entry_flow", InvalidData=_InvalidData)
_ha_module(
    "homeassistant.const",
    ATTR_ENTITY_ID="entity_id",
    SERVICE_TURN_OFF="turn_off",
    SERVICE_TURN_ON="turn_on",
    STATE_ON="on",
    STATE_OFF="off",
    STATE_UNAVAILABLE="unavailable",
    STATE_UNKNOWN="unknown",
    SUN_EVENT_SUNRISE="sunrise",
    SUN_EVENT_SUNSET="sunset",
)
def _callback_marker(fn):
    """@callback 桩打标记（ANL-F-045 结构防线）：flush 断言所有挂起的
    async_call_later 回调都带标记——漏装饰的闭包进真机 HassJob 会分派到
    executor 线程，桩环境测不出来，用标记锁死。"""
    fn._stub_callback = True
    return fn


_ha_module(
    "homeassistant.core",
    Event=type("Event", (), {}),
    EventStateChangedData=type("EventStateChangedData", (), {}),
    HomeAssistant=type("HomeAssistant", (), {}),
    ServiceCall=type("ServiceCall", (), {}),
    State=type("State", (), {}),
    callback=_callback_marker,
    EVENT_HOMEASSISTANT_STARTED="homeassistant_started",
)
_ha_module("homeassistant.exceptions", HomeAssistantError=_HomeAssistantError)
_ha_module("homeassistant.helpers")
_ha_module(
    "homeassistant.helpers.dispatcher",
    async_dispatcher_connect=lambda *a, **k: lambda: None,
    async_dispatcher_send=lambda *a, **k: None,
    dispatcher_send=lambda *a, **k: None,
)

# 定点调度句柄记录：tests 直接检查 (when, callback) 列表
POINT_IN_TIME_CALLS: list[tuple[_Any, _Any]] = []


def _fake_track_point_in_time(hass, action, when):
    POINT_IN_TIME_CALLS.append((when, action))
    return lambda: POINT_IN_TIME_CALLS.remove((when, action))


CALL_LATER_CALLS: list[tuple[float, Any]] = []


def flush_deferred_callbacks() -> None:
    """执行挂起的 async_call_later 回调（延迟拆除到点）。

    唯一入口（ANL-F-053）：两处测试共用本函数而非各写副本，保证
    _stub_callback 结构断言对每一个挂起回调生效——包括 manager._delay
    产生的闭包（当前测试面尚无该路径，见台账遗留）。
    """
    pending = list(CALL_LATER_CALLS)
    CALL_LATER_CALLS.clear()
    for _delay, action in pending:
        # ANL-F-045 结构防线：漏装饰的闭包在真机 HassJob 分派会落到
        # executor 线程（跨线程拆面板）；桩环境测不出，用标记锁死
        assert getattr(action, "_stub_callback", False), (
            f"async_call_later 回调缺 @callback: {action}"
        )
        action(None)


@_pytest.fixture(autouse=True)
def _reset_call_later_calls():
    """跨测试隔离：延迟回调列表不清理会让 A 测试的 flush 跑到 B 的闭包。"""
    CALL_LATER_CALLS.clear()
    yield
    CALL_LATER_CALLS.clear()


def _fake_async_call_later(hass, delay, action):
    CALL_LATER_CALLS.append((delay, action))

    def _cancel():
        # 容忍重复取消/到点后再取消（web 延迟拆除的 handle 撤销路径）
        if (delay, action) in CALL_LATER_CALLS:
            CALL_LATER_CALLS.remove((delay, action))

    return _cancel


def _fake_track_state_change_event(hass, entities, action):
    return lambda: None


def _fake_track_time_interval(hass, action, interval):
    return lambda: None


_ha_module(
    "homeassistant.helpers.event",
    async_call_later=_fake_async_call_later,
    async_track_point_in_time=_fake_track_point_in_time,
    async_track_state_change_event=_fake_track_state_change_event,
    async_track_time_interval=_fake_track_time_interval,
)
_ha_module(
    "homeassistant.helpers.service",
    async_extract_entity_ids=lambda *a, **k: [],
)
_ha_module(
    "homeassistant.helpers.config_validation",
    config_entry_only_config_schema=lambda domain: None,
    entity_ids=lambda v: v,
)
_ha_module("homeassistant.helpers.storage", Store=_Store)


class _EntityRegistryStub:
    """er.async_get(hass) 的返回物：模块级单例，测试直接塞 _entries_for。

    _entities（F-058/F-064）：entity_id → 注册表条目桩（带 platform/domain
    属性），供注册表身份校验用；缺省空表 = 全部未知（原语义不变）。
    """

    def __init__(self):
        self._entries_for: dict = {}
        self._entities: dict = {}

    @property
    def entities(self):
        # wheel registry.py：EntityRegistryItems 是 UserDict（values() 直返
        # 底层 dict 视图）——桩直接给 plain dict，全量遍历语义一致
        return self._entities

    def async_get(self, entity_id):
        return self._entities.get(entity_id)


_ENTITY_REGISTRY = _EntityRegistryStub()


@_pytest.fixture(autouse=True)
def _reset_entity_registry():
    """跨测试隔离：注册表条目桩不清理会让 A 测试塞的虚拟灯泄漏到 B。"""
    _ENTITY_REGISTRY._entities.clear()
    _ENTITY_REGISTRY._entries_for.clear()
    yield
    _ENTITY_REGISTRY._entities.clear()
    _ENTITY_REGISTRY._entries_for.clear()


def seed_light_zone(
    hass, entry_id: str, light_entity: str, zone_name: str, virtual_entity_id: str
) -> None:
    """测试桩：为 light_registry.build_light_zone_index 造 lux 桶 runtime +
    虚拟灯注册表条目（V1.7.0 反查表引入后，凡消费反查表的用例先调本助手）。

    runtime 桩只带反查表面消费的三个属性（entry_id/light_entity/zone_name）。
    """
    bucket = hass.data.setdefault(DOMAIN, {}).setdefault("lux", {})
    bucket[entry_id] = _types.SimpleNamespace(
        entry_id=entry_id, light_entity=light_entity, zone_name=zone_name
    )
    _ENTITY_REGISTRY._entries_for[entry_id] = [
        _types.SimpleNamespace(
            unique_id=f"{entry_id}-light",
            entity_id=virtual_entity_id,
            domain="light",
        )
    ]


def seed_registry_entity(
    entity_id: str,
    *,
    domain: str = "light",
    platform: str = "hue",
    disabled_by=None,
    hidden_by=None,
    name=None,
    original_name=None,
):
    """测试桩：向注册表塞一条实体条目（V1.10.0 candidates/改灯存在性用）。

    属性面 = web 候选遍历消费的字段全集（entity_id/domain/platform/
    disabled_by/hidden_by/name/original_name，wheel RegistryEntry:264 起）。
    """
    entry = _types.SimpleNamespace(
        entity_id=entity_id,
        domain=domain,
        platform=platform,
        disabled_by=disabled_by,
        hidden_by=hidden_by,
        name=name,
        original_name=original_name,
    )
    _ENTITY_REGISTRY._entities[entity_id] = entry
    return entry


def _async_entries_for_config_entry(registry, entry_id):
    return registry._entries_for.get(entry_id, [])


_ha_module(
    "homeassistant.helpers.entity_registry",
    async_get=lambda hass: _ENTITY_REGISTRY,
    async_entries_for_config_entry=_async_entries_for_config_entry,
)
_ha_module("homeassistant.helpers.device_registry", DeviceInfo=dict)
_ha_module(
    "homeassistant.helpers.selector",
    TextSelector=_Selector,
    TextSelectorConfig=_Selector,
    TextSelectorType=_types.SimpleNamespace(TEXT="text"),
    EntitySelector=_Selector,
    EntitySelectorConfig=_Selector,
    NumberSelector=_Selector,
    NumberSelectorConfig=_Selector,
    NumberSelectorMode=_SelectorMode,
    BooleanSelector=_Selector,
    SelectSelector=_Selector,
    SelectSelectorConfig=_Selector,
    SelectSelectorMode=_SelectorMode,
    TimeSelector=_Selector,
)

# frontend（面板/注册表双路径）
_ha_module(
    "homeassistant.components.frontend",
    DATA_PANELS="frontend_panels",
    async_register_built_in_panel=lambda hass, **kw: hass.data.setdefault(
        "frontend_panels", {}
    ).__setitem__(kw["frontend_url_path"], kw),
    async_remove_panel=lambda hass, path, warn_if_unknown=True: hass.data.get(
        "frontend_panels", {}
    ).pop(path, None),
)


class _UnknownFlow(Exception):
    """HA UnknownFlow 桩：flow 桩对不在 progress 的 flow_id 抛出——web 层
    cleanup 只允许在 flow 仍在 progress 时调用（真源 async_abort 同款）。"""


class _FlowManagerStub:
    """hass.config_entries.flow 桩（V1.10.0 GUI 建组串 flow 用）。

    语义对齐 wheel data_entry_flow.py：async_init 建 handler 流并跑首步
    （config_entries.py:2009 flow.init_step=context["source"]，form 留
    progress）；async_configure 按 cur_step.step_id 分派真 handler 方法
    （AbortFlowStub 异常转 abort result，对齐 _abort_flow_result；form 留
    progress、abort/create_entry 移出 progress）；async_abort 从 progress
    移除，对已完结 flow 再 abort 抛 _UnknownFlow。create_entry 结果补 HA
    manager 侧动作：fabricate 条目桩入 entries 桶并注入 result["result"]
    （wheel config_entries.py:1960+——服务端视图只读 entry_id，勿自构
    条目）。conflict_uid=True 给新建 flow 注入 _conflict_uid（unique_id
    冲突 abort 路径）；fail_next_configure 注入 InvalidData（注入测试面）；
    async_configure 对 cur_step.data_schema 跑真 voluptuous 校验
    （R1-fix：vol.Invalid → InvalidData，校验产物回填 handler）。
    """

    def __init__(self, config_entries):
        self._ce = config_entries
        self._progress: dict = {}
        self._seq = 0
        self.aborted: list = []
        self.conflict_uid = False
        self.fail_next_configure: Exception | None = None

    def in_progress(self) -> list:
        return list(self._progress)

    async def async_init(self, handler, context=None, data=None):
        if not context or "source" not in context:
            raise KeyError("Context not set or doesn't have a source set")
        from custom_components.fumiha_lighting.config_flow import (
            FumihaLightingConfigFlow,
        )

        flow = FumihaLightingConfigFlow()
        flow.hass = self._ce.hass
        flow.init_step = context["source"]
        # wheel config_entries.py:1751/1753：flow.handler/context 由 flow
        # manager 注入（source property 从 context 派生，
        # data_entry_flow.py:707-709）——挂上后派生链材料就位
        flow.handler = handler
        flow.context = context
        flow.flow_id = f"flow-{self._seq}"
        self._seq += 1
        if self.conflict_uid:
            flow._conflict_uid = True
        return await self._handle_step(flow, flow.init_step, None)

    async def _handle_step(self, flow, step_id, user_input):
        try:
            result = await getattr(flow, f"async_step_{step_id}")(user_input)
        except AbortFlowStub as err:
            # wheel data_entry_flow._abort_flow_result：AbortFlow 转 abort
            # result 并完结（flow 已移出 progress，调用方勿再 abort）
            result = {"type": "abort", "reason": err.reason}
        result.setdefault("flow_id", flow.flow_id)
        if result["type"] == "form":
            flow.cur_step = result
            self._progress[flow.flow_id] = flow
        else:
            if result["type"] == "create_entry":
                result["result"] = self._ce.fabricate_entry(flow, result)
            self._progress.pop(flow.flow_id, None)
        return result

    async def async_configure(self, flow_id, user_input=None):
        flow = self._progress.get(flow_id)
        if flow is None:
            raise _UnknownFlow(flow_id)
        if self.fail_next_configure is not None:
            err, self.fail_next_configure = self.fail_next_configure, None
            raise err
        # 真 schema 校验（wheel data_entry_flow.py:399-426）：schema 在场且
        # user_input 非 None 时校验，vol.Invalid → InvalidData；校验产物
        # （键集过滤 + Required 默认值填充）替换原始输入喂 handler
        data_schema = flow.cur_step.get("data_schema")
        if data_schema is not None and user_input is not None:
            try:
                user_input = data_schema(user_input)
            except vol.Invalid as err:
                raise _InvalidData("Schema validation failed") from err
        return await self._handle_step(flow, flow.cur_step["step_id"], user_input)

    def async_abort(self, flow_id):
        if flow_id not in self._progress:
            raise _UnknownFlow(flow_id)
        self._progress.pop(flow_id)
        self.aborted.append(flow_id)


class ConfigEntriesStub:
    """hass.config_entries 桩（V1.10.0 建组/删组面）。

    语义对齐 wheel config_entries.py：async_entry_for_domain_unique_id 按
    (domain, unique_id) 反查（:2386）；async_remove 弹出条目并返回
    {"require_restart": bool}（:2407，桩恒 False），对不存在 entry_id 抛
    UnknownEntry（:2323 async_get_known_entry 同款）；async_update_entry
    记录调用并真实写回 data/options/unique_id（FL-F-011 教训：只记录不
    写回的桩会让顺序依赖用例失真）。updates/removed 供断言。
    """

    def __init__(self, hass, entries=()):
        self.hass = hass
        self._entries: dict = {}
        self._seq = 0
        self.flow = _FlowManagerStub(self)
        self.updates: list = []
        self.removed: list = []
        for entry in entries:
            self._entries[entry.entry_id] = entry

    def add(self, entry) -> None:
        self._entries[entry.entry_id] = entry

    def get(self, entry_id):
        return self._entries.get(entry_id)

    def async_entries(self, domain=None):
        return [
            e
            for e in self._entries.values()
            if domain is None or getattr(e, "domain", None) == domain
        ]

    def async_entry_for_domain_unique_id(self, domain, unique_id):
        for e in self._entries.values():
            if getattr(e, "domain", None) == domain and e.unique_id == unique_id:
                return e
        return None

    async def async_remove(self, entry_id):
        entry = self._entries.pop(entry_id, None)
        if entry is None:
            raise _UnknownEntry(entry_id)
        self.removed.append(entry_id)
        return {"require_restart": False}

    def async_update_entry(self, entry, **kw):
        if "options" in kw:
            entry.options = kw["options"]
        if "data" in kw:
            entry.data = kw["data"]
        if "unique_id" in kw:
            entry.unique_id = kw["unique_id"]
        self.updates.append((entry, kw))
        return True

    def fabricate_entry(self, flow, result):
        """create_entry 的 manager 侧动作（桩版）：条目桩入桶、注
        result["result"]（真源 config_entries.py:1960+）。"""
        entry = _types.SimpleNamespace(
            entry_id=f"entry-new-{self._seq}",
            title=result.get("title", ""),
            data=dict(result.get("data") or {}),
            options={},
            unique_id=flow.unique_id,
            disabled_by=None,
            state=ConfigEntryState.LOADED,
            domain="fumiha_lighting",
        )
        self._seq += 1
        self._entries[entry.entry_id] = entry
        return entry


class _StaticPathConfig:
    def __init__(self, url_path, path, cache_headers=True):
        self.url_path = url_path
        self.path = path
        self.cache_headers = cache_headers


class _HomeAssistantView:
    requires_auth = False


def _require_admin(func):
    func._require_admin_applied = True
    return func


_ha_module(
    "homeassistant.components.http",
    HomeAssistantView=_HomeAssistantView,
    StaticPathConfig=_StaticPathConfig,
    require_admin=_require_admin,
)

# loader（manifest 版本缓存戳）
_VERSIONS = {"fumiha_lighting": "1.0.0"}


def _get_loaded_integration(hass, domain):
    class _Loaded:
        version = _VERSIONS.get(domain)

    return _Loaded()


_ha_module("homeassistant.loader", async_get_loaded_integration=_get_loaded_integration)


# sun canary：固定锚点测试不应触达 astral（继承 BaseException 绕过兜底）
class _AstralCanary(BaseException):
    """继承 BaseException：绕过 manager._sun_dt 的 except Exception 兜底。"""


def _astral_canary(*_args, **_kwargs):
    raise _AstralCanary("astral 被调用——固定锚点测试不应触达")


_ha_module("homeassistant.helpers.sun", get_astral_event_date=_astral_canary)


# aiohttp：无条件打桩——真实 Response 的负载对象会让 snapshot 断言面
# 随环境漂移（lux LX-F-018 同款教训）；桩保证 resp.payload 恒为 dict。
# json_response 走真 json.dumps 往返（ANL-F-021）：time 等不可序列化对象
# 在桩里就抛 TypeError，而不是漏到真机才炸 GET。
_ha_module("aiohttp")
_aio_web = _ha_module("aiohttp.web")
_aio_web.Request = type("Request", (), {})


class _StubResponse:
    def __init__(self, payload=None, status=200):
        self.payload = payload
        self.status = status


def _stub_json_response(data, status=200):
    return _StubResponse(payload=_json.loads(_json.dumps(data)), status=status)


_aio_web.Response = _StubResponse
_aio_web.json_response = _stub_json_response


# homeassistant.util.dt：可控时钟（anl）+ 全套 lux 需要的方法
class _FakeClock:
    now_dt = _datetime(2026, 10, 12, 12, 0, 0)


@_pytest.fixture(autouse=True)
def _restore_fake_clock():
    """防止单个测试改写 _FakeClock.now_dt 后泄漏到后续测试（ANL 源仓同款）。"""
    saved = _FakeClock.now_dt
    yield
    _FakeClock.now_dt = saved


_dt_mod = _types.ModuleType("homeassistant.util.dt")
_dt_mod.now = lambda *a, **k: _FakeClock.now_dt


def _parse_time(value):
    try:
        return _time.fromisoformat(value)
    except (TypeError, ValueError):
        return None  # 真实 HA 的 parse_time 失败返回 None


def _parse_datetime(value):
    if not isinstance(value, str):
        raise TypeError("parse_datetime expects a string (as real HA does)")
    try:
        return _datetime.fromisoformat(value)
    except ValueError:
        return None


_dt_mod.parse_time = _parse_time
_dt_mod.parse_datetime = _parse_datetime
_dt_mod.as_local = lambda x: x
_dt_mod.as_utc = lambda x: x
_dt_mod.utcnow = lambda: _datetime.utcnow()
_ha_module("homeassistant.util", dt=_dt_mod)
_util_mod = _sys.modules["homeassistant.util"]
_util_mod.__path__ = []
_sys.modules["homeassistant.util.dt"] = _dt_mod

# 子模块挂到父模块属性上，供 from homeassistant.helpers import X 使用
for name in [m for m in list(_sys.modules) if m.startswith("homeassistant.")]:
    parent_name, _, child = name.rpartition(".")
    parent = _sys.modules.get(parent_name)
    if parent is not None:
        setattr(parent, child, _sys.modules[name])
