import json
import logging
from datetime import datetime, timedelta
from django.shortcuts import redirect
from typing import Any

from django.conf import settings
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.renderers import JSONRenderer
from rest_framework.views import APIView

from .parsers import TextPlainIAMParser

from dvadmin.system.login_policy import client_pwd_change_count
from dvadmin.system.models import Area, Dept, Menu, Role, RoleMenuPermission, Users
from dvadmin.system.views.login import LoginSerializer
from dvadmin.utils.json_response import DetailResponse, ErrorResponse
from dvadmin.utils.request_util import save_login_log

from .login_password_rsa import (
    get_login_public_key_pem,
    iam_login_rsa_enabled,
    resolve_restful_login_password,
)
from .iam_client import (
    build_glo_url,
    build_set_idp_cookie_url,
    effective_idp_password_mode_label,
    get_iam_user_info_for_frontend,
    get_idp_token,
    get_idp_user_attributes,
    iam_restful_diag_enabled,
    idp_authenticate,
    is_idp_token_valid_detail,
    sync_zombie_account,
    send_sm_check_code,
    validate_cas_p3_service_ticket,
)
from .sync_protocol import (
    IAMProtocolError,
    as_bool,
    as_list,
    build_sync_http_response_from_outer,
    build_error_response,
    get_payload_value,
    normalize_gender_in,
    normalize_gender_out,
    parse_iam_payload,
    resolve_iam_enable_field,
    validate_common_security,
    wrap_sync_response_payload,
)

logger = logging.getLogger(__name__)
# 与 uvicorn 共用 file/console handlers，避免只看 server.log 时漏掉 IAM 调试行
_uv_application_log = logging.getLogger("uvicorn.error")

# IAM 用户创建缺省角色：默认使用系统内置“用户(public)”角色，可通过 settings 覆盖
_IAM_DEFAULT_USER_ROLE_KEY = getattr(settings, "IAM_DEFAULT_USER_ROLE_KEY", "public")
# IAM 机构根编码：当创建请求未传 pbm 时，默认挂到该根机构下（根机构自身除外）
_IAM_DEFAULT_ROOT_ORG_BM = getattr(settings, "IAM_DEFAULT_ROOT_ORG_BM", "11000001")


def _rdp_enabled_from_iam_account_org_enable(iam_enable_value) -> bool:
    """
    IAM 侧账号/组织字段 enable：true=启用，false=禁用。
    本系统 Users.is_active / Dept.status：True=启用。
    未传时默认启用（与 IAM true 一致）。
    """
    return bool(as_bool(iam_enable_value, True))


def get_client_ip(request):
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR") or "127.0.0.1"


def validate_anonymous_login_captcha_if_enabled(data: dict) -> None:
    """
    与 dvadmin.system.views.login.LoginSerializer 一致：开启 base.captcha_state 时校验图形验证码。
    失败抛出 ValueError（文案可直接返回前端）。
    """
    from application import dispatch
    from captcha.views import CaptchaStore

    if not dispatch.get_system_config_values("base.captcha_state"):
        return
    captcha = data.get("captcha", None)
    if captcha is None or str(captcha).strip() == "":
        raise ValueError("验证码不能为空")
    captcha_key = data.get("captchaKey")
    if captcha_key is None:
        raise ValueError("验证码标识缺失，请刷新验证码")
    image_code = CaptchaStore.objects.filter(id=captcha_key).first()
    five_minute_ago = datetime.now() - timedelta(hours=0, minutes=5, seconds=0)
    if image_code and five_minute_ago > image_code.expiration:
        image_code.delete()
        raise ValueError("验证码过期")
    if image_code and (
        image_code.response == captcha or image_code.challenge == captcha
    ):
        image_code.delete()
        return
    if image_code:
        image_code.delete()
    raise ValueError("图片验证码错误")


_RISKY_PASSWORD_CHARS = set("<>+/&= #%?")


def _password_has_risky_chars(password) -> bool:
    """检测密码是否含 IAM 认证接口兼容性差的特殊字符。

    竹云协议要求参数值先 urlEncode；IAM 认证接口对部分特殊字符（<> 等）
    存在解码/校验缺陷，官网可登录但 REST 认证失败。
    """
    try:
        return any(ch in _RISKY_PASSWORD_CHARS for ch in str(password or ""))
    except Exception:
        return False


def _friendly_iam_idp_authenticate_error(message: str) -> str:
    """竹云 Restful 错误码表（节选）→ 用户可读文案。"""
    text = (message or "").strip()
    code_map = {
        "001": "IAM 用户名或密码错误",
        "002": "IAM：用户密码已过期",
        "003": "IAM：用户被禁用",
        "004": "IAM：用户被锁定",
        "005": "IAM：需修改密码",
        "009": "IAM：认证方式未配置",
        "Parameters_missing": "IAM：认证参数不被支持（如密码含 <> 等特殊字符，请修改IAM密码后重试）",
        "invalid_appId": "IAM：appId 无效",
        "invalid_auth_method": "IAM：认证方式无效",
        "wrong_remoteIp": "IAM：客户端 IP 与票据校验不一致（请检查网关 X-Forwarded-For）",
    }
    if text in code_map:
        return code_map[text]
    if "userpass" in text.lower() or "invalid" in text.lower():
        return "IAM 登录失败，请核对账号密码"
    return f"IAM 认证失败：{text}"


def _iam_idp_authenticate_diag_for_response(request, remote_ip: str, iam_error_text: str) -> dict:
    """不含密钥/密文全文，供浏览器 Network 查看（仅 iam_restful_diag_enabled 时返回）。"""
    from urllib.parse import urlparse

    base = str(getattr(settings, "IAM_BASE_URL", "") or "").strip()
    try:
        host = urlparse(base).netloc or (base[:120] if base else "")
    except Exception:
        host = (base[:120] if base else "")
    sm4_on = str(getattr(settings, "IAM_SYNC_SM4_ENABLE", False)).strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    return {
        "step": "IDPAuthenticate",
        "iam_raw_message": str(iam_error_text or "").strip(),
        "effective_password_mode": effective_idp_password_mode_label(),
        "configured_IAM_IDP_PASSWORD_MODE": str(getattr(settings, "IAM_IDP_PASSWORD_MODE", "") or "").strip(),
        "IAM_SYNC_SM4_ENABLE": sm4_on,
        "remote_ip_sent_to_iam": remote_ip,
        "iam_base_host": host,
        "IAM_APP_ID_set": bool(str(getattr(settings, "IAM_APP_ID", "") or "").strip()),
        "IAM_APP_KEY_set": bool(str(getattr(settings, "IAM_APP_KEY", "") or "").strip()),
        "x_forwarded_for_prefix": (request.META.get("HTTP_X_FORWARDED_FOR") or "")[:200],
        "note": "001 多为 IAM 判定密码错误；若密码无误，核对 IAM_IDP_PASSWORD_MODE 与 IAM 约定（openssl_des_salted / plain / sm4）及网关 remoteIp。",
    }


def _q_account_like_iam(v: str) -> Q:
    return (
        Q(username=v)
        | Q(email=v)
        | Q(mobile=v)
        | Q(first_name=v)
        | Q(last_name=v)
    )


def match_local_user_for_iam_emp_mail_attrs(attrs: dict) -> tuple[Users | None, str | None]:
    """按 IAM 约定用 employeeNumber + mail 匹配本地用户；成功返回 (user, None)，失败返回 (None, msg)。"""
    emp = str(attrs.get("employeeNumber") or "").strip()
    mail = str(attrs.get("mail") or "").strip()
    if not emp and not mail:
        return None, "IAM 未返回 employeeNumber 或 mail，无法与本地用户对齐。"

    u_emp = Users.objects.filter(_q_account_like_iam(emp)).first() if emp else None
    u_mail = Users.objects.filter(_q_account_like_iam(mail)).first() if mail else None

    if emp and mail:
        if u_emp and u_mail:
            if u_emp.pk != u_mail.pk:
                return None, "IAM 工号(employeeNumber)与 mail 在本系统解析为不同用户，请管理员核对 IAM 与本地数据。"
            return u_emp, None
        if u_emp and not u_mail:
            return None, (
                f"IAM mail「{mail}」在本系统无匹配用户；工号「{emp}」已匹配到其他用户，请核对 mail 是否应对齐本地用户名等字段。"
            )
        if u_mail and not u_emp:
            return None, (
                f"IAM 工号「{emp}」在本系统无匹配用户；mail「{mail}」已匹配到用户，请核对本地 first_name 等工号字段。"
            )
        return (
            None,
            (
                f"IAM 工号「{emp}」与 mail「{mail}」均未在本系统找到对应用户"
                f"（比对字段：username、email、mobile、first_name、last_name）。"
            ),
        )
    if emp:
        if not u_emp:
            return None, f"IAM 工号「{emp}」在本系统无对应用户（请核对 first_name 等工号存储字段）。"
        return u_emp, None
    if not u_mail:
        return None, f"IAM mail「{mail}」在本系统无对应用户（请核对是否应对齐本地用户名等）。"
    return u_mail, None


def issue_iam_login_jwt_detail_response(request, user: Users, *, iam_token_id: str | None = None):
    """签发与账号密码登录一致的 JWT，并写登录日志。"""
    if not user.is_active:
        return ErrorResponse(msg="账号已被锁定,联系管理员解锁", code=4000)
    refresh = LoginSerializer.get_token(user)
    data = {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
        "username": user.username,
        "name": user.name,
        "userId": user.id,
        "avatar": user.avatar,
        "user_type": user.user_type,
        "pwd_change_count": client_pwd_change_count(user),
    }
    if iam_token_id:
        data["iamTokenId"] = iam_token_id
    dept = getattr(user, "dept", None)
    if dept:
        data["dept_info"] = {"dept_id": dept.id, "dept_name": dept.name}
    role = getattr(user, "role", None)
    if role:
        data["role_info"] = list(role.values("id", "name", "key"))
    request.user = user
    save_login_log(request=request)
    user.login_error_count = 0
    user.save(update_fields=["login_error_count"])
    return DetailResponse(data=data, msg="ok")


def _iam_json(data: dict) -> HttpResponse:
    payload = wrap_sync_response_payload(data)
    if getattr(settings, "IAM_SYNC_LOG_RESPONSES", False):
        try:
            inner_txt = json.dumps(data, ensure_ascii=False)
            outer_txt = json.dumps(payload, ensure_ascii=False)
            if len(outer_txt) > 6000:
                outer_txt = outer_txt[:6000] + "...(truncated,len=%s)" % (len(outer_txt),)
            _uv_application_log.info("[IAM sync wire response] inner_plain=%s | outer=%s", inner_txt, outer_txt)
        except Exception as exc:
            _uv_application_log.warning("[IAM sync wire response] log failed: %s", exc)
    return build_sync_http_response_from_outer(payload)


def _ok_payload(bim_request_id: str, **extra) -> dict:
    data = {
        "bimRequestId": bim_request_id,
        "resultCode": "0",
        "message": "success",
    }
    data.update(extra)
    return data


def _response_with_error(payload: dict, message: str, result_code: str = "500") -> JsonResponse:
    return _iam_json(build_error_response(payload.get("bimRequestId"), message, result_code))


def _get_dept_by_code(dept_code: str):
    """
    IAM 机构相关 bm / pbm：一律按字符串与 Dept.key 匹配。
    不做纯数字回退 Dept.id，避免与 IAM 编码（如 "104K"、带前导零等）混淆。
    """
    text = str(dept_code or "").strip()
    if not text:
        return None
    return Dept.objects.filter(key=text).first()


def _get_iam_bim_org_id(payload: dict) -> str:
    """机构主键：与本系统 Dept.id 对齐（即 OrgCreate 返回的 uid）。"""
    return str(get_payload_value(payload, ["bimOrgId", "orgId", "iamOrgId", "IAMOrgId"]) or "").strip()


def _get_roles_by_codes(role_codes: list[str]):
    if not role_codes:
        return []
    roles = list(Role.objects.filter(key__in=role_codes))
    unresolved_codes = [code for code in role_codes if code and code not in {r.key for r in roles}]
    id_codes = [int(code) for code in unresolved_codes if str(code).isdigit()]
    if id_codes:
        roles.extend(list(Role.objects.filter(id__in=id_codes)))
    unique = {}
    for role in roles:
        unique[role.id] = role
    return list(unique.values())


def _resolve_iam_role_ids(role_ids_raw: str) -> list:
    """将 IAM 推送的 roleIds 字符串解析为系统 Role 对象列表。

    roleIds 格式：逗号分隔的角色编码（如 \"DEPT_MANAGER,KPI_VIEWER\"），
    也兼容 JSON 数组格式（如 [\"ROLE_A\", \"ROLE_B\"]）。
    未匹配到的编码静默忽略。
    """
    if not role_ids_raw:
        return []
    text = str(role_ids_raw).strip()
    codes: list[str] = []
    if text.startswith("[") and text.endswith("]"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                codes = [str(v).strip() for v in parsed if str(v).strip()]
        except json.JSONDecodeError:
            codes = [part.strip() for part in text.split(",") if part.strip()]
    else:
        codes = [part.strip() for part in text.split(",") if part.strip()]
    return _get_roles_by_codes(codes)


def _extract_user_attrs(payload: dict) -> dict:
    return {
        "username": get_payload_value(payload, ["username", "userName", "loginName", "attr1"]),
        "bm": get_payload_value(payload, ["bm", "deptCode", "orgCode", "attr2"]),
        "sectionBm": get_payload_value(payload, ["sectionBm", "attr11"]),
        "fullUsername": get_payload_value(payload, ["fullUsername", "name", "nickName", "fullname", "attr3"]),
        "emailAddress": get_payload_value(payload, ["emailAddress", "email", "mail", "attr4"]),
        "phoneNumber": get_payload_value(payload, ["phoneNumber", "mobile", "phonenumber", "attr5"]),
        "gender": get_payload_value(payload, ["gender", "sex", "attr6"]),
        "roleIds": get_payload_value(payload, ["roleIds", "roles", "attr7"]),
        "employeeId": get_payload_value(payload, ["employeeId", "attr9"]),
        "enable": resolve_iam_enable_field(
            payload, ["__ENABLE__", "__enable__", "enable", "status", "attr8"]
        ),
    }


def _extract_org_attrs(payload: dict) -> dict:
    return {
        # 不与 fullName 共用 attr1，避免 IAM 只传 attr1 时 bm/fullName 被解析成同一串
        "bm": get_payload_value(payload, ["bm", "deptCode", "orgCode", "code", "attr2"]),
        "pbm": get_payload_value(payload, ["pbm", "parentCode", "parentBm", "parentOrgCode", "attr3"]),
        "fullName": get_payload_value(
            payload, ["fullName", "fullname", "deptName", "orgName", "name", "attr1"]
        ),
        "enable": resolve_iam_enable_field(
            payload, ["__ENABLE__", "__enable__", "enable", "status", "attr4"]
        ),
    }


def _extract_role_attrs(payload: dict) -> dict:
    return {
        "roleId": get_payload_value(payload, ["roleId", "roleCode", "key", "attr1"]),
        "roleName": get_payload_value(payload, ["roleName", "name", "attr2"]),
        "resourceList": get_payload_value(payload, ["ResourceList", "resourceList", "resources", "attr3"]),
        "enable": get_payload_value(payload, ["__ENABLE__", "__enable__", "enable", "status", "attr4"]),
    }


def _extract_resource_attrs(payload: dict) -> dict:
    return {
        "resourceType": get_payload_value(payload, ["resourceType", "type"]),
        "resourceId": get_payload_value(payload, ["resourceId", "code", "attr1"]),
        "resourceName": get_payload_value(payload, ["resourceName", "name", "attr2"]),
        "desc": get_payload_value(payload, ["desc", "description", "remark", "attr3"]),
        "enable": get_payload_value(payload, ["enable", "status", "__ENABLE__", "attr4"]),
    }


def _serialize_user_for_iam(user: Users) -> dict:
    user_dept = getattr(user, "dept", None)
    user_section_dept = getattr(user, "section_dept", None)
    role_keys = [r.key for r in getattr(user, "role", None).all()] if getattr(user, "role", None) else []
    return {
        "uid": str(user.id),
        "username": user.username,
        "fullUsername": user.name,
        "emailAddress": user.email or "",
        "phoneNumber": user.mobile or "",
        "gender": normalize_gender_out(user.gender),
        "bm": user_dept.key if user_dept else "",
        "sectionBm": user_section_dept.key if user_section_dept else "",
        "roleIds": ",".join(role_keys) if role_keys else "",
        "employeeId": user.first_name or "",
        "enable": bool(user.is_active),
    }


def _serialize_org_for_iam(dept: Dept) -> dict:
    parent_dept = getattr(dept, "parent", None)
    return {
        "uid": str(dept.id),
        "bm": dept.key or str(dept.id),
        "pbm": parent_dept.key if parent_dept else "",
        "fullName": dept.name,
        # RDP：status True=启用；与对接表「enable：true 为启用」一致
        "enable": bool(dept.status),
    }


def _menus_for_resource_list(resource_list_value) -> list[Menu]:
    resource_ids = as_list(resource_list_value)
    if not resource_ids:
        return []
    menus = list(Menu.objects.filter(id__in=[int(v) for v in resource_ids if str(v).isdigit()]))
    existing_ids = {str(m.id) for m in menus}
    unresolved = [v for v in resource_ids if v not in existing_ids]
    if unresolved:
        menus.extend(list(Menu.objects.filter(web_path__in=unresolved)))
    unique = {}
    for menu in menus:
        unique[menu.id] = menu
    return list(unique.values())


def _build_role_resource_list(role: Role) -> str:
    menu_ids = list(
        RoleMenuPermission.objects.filter(role=role, menu_id__isnull=False).values_list("menu_id", flat=True).distinct()
    )
    return ",".join([str(mid) for mid in menu_ids])


def _serialize_role_for_iam(role: Role) -> dict:
    return {
        "uid": str(role.id),
        "roleId": role.key,
        "roleName": role.name,
        "ResourceList": _build_role_resource_list(role),
        "enable": bool(role.status),
    }


def _resolve_resource_type(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text in {"area", "menu"}:
        return text
    raise IAMProtocolError("resourceType 不支持")


def _serialize_resource_for_iam(resource_type: str, obj) -> dict:
    if resource_type == "area":
        return {
            "uid": str(obj.id),
            "resourceId": obj.code,
            "resourceName": obj.name,
            "desc": "",
            "enable": bool(obj.enable),
            "resourceType": "area",
        }
    return {
        "uid": str(obj.id),
        "resourceId": obj.web_path or str(obj.id),
        "resourceName": obj.name,
        "desc": obj.component_name or "",
        "enable": bool(obj.status),
        "resourceType": "menu",
    }


class IAMSyncBaseView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    # IAM 连接器可能带 Accept: text/html，禁止走 Browsable API，避免 optional_logout/csrf 模板报错
    renderer_classes = [JSONRenderer]
    # 支持 text/plain（Java 客户端常见），否则 DRF 在进视图前就报「不支持请求中的媒体类型」
    parser_classes = [JSONParser, MultiPartParser, FormParser, TextPlainIAMParser]

    def dispatch(self, request, *args, **kwargs):
        try:
            return super().dispatch(request, *args, **kwargs)
        except IAMProtocolError as exc:
            # parse_iam_payload 等若在子类 try 外抛出，此处仍返回 IAM 约定 JSON
            return _response_with_error({}, str(exc))

    def handle_exception(self, exc):
        # DRF 在 dispatch 内部捕获 post() 等抛出的异常，不会冒泡到上面的 dispatch try
        if isinstance(exc, IAMProtocolError):
            return _response_with_error({}, str(exc))
        return super().handle_exception(exc)

    def parse_and_validate(self, request):
        payload = parse_iam_payload(request)
        if not payload:
            raise IAMProtocolError("请求体为空或格式错误")
        validate_common_security(payload)
        return payload


class SchemaServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")

            def _f(name: str, field_type: str = "String", required: bool = True, multivalued: bool = False) -> dict:
                return {
                    "name": name,
                    "type": field_type,
                    "required": required,
                    "multivalued": multivalued,
                }

            schema_payload = {
                "bimRequestId": bim_request_id,
                "account": [
                    _f("uid"),
                    _f("username"),
                    _f("fullUsername"),
                    _f("emailAddress", required=False),
                    _f("phoneNumber", required=False),
                    _f("gender", required=False),
                    _f("bm"),
                    _f("sectionBm", required=False),
                    _f("roleIds", required=False),
                    _f("employeeId", required=False),
                    _f("enable", field_type="boolean", required=False),
                ],
                "organization": [
                    _f("uid"),
                    _f("bm"),
                    _f("pbm", required=False),
                    _f("fullName"),
                    _f("enable", field_type="boolean", required=False),
                ],
                "role": [
                    _f("uid"),
                    _f("roleId"),
                    _f("roleName"),
                    _f("ResourceList", required=False),
                    _f("enable", field_type="boolean", required=False),
                ],
            }
            return _iam_json(schema_payload)
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"SchemaService 执行失败: {exc}")


class UserCreateServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            attrs = _extract_user_attrs(payload)
            username = str(attrs.get("username") or "").strip()
            full_name = str(attrs.get("fullUsername") or "").strip()
            bm = str(attrs.get("bm") or "").strip()
            section_bm = str(attrs.get("sectionBm") or "").strip()
            _uv_application_log.info("[IAM UserCreate] username=%s bm=%s sectionBm=%s ATTRS=%s", username, bm, section_bm, json.dumps(attrs, ensure_ascii=False))
            if not username:
                raise IAMProtocolError("username 不能为空")
            if not full_name:
                raise IAMProtocolError("fullUsername 不能为空")
            # IAM 约定：bm 为科室，sectionBm 为部门
            resolved_bm = bm if bm else section_bm
            if not resolved_bm:
                raise IAMProtocolError("bm 和 sectionBm 至少填写一个")
            if Users.objects.filter(username=username).exists():
                raise IAMProtocolError("账号已存在")
            dept = _get_dept_by_code(resolved_bm)
            if not dept:
                raise IAMProtocolError("组织机构不存在")
            section_dept = None
            if section_bm:
                section_dept = _get_dept_by_code(section_bm)
            user = Users(
                username=username,
                name=full_name,
                dept=dept,
                section_dept=section_dept,
                email=str(attrs.get("emailAddress") or "").strip(),
                mobile=str(attrs.get("phoneNumber") or "").strip(),
                gender=normalize_gender_in(attrs.get("gender")),
            )
            user.is_active = _rdp_enabled_from_iam_account_org_enable(attrs.get("enable"))
            employee_id = str(attrs.get("employeeId") or "").strip()
            role_ids_raw = str(attrs.get("roleIds") or "").strip()
            user.first_name = employee_id
            user.last_name = role_ids_raw
            user.set_password("Tractor@2026")
            user.save()
            assigned_roles = _resolve_iam_role_ids(role_ids_raw)
            if not assigned_roles:
                default_role = Role.objects.filter(key=_IAM_DEFAULT_USER_ROLE_KEY).first()
                if default_role:
                    assigned_roles = [default_role]
            if assigned_roles:
                getattr(user, "role").set(assigned_roles)
            return _iam_json(_ok_payload(bim_request_id, uid=str(user.id)))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"账号创建失败: {exc}")


class OrgCreateServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            attrs = _extract_org_attrs(payload)
            bm = str(attrs.get("bm") or "").strip()
            full_name = str(attrs.get("fullName") or "").strip()
            pbm = str(attrs.get("pbm") or "").strip()
            if not bm:
                raise IAMProtocolError("bm 不能为空")
            if not full_name:
                raise IAMProtocolError("fullName 不能为空")
            if Dept.objects.filter(key=bm).exists():
                raise IAMProtocolError("机构编码已存在")
            parent = None
            if pbm in {"0", "root", "ROOT"}:
                parent_bm = ""
            elif pbm:
                parent_bm = pbm
            else:
                # IAM 某些环境创建一级部门时不传 pbm，默认挂到根机构下
                parent_bm = "" if bm == _IAM_DEFAULT_ROOT_ORG_BM else _IAM_DEFAULT_ROOT_ORG_BM
            if parent_bm:
                parent = _get_dept_by_code(parent_bm)
                if not parent:
                    raise IAMProtocolError("父机构不存在")
            dept = Dept(
                key=bm,
                name=full_name,
                parent=parent,
            )
            setattr(dept, "parent_bm", parent_bm or None)
            setattr(dept, "status", _rdp_enabled_from_iam_account_org_enable(attrs.get("enable")))
            dept.save()
            return _iam_json(_ok_payload(bim_request_id, uid=str(dept.id)))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"机构创建失败: {exc}")


class OrgUpdateServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            bim_org_id = _get_iam_bim_org_id(payload)
            attrs = _extract_org_attrs(payload)
            dept = None
            bm = str(attrs.get("bm") or "").strip()
            if bim_org_id:
                dept = Dept.objects.filter(id=bim_org_id).first()
            if not dept and bm:
                dept = Dept.objects.filter(key=bm).first()
            if not dept:
                raise IAMProtocolError("组织机构不存在")
            if attrs.get("fullName") is not None:
                full_name = str(attrs.get("fullName") or "").strip()
                if not full_name:
                    raise IAMProtocolError("fullName 不能为空")
                dept.name = full_name
            if attrs.get("pbm") is not None:
                pbm = str(attrs.get("pbm") or "").strip()
                parent_bm = pbm if pbm and pbm not in {"0", "root", "ROOT"} else ""
                if parent_bm:
                    parent = _get_dept_by_code(parent_bm)
                    if not parent:
                        raise IAMProtocolError("父机构不存在")
                    if parent.id == dept.id:
                        raise IAMProtocolError("父机构不能为自身")
                    dept.parent = parent
                else:
                    dept.parent = None
                setattr(dept, "parent_bm", parent_bm or None)
            if attrs.get("enable") is not None:
                dept.status = _rdp_enabled_from_iam_account_org_enable(attrs.get("enable"))
            dept.save()
            return _iam_json(_ok_payload(bim_request_id))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"机构更新失败: {exc}")


class OrgDeleteServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            bim_org_id = _get_iam_bim_org_id(payload)
            if not bim_org_id:
                raise IAMProtocolError("bimOrgId 不能为空")
            dept = Dept.objects.filter(id=bim_org_id).first()
            if not dept:
                raise IAMProtocolError("组织机构不存在")
            if Dept.objects.filter(parent_id=dept.id).exists():
                raise IAMProtocolError("存在子机构，无法删除")
            if Users.objects.filter(dept_id=dept.id).exists():
                raise IAMProtocolError("存在下属账号，无法删除")
            dept.delete()
            return _iam_json(_ok_payload(bim_request_id))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"机构删除失败: {exc}")


class QueryAllOrgIdsServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            org_id_list = list(Dept.objects.values_list("id", flat=True))
            return _iam_json(_ok_payload(bim_request_id, orgIdList=[str(oid) for oid in org_id_list]))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"批量查询机构ID失败: {exc}")


class QueryOrgByIdServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            bim_org_id = _get_iam_bim_org_id(payload)
            if not bim_org_id:
                raise IAMProtocolError("bimOrgId 不能为空")
            dept = Dept.objects.filter(id=bim_org_id).first()
            if not dept:
                raise IAMProtocolError("组织机构不存在")
            return _iam_json(_ok_payload(bim_request_id, organization=_serialize_org_for_iam(dept)))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"查询机构详情失败: {exc}")


class UserUpdateServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            bim_uid = str(payload.get("bimUid") or "").strip()
            if not bim_uid:
                raise IAMProtocolError("bimUid 不能为空")
            user = Users.objects.filter(id=bim_uid).first()
            if not user:
                raise IAMProtocolError("账号不存在")
            attrs = _extract_user_attrs(payload)
            if attrs.get("username") is not None:
                username = str(attrs.get("username") or "").strip()
                if not username:
                    raise IAMProtocolError("username 不能为空")
                conflict = Users.objects.filter(username=username).exclude(id=user.id).exists()
                if conflict:
                    raise IAMProtocolError("username 已存在")
                user.username = username
            if attrs.get("fullUsername") is not None:
                full_name = str(attrs.get("fullUsername") or "").strip()
                if not full_name:
                    raise IAMProtocolError("fullUsername 不能为空")
                user.name = full_name
            if attrs.get("emailAddress") is not None:
                user.email = str(attrs.get("emailAddress") or "").strip()
            if attrs.get("phoneNumber") is not None:
                user.mobile = str(attrs.get("phoneNumber") or "").strip()
            if attrs.get("gender") is not None:
                user.gender = normalize_gender_in(attrs.get("gender"))
            if attrs.get("bm") is not None or attrs.get("sectionBm") is not None:
                bm = str(attrs.get("bm") or "").strip()
                section_bm = str(attrs.get("sectionBm") or "").strip()
                _uv_application_log.info("[IAM UserUpdate] uid=%s bm=%s sectionBm=%s ATTRS=%s", bim_uid, bm, section_bm, json.dumps(attrs, ensure_ascii=False))
                resolved_bm = bm if bm else section_bm
                if resolved_bm:
                    dept = _get_dept_by_code(resolved_bm)
                    if not dept:
                        raise IAMProtocolError("组织机构不存在")
                    user.dept = dept
                if section_bm:
                    user.section_dept = _get_dept_by_code(section_bm)
            if attrs.get("enable") is not None:
                user.is_active = _rdp_enabled_from_iam_account_org_enable(attrs.get("enable"))
            if attrs.get("roleIds") is not None:
                role_ids_raw = str(attrs.get("roleIds") or "").strip()
                user.last_name = role_ids_raw
                assigned_roles = _resolve_iam_role_ids(role_ids_raw)
                if not assigned_roles:
                    default_role = Role.objects.filter(key=_IAM_DEFAULT_USER_ROLE_KEY).first()
                    if default_role:
                        assigned_roles = [default_role]
                if assigned_roles:
                    getattr(user, "role").set(assigned_roles)
            if attrs.get("employeeId") is not None:
                user.first_name = str(attrs.get("employeeId") or "").strip()
            user.save()
            return _iam_json(_ok_payload(bim_request_id))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"账号更新失败: {exc}")


class UserDeleteServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            bim_uid = str(payload.get("bimUid") or "").strip()
            if not bim_uid:
                raise IAMProtocolError("bimUid 不能为空")
            user = Users.objects.filter(id=bim_uid).first()
            if not user:
                raise IAMProtocolError("账号不存在")
            user.delete()
            return _iam_json(_ok_payload(bim_request_id))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"账号删除失败: {exc}")


class QueryAllUserIdsServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            user_id_list = list(Users.objects.values_list("id", flat=True))
            return _iam_json(_ok_payload(bim_request_id, userIdList=[str(uid) for uid in user_id_list]))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"批量查询账号ID失败: {exc}")


class QueryUserByIdServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            bim_uid = str(payload.get("bimUid") or "").strip()
            if not bim_uid:
                raise IAMProtocolError("bimUid 不能为空")
            user = Users.objects.filter(id=bim_uid).first()
            if not user:
                raise IAMProtocolError("账号不存在")
            return _iam_json(_ok_payload(bim_request_id, account=_serialize_user_for_iam(user)))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"查询账号详情失败: {exc}")


class RoleCreateServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            attrs = _extract_role_attrs(payload)
            role_id = str(attrs.get("roleId") or "").strip()
            role_name = str(attrs.get("roleName") or "").strip()
            if not role_id:
                raise IAMProtocolError("roleId 不能为空")
            if not role_name:
                raise IAMProtocolError("roleName 不能为空")
            if Role.objects.filter(key=role_id).exists():
                raise IAMProtocolError("角色编码已存在")
            role = Role(name=role_name, key=role_id)
            setattr(role, "status", bool(as_bool(attrs.get("enable"), True)))
            role.save()
            menus = _menus_for_resource_list(attrs.get("resourceList"))
            if menus:
                RoleMenuPermission.objects.bulk_create(
                    [RoleMenuPermission(role=role, menu=menu) for menu in menus], ignore_conflicts=True
                )
            return _iam_json(_ok_payload(bim_request_id, uid=str(role.id)))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"角色创建失败: {exc}")


class RoleUpdateServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            bim_rid = str(payload.get("bimRid") or "").strip()
            if not bim_rid:
                raise IAMProtocolError("bimRid 不能为空")
            role = Role.objects.filter(id=bim_rid).first()
            if not role:
                raise IAMProtocolError("角色不存在")
            attrs = _extract_role_attrs(payload)
            if attrs.get("roleId") is not None:
                role_id = str(attrs.get("roleId") or "").strip()
                if not role_id:
                    raise IAMProtocolError("roleId 不能为空")
                conflict = Role.objects.filter(key=role_id).exclude(id=role.id).exists()
                if conflict:
                    raise IAMProtocolError("roleId 已存在")
                role.key = role_id
            if attrs.get("roleName") is not None:
                role_name = str(attrs.get("roleName") or "").strip()
                if not role_name:
                    raise IAMProtocolError("roleName 不能为空")
                role.name = role_name
            if attrs.get("enable") is not None:
                role.status = bool(as_bool(attrs.get("enable"), role.status))
            role.save()
            if attrs.get("resourceList") is not None:
                menus = _menus_for_resource_list(attrs.get("resourceList"))
                RoleMenuPermission.objects.filter(role=role).delete()
                if menus:
                    RoleMenuPermission.objects.bulk_create(
                        [RoleMenuPermission(role=role, menu=menu) for menu in menus], ignore_conflicts=True
                    )
            return _iam_json(_ok_payload(bim_request_id))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"角色更新失败: {exc}")


class RoleDeleteServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            bim_rid = str(payload.get("bimRid") or "").strip()
            if not bim_rid:
                raise IAMProtocolError("bimRid 不能为空")
            role = Role.objects.filter(id=bim_rid).first()
            if not role:
                raise IAMProtocolError("角色不存在")
            if Users.objects.filter(role=role).exists():
                raise IAMProtocolError("角色已被账号引用，无法删除")
            RoleMenuPermission.objects.filter(role=role).delete()
            role.delete()
            return _iam_json(_ok_payload(bim_request_id))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"角色删除失败: {exc}")


class QueryAllRoleIdsServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            role_id_list = list(Role.objects.values_list("id", flat=True))
            return _iam_json(_ok_payload(bim_request_id, roleIdList=[str(rid) for rid in role_id_list]))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"批量查询角色ID失败: {exc}")


class QueryRoleByIdServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            bim_rid = str(payload.get("bimRid") or "").strip()
            if not bim_rid:
                raise IAMProtocolError("bimRid 不能为空")
            role = Role.objects.filter(id=bim_rid).first()
            if not role:
                raise IAMProtocolError("角色不存在")
            role_payload = _serialize_role_for_iam(role)
            role_payload.pop("uid", None)
            return _iam_json(_ok_payload(bim_request_id, role=role_payload))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"查询角色详情失败: {exc}")


class ResourceCreateServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            attrs = _extract_resource_attrs(payload)
            resource_type = _resolve_resource_type(attrs.get("resourceType"))
            resource_id = str(attrs.get("resourceId") or "").strip()
            resource_name = str(attrs.get("resourceName") or "").strip()
            if not resource_name:
                raise IAMProtocolError("resourceName 不能为空")
            if resource_type == "area":
                if not resource_id:
                    raise IAMProtocolError("area 类型 resourceId 不能为空")
                if Area.objects.filter(code=resource_id).exists():
                    raise IAMProtocolError("资源编码已存在")
                area = Area(
                    code=resource_id,
                    name=resource_name,
                    level=1,
                    pinyin="",
                    initials="",
                    enable=bool(as_bool(attrs.get("enable"), True)),
                )
                area.save()
                return _iam_json(_ok_payload(bim_request_id, uid=str(area.id)))
            menu = Menu(
                name=resource_name,
                web_path=resource_id or "",
                component_name=str(attrs.get("desc") or "").strip(),
                status=bool(as_bool(attrs.get("enable"), True)),
            )
            menu.save()
            return _iam_json(_ok_payload(bim_request_id, uid=str(menu.id)))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"资源创建失败: {exc}")


class ResourceUpdateServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            attrs = _extract_resource_attrs(payload)
            resource_type = _resolve_resource_type(attrs.get("resourceType"))
            bim_resource_id = str(payload.get("bimResourceId") or "").strip()
            if not bim_resource_id:
                raise IAMProtocolError("bimResourceId 不能为空")
            if resource_type == "area":
                area = Area.objects.filter(id=bim_resource_id).first()
                if not area:
                    raise IAMProtocolError("资源不存在")
                if attrs.get("resourceId") is not None:
                    resource_id = str(attrs.get("resourceId") or "").strip()
                    if not resource_id:
                        raise IAMProtocolError("resourceId 不能为空")
                    conflict = Area.objects.filter(code=resource_id).exclude(id=area.id).exists()
                    if conflict:
                        raise IAMProtocolError("resourceId 已存在")
                    area.code = resource_id
                if attrs.get("resourceName") is not None:
                    resource_name = str(attrs.get("resourceName") or "").strip()
                    if not resource_name:
                        raise IAMProtocolError("resourceName 不能为空")
                    area.name = resource_name
                if attrs.get("enable") is not None:
                    area.enable = bool(as_bool(attrs.get("enable"), area.enable))
                area.save()
                return _iam_json(_ok_payload(bim_request_id))
            menu = Menu.objects.filter(id=bim_resource_id).first()
            if not menu:
                raise IAMProtocolError("资源不存在")
            if attrs.get("resourceId") is not None:
                menu.web_path = str(attrs.get("resourceId") or "").strip()
            if attrs.get("resourceName") is not None:
                resource_name = str(attrs.get("resourceName") or "").strip()
                if not resource_name:
                    raise IAMProtocolError("resourceName 不能为空")
                menu.name = resource_name
            if attrs.get("desc") is not None:
                menu.component_name = str(attrs.get("desc") or "").strip()
            if attrs.get("enable") is not None:
                menu.status = bool(as_bool(attrs.get("enable"), menu.status))
            menu.save()
            return _iam_json(_ok_payload(bim_request_id))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"资源更新失败: {exc}")


class ResourceDeleteServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            resource_type = _resolve_resource_type(payload.get("resourceType"))
            bim_resource_id = str(payload.get("bimResourceId") or "").strip()
            if not bim_resource_id:
                raise IAMProtocolError("bimResourceId 不能为空")
            if resource_type == "area":
                area = Area.objects.filter(id=bim_resource_id).first()
                if not area:
                    raise IAMProtocolError("资源不存在")
                area.delete()
                return _iam_json(_ok_payload(bim_request_id))
            menu = Menu.objects.filter(id=bim_resource_id).first()
            if not menu:
                raise IAMProtocolError("资源不存在")
            menu.delete()
            return _iam_json(_ok_payload(bim_request_id))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"资源删除失败: {exc}")


class QueryAllResourceIdsServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            resource_type = _resolve_resource_type(payload.get("resourceType"))
            if resource_type == "area":
                resource_ids = list(Area.objects.values_list("id", flat=True))
            else:
                resource_ids = list(Menu.objects.values_list("id", flat=True))
            return _iam_json(_ok_payload(bim_request_id, resourceIdList=[str(rid) for rid in resource_ids]))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"批量查询资源ID失败: {exc}")


class QueryResourceByIdServiceView(IAMSyncBaseView):
    def post(self, request):
        payload = parse_iam_payload(request)
        try:
            validate_common_security(payload)
            bim_request_id = str(payload.get("bimRequestId") or "")
            resource_type = _resolve_resource_type(payload.get("resourceType"))
            resource_id = str(get_payload_value(payload, ["resourceId", "bimResourceId"]) or "").strip()
            if not resource_id:
                raise IAMProtocolError("resourceId 不能为空")
            if resource_type == "area":
                area = Area.objects.filter(id=resource_id).first()
                if not area:
                    raise IAMProtocolError("资源不存在")
                resource_payload = _serialize_resource_for_iam("area", area)
            else:
                menu = Menu.objects.filter(id=resource_id).first()
                if not menu:
                    raise IAMProtocolError("资源不存在")
                resource_payload = _serialize_resource_for_iam("menu", menu)
            resource_payload.pop("uid", None)
            return _iam_json(_ok_payload(bim_request_id, resource=resource_payload))
        except IAMProtocolError as exc:
            return _response_with_error(payload, str(exc))
        except Exception as exc:
            return _response_with_error(payload, f"查询资源详情失败: {exc}")


class GetIamUserInfoView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        try:
            body = getattr(request, "data", None) or {}
            token_id = (body.get("tokenId") or "").strip()
            if not token_id:
                return ErrorResponse(msg="缺少 tokenId", code=400)
            remote_ip = get_client_ip(request)
            data = get_iam_user_info_for_frontend(token_id, remote_ip)
            return DetailResponse(data=data, msg="ok")
        except ValueError as e:
            return ErrorResponse(msg=str(e), code=401)
        except RuntimeError as e:
            return ErrorResponse(msg="IAM 服务异常", code=502, data={"detail": str(e)})
        except Exception as e:
            return ErrorResponse(msg="服务器错误", code=500, data={"detail": str(e)})


class IamSsoBrowserContextView(APIView):
    """
    供登录页「IAM 统一身份认证」：浏览器 JSONP 直连 IAM getIDPToken 所需参数。
    与 IAM 文档一致（remoteIp 由后端/网关注入，与 Cookie 校验 IP 对齐）。
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        # IAM_BASE_URL 仅来自 settings（由 conf/env.py、环境变量 IAM_BASE_URL 等注入），此处不写死后备域名。
        iam_base = str(getattr(settings, "IAM_BASE_URL", None) or "").strip().rstrip("/")
        if not iam_base:
            return ErrorResponse(
                msg="未配置 IAM_BASE_URL，请在 conf/env.py 或环境变量 IAM_BASE_URL 中设置 IAM 基地址（测试/正式以部署为准）。",
                code=4000,
            )
        app_id = str(getattr(settings, "IAM_APP_ID", "") or "").strip()
        if not app_id:
            return ErrorResponse(msg="未配置 IAM_APP_ID，无法使用 IAM 统一身份认证。", code=4000)
        remote_ip = get_client_ip(request) or "127.0.0.1"
        return DetailResponse(
            data={
                "iam_base_url": iam_base,
                "app_id": app_id,
                "remote_ip": remote_ip,
            },
            msg="ok",
        )


class IamLoginExchangeView(APIView):
    """
    IAM 单点登录：用 tokenId 向 IAM 换属性后，仅按 employeeNumber（工号）与 mail（网络账号等）
    与本地 Users 对齐（不再使用 IAM loginName）；二者均返回时须指向同一用户。
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        body = getattr(request, "data", None) or {}
        token_id = (body.get("tokenId") or "").strip()
        if not token_id:
            return ErrorResponse(msg="缺少 tokenId", code=400)
        remote_ip = get_client_ip(request)
        try:
            iam_data = get_iam_user_info_for_frontend(token_id, remote_ip)
        except ValueError as e:
            return ErrorResponse(msg=str(e), code=401)
        except RuntimeError as e:
            return ErrorResponse(msg="IAM 服务异常", code=502, data={"detail": str(e)})
        except Exception as e:
            return ErrorResponse(msg="服务器错误", code=500, data={"detail": str(e)})

        attrs = iam_data.get("attributes") or {}
        user, err_msg = match_local_user_for_iam_emp_mail_attrs(attrs)
        if err_msg:
            return ErrorResponse(msg=err_msg, code=4000)
        return issue_iam_login_jwt_detail_response(request, user, iam_token_id=token_id)


class IamRestfulLoginPublicKeyView(APIView):
    """OA 登录页获取 RSA 公钥（浏览器加密 password，Network 不出现明文）。"""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        if not iam_login_rsa_enabled():
            return DetailResponse(
                data={"enabled": False, "algorithm": None, "publicKey": None},
                msg="ok",
            )
        try:
            public_key = get_login_public_key_pem()
        except Exception as e:
            return ErrorResponse(msg=f"登录加密公钥不可用：{e}", code=5000)
        return DetailResponse(
            data={
                "enabled": True,
                "algorithm": "RSA-OAEP-SHA256",
                "publicKey": public_key,
            },
            msg="ok",
        )


class IamRestfulPasswordLoginView(APIView):
    """
    竹云 Restful：在本系统登录框输入 IAM 用户名/密码，由后端调用 IDPAuthenticate 换 tokenId，
    再拉属性并按 employeeNumber+mail 匹配本地用户，签发与账号登录一致的 JWT（不经 IAM 浏览器登录页）。
    浏览器须传 RSA 密文 password + passwordEncrypted=true；服务端解密后以明文调 IAM。
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        body = getattr(request, "data", None) or {}
        username = (body.get("username") or body.get("userName") or "").strip()
        if not username:
            return ErrorResponse(msg="请输入 IAM 账号与密码", code=400)
        try:
            password = resolve_restful_login_password(body)
        except ValueError as e:
            return ErrorResponse(msg=str(e), code=400)
        try:
            validate_anonymous_login_captcha_if_enabled(body)
        except ValueError as e:
            return ErrorResponse(msg=str(e), code=400)
        remote_ip = get_client_ip(request)
        try:
            auth_data = idp_authenticate(
                username=username,
                password=password,
                remote_ip=remote_ip,
            )
        except ValueError as e:
            err_raw = str(e)
            diag = (
                _iam_idp_authenticate_diag_for_response(request, remote_ip, err_raw)
                if iam_restful_diag_enabled()
                else None
            )
            msg = _friendly_iam_idp_authenticate_error(err_raw)
            # 特殊字符密码增强提示：IAM 认证接口对部分特殊字符兼容性差
            # （官网可正常登录，REST 认证失败），给出改密码指引
            if _password_has_risky_chars(password):
                msg += (
                    "；您的密码含特殊字符，统一身份认证接口可能不支持"
                    "（官网可正常登录），建议到统一身份认证官网修改密码后重试"
                )
            return ErrorResponse(
                msg=msg,
                code=401,
                data=diag,
            )
        except RuntimeError as e:
            return ErrorResponse(msg="IAM 服务异常", code=502, data={"detail": str(e)})
        except Exception as e:
            return ErrorResponse(msg="IAM 认证异常", code=500, data={"detail": str(e)})

        token_id = str((auth_data or {}).get("tokenId") or "").strip()
        if not token_id:
            return ErrorResponse(msg="IAM 未返回 tokenId", code=502)

        try:
            iam_data = get_iam_user_info_for_frontend(token_id, remote_ip)
        except ValueError as e:
            return ErrorResponse(msg=str(e), code=401)
        except RuntimeError as e:
            return ErrorResponse(msg="IAM 服务异常", code=502, data={"detail": str(e)})
        except Exception as e:
            return ErrorResponse(msg="服务器错误", code=500, data={"detail": str(e)})

        attrs = iam_data.get("attributes") or {}
        user, err_msg = match_local_user_for_iam_emp_mail_attrs(attrs)
        if err_msg:
            return ErrorResponse(msg=err_msg, code=4000)
        return issue_iam_login_jwt_detail_response(request, user, iam_token_id=token_id)


class IamCasTicketLoginView(APIView):
    """
    CAS 登录回跳：浏览器携带 ticket 时，由后端向 IAM 做 serviceValidate，
    解析属性后与 login_exchange 相同规则匹配本地用户并签发 JWT。
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        body = getattr(request, "data", None) or {}
        ticket = (body.get("ticket") or "").strip()
        service = (body.get("service") or "").strip()
        if not ticket or not service:
            return ErrorResponse(msg="缺少 ticket 或 service", code=400)
        try:
            attrs = validate_cas_p3_service_ticket(service, ticket)
        except ValueError as e:
            return ErrorResponse(msg=str(e), code=401)
        except RuntimeError as e:
            return ErrorResponse(msg=str(e), code=502)
        except Exception as e:
            return ErrorResponse(msg="CAS 校验异常", code=500, data={"detail": str(e)})

        user, err_msg = match_local_user_for_iam_emp_mail_attrs(attrs)
        if err_msg:
            return ErrorResponse(msg=err_msg, code=4000)
        return issue_iam_login_jwt_detail_response(request, user)


class GetIDPTokenProxyView(APIView):
    """
    01 认证中心票据获取代理：
    后端代调 IAM getIDPToken，避免前端直接暴露 appId 配置。
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        try:
            remote_ip = (request.query_params.get("remoteIp") or "").strip() or get_client_ip(request)
            jsonp_callback = (request.query_params.get("jsonpCallback") or "").strip() or None
            data = get_idp_token(remote_ip=remote_ip, jsonp_callback=jsonp_callback)
            return DetailResponse(data=data, msg="ok")
        except ValueError as e:
            return ErrorResponse(msg=str(e), code=400)
        except RuntimeError as e:
            return ErrorResponse(msg="IAM 服务异常", code=502, data={"detail": str(e)})
        except Exception as e:
            return ErrorResponse(msg="服务器错误", code=500, data={"detail": str(e)})


class GetIDPUserAttributesProxyView(APIView):
    """
    01 获取用户信息代理：
    后端代调 IAM getIDPUserAttributes。
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        try:
            token_id = (request.query_params.get("tokenId") or "").strip()
            if not token_id:
                return ErrorResponse(msg="缺少 tokenId", code=400)
            remote_ip = (request.query_params.get("remoteIp") or "").strip() or get_client_ip(request)
            attribute_names = (request.query_params.get("attributeNames") or "").strip() or None
            data = get_idp_user_attributes(token_id=token_id, remote_ip=remote_ip, attribute_names=attribute_names)
            return DetailResponse(data=data, msg="ok")
        except ValueError as e:
            return ErrorResponse(msg=str(e), code=400)
        except RuntimeError as e:
            return ErrorResponse(msg="IAM 服务异常", code=502, data={"detail": str(e)})
        except Exception as e:
            return ErrorResponse(msg="服务器错误", code=500, data={"detail": str(e)})

    def post(self, request):
        try:
            body = getattr(request, "data", None) or {}
            token_id = (body.get("tokenId") or "").strip()
            if not token_id:
                return ErrorResponse(msg="缺少 tokenId", code=400)
            remote_ip = (body.get("remoteIp") or "").strip() or get_client_ip(request)
            attribute_names_value = body.get("attributeNames")
            if isinstance(attribute_names_value, list):
                attribute_names = ",".join([str(item).strip() for item in attribute_names_value if str(item).strip()])
            else:
                attribute_names = str(attribute_names_value).strip() if attribute_names_value is not None else ""
            attribute_names = attribute_names or None
            data = get_idp_user_attributes(token_id=token_id, remote_ip=remote_ip, attribute_names=attribute_names)
            return DetailResponse(data=data, msg="ok")
        except ValueError as e:
            return ErrorResponse(msg=str(e), code=400)
        except RuntimeError as e:
            return ErrorResponse(msg="IAM 服务异常", code=502, data={"detail": str(e)})
        except Exception as e:
            return ErrorResponse(msg="服务器错误", code=500, data={"detail": str(e)})


class IDPAuthenticateProxyView(APIView):
    """
    03 认证接口代理：IDPAuthenticate
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        try:
            body = getattr(request, "data", None) or {}
            username = (body.get("userName") or body.get("username") or "").strip()
            password = body.get("password")
            if not username or password is None or str(password) == "":
                return ErrorResponse(msg="缺少 userName 或 password", code=400)
            encrypted_flag = body.get("passwordEncrypted", body.get("password_encrypted"))
            if str(encrypted_flag or "").strip().lower() in {"1", "true", "yes", "on"}:
                try:
                    password = resolve_restful_login_password(body)
                except ValueError as e:
                    return ErrorResponse(msg=str(e), code=400)
            else:
                password = str(password)
            remote_ip = (body.get("remoteIp") or "").strip() or get_client_ip(request)
            authn_method = (body.get("authnMethod") or "").strip() or None
            checkcode = (body.get("checkcode") or "").strip() or None
            otp_code = (body.get("j_otpcode") or "").strip() or None
            data = idp_authenticate(
                username=username,
                password=password,
                remote_ip=remote_ip,
                authn_method=authn_method,
                checkcode=checkcode,
                otp_code=otp_code,
            )
            return DetailResponse(data=data, msg="ok")
        except ValueError as e:
            err_raw = str(e)
            diag = (
                _iam_idp_authenticate_diag_for_response(request, remote_ip, err_raw)
                if iam_restful_diag_enabled()
                else None
            )
            msg = _friendly_iam_idp_authenticate_error(err_raw)
            # 特殊字符密码增强提示：IAM 认证接口对部分特殊字符兼容性差
            # （官网可正常登录，REST 认证失败），给出改密码指引
            if _password_has_risky_chars(password):
                msg += (
                    "；您的密码含特殊字符，统一身份认证接口可能不支持"
                    "（官网可正常登录），建议到统一身份认证官网修改密码后重试"
                )
            return ErrorResponse(
                msg=msg,
                code=401,
                data=diag,
            )
        except RuntimeError as e:
            return ErrorResponse(msg="IAM 服务异常", code=502, data={"detail": str(e)})
        except Exception as e:
            return ErrorResponse(msg="服务器错误", code=500, data={"detail": str(e)})


class IsIDPTokenValidProxyView(APIView):
    """
    03 票据校验接口代理：isIDPTokenValid
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        try:
            body = getattr(request, "data", None) or {}
            token_id = (body.get("tokenId") or "").strip()
            if not token_id:
                return ErrorResponse(msg="缺少 tokenId", code=400)
            remote_ip = (body.get("remoteIp") or "").strip() or get_client_ip(request)
            data = is_idp_token_valid_detail(token_id=token_id, remote_ip=remote_ip)
            return DetailResponse(data=data, msg="ok")
        except RuntimeError as e:
            return ErrorResponse(msg="IAM 服务异常", code=502, data={"detail": str(e)})
        except Exception as e:
            return ErrorResponse(msg="服务器错误", code=500, data={"detail": str(e)})


class SendSMCheckCodeProxyView(APIView):
    """
    03 发送短信验证码接口代理：sendSMCheckCode
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        try:
            body = getattr(request, "data", None) or {}
            user_name = (body.get("userName") or body.get("username") or "").strip()
            if not user_name:
                return ErrorResponse(msg="缺少 userName", code=400)
            remote_ip = (body.get("remoteIp") or "").strip() or get_client_ip(request)
            data = send_sm_check_code(user_name=user_name, remote_ip=remote_ip)
            return DetailResponse(data=data, msg="ok")
        except RuntimeError as e:
            return ErrorResponse(msg="IAM 服务异常", code=502, data={"detail": str(e)})
        except Exception as e:
            return ErrorResponse(msg="服务器错误", code=500, data={"detail": str(e)})


class SetIDPCookieRedirectView(APIView):
    """
    03 设置票据接口：前端请求本接口后 302 到 IAM setIDPCookie。
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        token_id = (request.query_params.get("tokenId") or "").strip()
        if not token_id:
            return ErrorResponse(msg="缺少 tokenId", code=400)
        remote_ip = (request.query_params.get("remoteIp") or "").strip() or get_client_ip(request)
        jsonp_callback = (request.query_params.get("jsonpCallback") or "").strip() or "Token"
        url = build_set_idp_cookie_url(token_id=token_id, remote_ip=remote_ip, jsonp_callback=jsonp_callback)
        return redirect(url)


class GLORedirectView(APIView):
    """
    03 全局登出接口：前端请求本接口后 302 到 IAM GLO。
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        redirct_to_url = (request.query_params.get("redirctToUrl") or "").strip() or None
        redirect_to_login = (request.query_params.get("redirectToLogin") or "").strip() or "true"
        entity_id = (request.query_params.get("entityId") or "").strip() or None
        url = build_glo_url(
            redirct_to_url=redirct_to_url,
            redirect_to_login=redirect_to_login,
            entity_id=entity_id,
        )
        return redirect(url)


class SyncZombieAccountProxyView(APIView):
    """
    04 僵尸账号同步代理接口：
    接收账号列表并转发到 IAM ExtApiCustSyncZombieAccountService。
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        try:
            body = getattr(request, "data", None) or {}
            raw_accounts = body.get("accounts")
            if not isinstance(raw_accounts, list):
                return ErrorResponse(msg="accounts 必须为数组", code=400)
            accounts = [str(item).strip() for item in raw_accounts if str(item).strip()]
            if not accounts:
                return ErrorResponse(msg="accounts 不能为空", code=400)
            result = sync_zombie_account(accounts)
            # 判定规则：outer success && data.success
            outer_success = bool(result.get("success"))
            data_obj = result.get("data") if isinstance(result.get("data"), dict) else {}
            inner_success = bool(data_obj.get("success"))
            if outer_success and inner_success:
                return DetailResponse(data=result, msg="ok")
            return ErrorResponse(msg="僵尸账号同步失败", code=500, data=result)
        except RuntimeError as e:
            return ErrorResponse(msg="IAM 服务异常", code=502, data={"detail": str(e)})
        except Exception as e:
            return ErrorResponse(msg="服务器错误", code=500, data={"detail": str(e)})
