# -*- coding: utf-8 -*-
"""OA 登录页密码传输：浏览器 RSA-OAEP 密文，服务端解密后以明文调 IAM IDPAuthenticate。"""
from __future__ import annotations

import base64
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

from Crypto.Cipher import PKCS1_OAEP
from Crypto.Hash import SHA256
from Crypto.PublicKey import RSA
from django.conf import settings

logger = logging.getLogger(__name__)

_ALGORITHM = "RSA-OAEP-SHA256"


def _truthy(value: Any) -> bool:
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def iam_login_rsa_enabled() -> bool:
    return _truthy(getattr(settings, "IAM_LOGIN_RSA_ENABLE", True))


def iam_login_rsa_require_encrypted() -> bool:
    if not iam_login_rsa_enabled():
        return False
    return _truthy(getattr(settings, "IAM_LOGIN_RSA_REQUIRE_ENCRYPTED", True))


def _normalize_pem(pem: str) -> str:
    s = (pem or "").strip()
    if "\\n" in s:
        s = s.replace("\\n", "\n")
    return s


def _conf_dir() -> Path:
    return Path(getattr(settings, "BASE_DIR", Path(__file__).resolve().parents[2])) / "conf"


def _private_key_path() -> Path:
    custom = str(getattr(settings, "IAM_LOGIN_RSA_PRIVATE_KEY_FILE", "") or "").strip()
    if custom:
        p = Path(custom)
        return p if p.is_absolute() else _conf_dir().parent / custom
    return _conf_dir() / "iam_login_rsa_private.pem"


def _public_key_path() -> Path:
    return _conf_dir() / "iam_login_rsa_public.pem"


def _generate_and_persist_key_pair() -> RSA.RsaKey:
    _conf_dir().mkdir(parents=True, exist_ok=True)
    key = RSA.generate(2048)
    priv_path = _private_key_path()
    pub_path = _public_key_path()
    priv_path.write_bytes(key.export_key("PEM"))
    pub_path.write_bytes(key.publickey().export_key("PEM"))
    logger.warning(
        "IAM login RSA key pair auto-generated at %s (set IAM_LOGIN_RSA_PRIVATE_KEY in production)",
        priv_path,
    )
    return key


@lru_cache(maxsize=1)
def _load_private_key() -> RSA.RsaKey:
    pem_inline = _normalize_pem(str(getattr(settings, "IAM_LOGIN_RSA_PRIVATE_KEY", "") or ""))
    if pem_inline:
        return RSA.import_key(pem_inline.encode("utf-8"))

    priv_path = _private_key_path()
    if priv_path.is_file():
        return RSA.import_key(priv_path.read_bytes())

    if _truthy(getattr(settings, "IAM_LOGIN_RSA_AUTO_GENERATE", True)):
        return _generate_and_persist_key_pair()

    raise RuntimeError(
        "未配置 IAM 登录 RSA 私钥：请设置 IAM_LOGIN_RSA_PRIVATE_KEY 或 "
        f"IAM_LOGIN_RSA_PRIVATE_KEY_FILE，或开启 IAM_LOGIN_RSA_AUTO_GENERATE 自动生成"
    )


def get_login_public_key_pem() -> str:
    pub_inline = _normalize_pem(str(getattr(settings, "IAM_LOGIN_RSA_PUBLIC_KEY", "") or ""))
    if pub_inline:
        return pub_inline
    pub_path = _public_key_path()
    if pub_path.is_file():
        return pub_path.read_text(encoding="utf-8").strip()
    key = _load_private_key()
    return key.publickey().export_key("PEM").decode("utf-8")


def decrypt_login_password(ciphertext_b64: str) -> str:
    raw = (ciphertext_b64 or "").strip()
    if not raw:
        raise ValueError("密码密文为空")
    try:
        cipher_bytes = base64.b64decode(raw, validate=True)
    except Exception as exc:
        raise ValueError("密码密文格式无效") from exc
    key = _load_private_key()
    cipher = PKCS1_OAEP.new(key, hashAlgo=SHA256)
    try:
        plain = cipher.decrypt(cipher_bytes)
    except ValueError as exc:
        raise ValueError("密码解密失败，请刷新页面后重试") from exc
    try:
        return plain.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("密码解密结果无效") from exc


def resolve_restful_login_password(body: Mapping[str, Any]) -> str:
    password = body.get("password")
    if password is None or str(password).strip() == "":
        raise ValueError("请输入 IAM 账号与密码")

    encrypted_flag = body.get("passwordEncrypted", body.get("password_encrypted"))
    if _truthy(encrypted_flag):
        if not iam_login_rsa_enabled():
            raise ValueError("服务端未启用登录密码加密")
        return decrypt_login_password(str(password))

    if iam_login_rsa_require_encrypted():
        raise ValueError("密码须加密传输，请使用最新登录页")

    return str(password)
