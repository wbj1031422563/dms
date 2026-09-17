# ================================================= #
#  DMS 服务器生产环境配置 —— 脱敏示例（CentOS 7.9 + Docker）
#
#  说明：本文件为 docs/server-config/env.py 的脱敏副本，仅保留配置结构，
#        所有密钥/口令已替换为占位符。真实值见服务器上的 env.py（已 .gitignore）。
# ================================================= #
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# ================================================= #
# *************** MySQL 数据库 配置 *************** #
# ================================================= #
DATABASE_ENGINE = "django.db.backends.mysql"
DATABASE_NAME = "dms"
DATABASE_HOST = "127.0.0.1"
DATABASE_PORT = 3306
DATABASE_USER = "root"
DATABASE_PASSWORD = "<YOUR_DB_PASSWORD>"

TABLE_PREFIX = "dvadmin_"

# ================================================= #
# *************** Redis 配置 ********************** #
# ================================================= #
REDIS_DB = 1
CELERY_BROKER_DB = 3
REDIS_PASSWORD = "<YOUR_REDIS_PASSWORD>"
REDIS_HOST = "127.0.0.1"
REDIS_URL = f"redis://:{REDIS_PASSWORD or ''}@{REDIS_HOST}:6379"

# ================================================= #
# *************** MinIO 文件存储 ****************** #
# ================================================= #
MINIO_HOST = "10.4.1.161"
MINIO_PORT = 9000
MINIO_ACCESS_KEY = "<YOUR_MINIO_ACCESS_KEY>"
MINIO_SECRET_KEY = "<YOUR_MINIO_SECRET_KEY>"
MINIO_BUCKET = "dms"

FILE_ENGINE = "minio"

# ================================================= #
# *************** 运行模式 ************************ #
# ================================================= #
DEBUG = True
ENABLE_LOGIN_ANALYSIS_LOG = False
LOGIN_NO_CAPTCHA_AUTH = True

ALLOWED_HOSTS = ["*"]
COLUMN_EXCLUDE_APPS = []

# ================================================= #
# *************** IAM 统一身份认证 ***************** #
# ================================================= #
def _iam_env_bool(name: str, default: bool = True) -> bool:
    val = os.environ.get(name, str(default)).strip().lower()
    return val in {"1", "true", "yes", "on"}

IAM_BASE_URL = os.environ.get("IAM_BASE_URL", "https://iamtest.weichai.com")
IAM_APP_ID = os.environ.get("IAM_APP_ID", "RDP")
IAM_APP_KEY = os.environ.get("IAM_APP_KEY", "")
IAM_ENTITY_ID = os.environ.get("IAM_ENTITY_ID", IAM_APP_ID)

IAM_IDP_PASSWORD_MODE = os.environ.get("IAM_IDP_PASSWORD_MODE", "plain")
IAM_RESTFUL_DES_PASSPHRASE = os.environ.get("IAM_RESTFUL_DES_PASSPHRASE", "<YOUR_DES_PASSPHRASE>")

IAM_LOGIN_RSA_ENABLE = _iam_env_bool("IAM_LOGIN_RSA_ENABLE", True)
IAM_LOGIN_RSA_REQUIRE_ENCRYPTED = _iam_env_bool("IAM_LOGIN_RSA_REQUIRE_ENCRYPTED", True)
IAM_LOGIN_RSA_AUTO_GENERATE = _iam_env_bool("IAM_LOGIN_RSA_AUTO_GENERATE", True)
IAM_LOGIN_RSA_PRIVATE_KEY = os.environ.get("IAM_LOGIN_RSA_PRIVATE_KEY", "")
IAM_LOGIN_RSA_PUBLIC_KEY = os.environ.get("IAM_LOGIN_RSA_PUBLIC_KEY", "")
IAM_LOGIN_RSA_PRIVATE_KEY_FILE = os.environ.get("IAM_LOGIN_RSA_PRIVATE_KEY_FILE", "")
IAM_CAS_SERVICE_VALIDATE_PATH = os.environ.get("IAM_CAS_SERVICE_VALIDATE_PATH", "/cas/p3/serviceValidate")

IAM_ZOMBIE_TOKEN = os.environ.get("IAM_ZOMBIE_TOKEN", "<SYSTEM_CODE>:<INTEGRATION_KEY>")

IAM_SYNC_REMOTE_USER = os.environ.get("IAM_SYNC_REMOTE_USER", "dms_bim_sync")
IAM_SYNC_REMOTE_PWD = os.environ.get("IAM_SYNC_REMOTE_PWD", "<YOUR_BIM_SYNC_PASSWORD>")
IAM_SYNC_SIGNATURE_VERIFY = _iam_env_bool("IAM_SYNC_SIGNATURE_VERIFY", False)
IAM_SYNC_SIGNATURE_METHOD = os.environ.get("IAM_SYNC_SIGNATURE_METHOD", "sm3")
IAM_SYNC_SIGNATURE_SECRET = os.environ.get("IAM_SYNC_SIGNATURE_SECRET", "")
IAM_DEFAULT_USER_ROLE_KEY = os.environ.get("IAM_DEFAULT_USER_ROLE_KEY", "public")
IAM_SYNC_SM4_ENABLE = _iam_env_bool("IAM_SYNC_SM4_ENABLE", True)
IAM_SYNC_SM4_KEY = os.environ.get("IAM_SYNC_SM4_KEY", "<YOUR_16CHAR_SM4_KEY>")
IAM_SYNC_PADDING_MODE = os.environ.get("IAM_SYNC_PADDING_MODE", "nopadding")
IAM_SYNC_REQUEST_PADDING_MODE = os.environ.get("IAM_SYNC_REQUEST_PADDING_MODE", "nopadding")
IAM_SYNC_RESPONSE_PADDING_MODE = os.environ.get("IAM_SYNC_RESPONSE_PADDING_MODE", "nopadding")
IAM_SYNC_RESPONSE_AS_PLAIN_CIPHERTEXT = _iam_env_bool("IAM_SYNC_RESPONSE_AS_PLAIN_CIPHERTEXT", True)
IAM_SYNC_LOG_RESPONSES = _iam_env_bool("IAM_SYNC_LOG_RESPONSES", True)
IAM_SYNC_LOG_REQUESTS = _iam_env_bool("IAM_SYNC_LOG_REQUESTS", False)
