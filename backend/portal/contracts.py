"""组件契约快照：配置与外壳定义冻结，权限/上下架仍读取实时状态。"""
from copy import deepcopy
import hashlib
import json
from types import SimpleNamespace

from rest_framework.exceptions import ValidationError

from portal.schema import validate_schema_definition
from portal.validation import validate_widget_config

CONTRACT_FORMAT = 1
COMPONENT_VERSION = 1
SUPPORTED_COMPONENT_VERSIONS = {1}


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def type_definition(widget_type, patch=None):
    patch = patch or {}
    return {
        "format": CONTRACT_FORMAT,
        "component_version": COMPONENT_VERSION,
        "type_code": patch.get("code", widget_type.code),
        "config_schema": deepcopy(patch.get("config_schema", widget_type.config_schema) or {}),
        "default_chrome": deepcopy(patch.get("default_chrome", widget_type.default_chrome) or {}),
    }


def type_revision(widget_type, patch=None):
    return fingerprint(type_definition(widget_type, patch))


def build_contract(widget_type, patch=None):
    definition = type_definition(widget_type, patch)
    definition["config_schema"] = validate_schema_definition(definition["config_schema"])
    if not isinstance(definition["default_chrome"], dict):
        raise ValidationError({"default_chrome": ["默认外壳必须是对象"]})
    return {**definition, "revision": fingerprint(definition)}


def checked_contract(value):
    if not isinstance(value, dict) or type(value.get("format")) is not int or value["format"] != CONTRACT_FORMAT:
        raise ValidationError({"contract": ["组件契约格式不受支持"]})
    if type(value.get("component_version")) is not int or value["component_version"] not in SUPPORTED_COMPONENT_VERSIONS:
        raise ValidationError({"contract": ["组件运行版本不受支持"]})
    if not isinstance(value.get("type_code"), str) or not value["type_code"]:
        raise ValidationError({"contract": ["组件类型标识缺失"]})
    definition = {key: deepcopy(value.get(key)) for key in ("format", "component_version", "type_code", "config_schema", "default_chrome")}
    if fingerprint(definition) != value.get("revision"):
        raise ValidationError({"contract": ["组件契约指纹不一致"]})
    validate_schema_definition(definition["config_schema"])
    if not isinstance(definition["default_chrome"], dict):
        raise ValidationError({"contract": ["组件外壳快照不合法"]})
    return deepcopy(value)


def existing_or_current(widget_type, value):
    return build_contract(widget_type) if value is None or value == {} else checked_contract(value)


def validate_contract_config(contract, config, *, user_scope=False):
    contract = checked_contract(contract)
    return validate_widget_config(SimpleNamespace(config_schema=contract["config_schema"]), config, user_scope=user_scope)


def runtime_payload(widget_type, binding, config, *, preview=False):
    """旧数据保持原行为并明确标记；损坏绑定不回退到最新定义执行。"""
    if not preview and (binding == {} or binding is None):
        return {
            "type": widget_type.code,
            "config": deepcopy(config or {}),
            "default_chrome": deepcopy(widget_type.default_chrome or {}),
            "runtime": {"format": 1, "componentVersion": 1, "typeCode": widget_type.code,
                        "state": "legacy", "revision": type_revision(widget_type)},
        }
    try:
        contract = build_contract(widget_type) if preview else checked_contract(binding)
        # 存储内容已由服务端写入，包含管理员默认值；user_scope 只用于客户端输入。
        normalized = validate_contract_config(contract, config)
        return {
            "type": contract["type_code"], "config": normalized,
            "default_chrome": contract["default_chrome"],
            "runtime": {"format": 1, "componentVersion": contract["component_version"],
                        "typeCode": contract["type_code"], "state": "preview" if preview else "bound", "revision": contract["revision"]},
        }
    except (ValidationError, TypeError, ValueError):
        return {
            "type": widget_type.code, "config": {}, "default_chrome": {},
            "runtime": {"format": 1, "componentVersion": 1, "typeCode": widget_type.code,
                        "state": "invalid", "diagnostic": "组件配置版本不可用，请联系门户管理员检查并重新发布"},
        }


def runtime_from_template(instance, *, preview=False):
    wt = instance["widget_type"]
    return runtime_payload(SimpleNamespace(**wt), instance.get("bound_contract", {}), instance["config"], preview=preview)
