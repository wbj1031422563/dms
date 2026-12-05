import json
import os
from urllib.parse import quote

from application.settings import BASE_DIR

# ================================================= #
# *************** mysql数据库 配置  *************** #
# ================================================= #
# 本地库初始化：在项目根目录执行 PowerShell
#   .\scripts\restore_local_mysql.ps1
# 会创建库 dms 并导入根目录 dms.sql（需本机已安装 MySQL 且 mysql 在 PATH 中）。
# 数据库 ENGINE ，默认演示使用 sqlite3 数据库，正式环境建议使用 mysql 数据库
# sqlite3 设置
# DATABASE_ENGINE = "django.db.backends.sqlite3"
# DATABASE_NAME = os.path.join(BASE_DIR, "db.sqlite3")

# 使用mysql时，改为此配置
DATABASE_ENGINE = "django.db.backends.mysql"
DATABASE_NAME = os.environ.get("DMS_DATABASE_NAME", "dms") # mysql 时使用

# 数据库地址 改为自己数据库地址
DATABASE_HOST = os.environ.get("DMS_DATABASE_HOST", "127.0.0.1")
# # 数据库端口
DATABASE_PORT = int(os.environ.get("DMS_DATABASE_PORT", "3306"))
# # 数据库用户名
DATABASE_USER = os.environ.get("DMS_DATABASE_USER", "root")
# # 数据库密码
DATABASE_PASSWORD = os.environ.get("DMS_DATABASE_PASSWORD", "")

# 表前缀
TABLE_PREFIX = "dvadmin_"
# ================================================= #
# ******** redis配置，无redis 可不进行配置  ******** #
# ================================================= #
REDIS_DB = int(os.environ.get("DMS_REDIS_DB", "1"))
CELERY_BROKER_DB = int(os.environ.get("DMS_CELERY_BROKER_DB", "3"))
REDIS_PASSWORD = os.environ.get("DMS_REDIS_PASSWORD", os.environ.get("REDIS_PASSWORD", ""))
REDIS_HOST = os.environ.get("DMS_REDIS_HOST", "127.0.0.1")
REDIS_URL = os.environ.get("DMS_REDIS_URL", "") or (
    f'redis://:{quote(REDIS_PASSWORD, safe="")}@{REDIS_HOST}:6379' if REDIS_PASSWORD else f'redis://{REDIS_HOST}:6379'
)
# ================================================= #
# ****************** 功能 启停  ******************* #
# ================================================= #
DEBUG = True
# 启动登录详细概略获取(通过调用api获取ip详细地址。如果是内网，关闭即可)
ENABLE_LOGIN_ANALYSIS_LOG = True
# 登录接口 /api/token/ 是否需要验证码认证，用于测试，正式环境建议取消
LOGIN_NO_CAPTCHA_AUTH = True

# ================================================= #
# ****************** 本地 Ollama ****************** #
# ================================================= #
# 仅用于 Agent 规划/工具调用提议；MCP 与业务写入仍由 DMS Runtime 授权执行。
# 本地默认使用 qwen3.5:4b；bge-m3 继续用于 embedding。所有模型均可通过环境变量覆盖。
OLLAMA_ENABLED = True
OLLAMA_BASE_URL = os.environ.get("DMS_OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_CHAT_MODEL = os.environ.get("DMS_OLLAMA_CHAT_MODEL", "qwen3.5:4b")
OLLAMA_PLANNER_MODEL = os.environ.get("DMS_OLLAMA_PLANNER_MODEL", "qwen3.5:4b")
OLLAMA_EMBEDDING_MODEL = os.environ.get("DMS_OLLAMA_EMBEDDING_MODEL", "bge-m3:latest")
OLLAMA_TIMEOUT_SECONDS = float(os.environ.get("DMS_OLLAMA_TIMEOUT_SECONDS", "30"))
OLLAMA_NUM_CTX = int(os.environ.get("DMS_OLLAMA_NUM_CTX", "40960"))

# Agent 意图识别与规划 Provider。支持 ollama 和 openai_compatible（vLLM、LM Studio、Azure/OpenAI 兼容网关等）。
AGENT_PLANNER_ENABLED = os.environ.get("DMS_AGENT_PLANNER_ENABLED", "true").lower() in {"1", "true", "yes", "on"}
AGENT_PLANNER_MODE = os.environ.get("DMS_AGENT_PLANNER_MODE", "hybrid")
AGENT_PLANNER_PROVIDER = os.environ.get("DMS_AGENT_PLANNER_PROVIDER", "ollama")
AGENT_PLANNER_MODEL = os.environ.get("DMS_AGENT_PLANNER_MODEL", "")
AGENT_PLANNER_FALLBACK_MODEL = os.environ.get("DMS_AGENT_PLANNER_FALLBACK_MODEL", "qwen3.5:4b")
AGENT_PLANNER_BASE_URL = os.environ.get("DMS_AGENT_PLANNER_BASE_URL", "")
AGENT_PLANNER_API_KEY = os.environ.get("DMS_AGENT_PLANNER_API_KEY", "")
AGENT_PLANNER_TIMEOUT_SECONDS = float(os.environ.get("DMS_AGENT_PLANNER_TIMEOUT_SECONDS", "30"))
AGENT_RESPONSE_SYNTHESIS_ENABLED = os.environ.get("DMS_AGENT_RESPONSE_SYNTHESIS_ENABLED", "true").lower() in {"1", "true", "yes", "on"}
AGENT_RUNTIME_CLEANUP_INTERVAL_SECONDS = float(os.environ.get("DMS_AGENT_RUNTIME_CLEANUP_INTERVAL_SECONDS", "60"))

# ProcessAction REST 出站目标必须显式加入白名单，模型不能动态拼接目标地址。
AGENT_ACTION_REST_ALLOWED_HOSTS = tuple(item.strip().lower() for item in os.environ.get("DMS_AGENT_ACTION_REST_ALLOWED_HOSTS", "").split(",") if item.strip())

# 已审核子系统只读 API 的服务端出站边界；凭证只通过部署环境注入。
SUBSYSTEM_API_TIMEOUT_SECONDS = float(os.environ.get("DMS_SUBSYSTEM_API_TIMEOUT_SECONDS", "15"))
SUBSYSTEM_API_ALLOWED_HOSTS = tuple(item.strip().lower() for item in os.environ.get("DMS_SUBSYSTEM_API_ALLOWED_HOSTS", "").split(",") if item.strip())
SUBSYSTEM_API_REQUIRE_HTTPS = os.environ.get("DMS_SUBSYSTEM_API_REQUIRE_HTTPS", "false").lower() in {"1", "true", "yes", "on"}
try:
    SUBSYSTEM_API_TOKENS = json.loads(os.environ.get("DMS_SUBSYSTEM_API_TOKENS", "{}"))
except json.JSONDecodeError:
    SUBSYSTEM_API_TOKENS = {}

# Streamable HTTP MCP client. Secrets are injected by deployment environment only.
MCP_CLIENT_TIMEOUT_SECONDS = float(os.environ.get("DMS_MCP_CLIENT_TIMEOUT_SECONDS", "20"))
MCP_INVOCATION_STALE_SECONDS = int(os.environ.get("DMS_MCP_INVOCATION_STALE_SECONDS", "900"))
AGENT_RUNTIME_STALE_SECONDS = int(os.environ.get("DMS_AGENT_RUNTIME_STALE_SECONDS", str(MCP_INVOCATION_STALE_SECONDS)))
MCP_CLIENT_REQUIRE_HTTPS = os.environ.get("DMS_MCP_CLIENT_REQUIRE_HTTPS", "false").lower() in {"1", "true", "yes", "on"}
MCP_CLIENT_ALLOWED_HOSTS = tuple(item.strip().lower() for item in os.environ.get("DMS_MCP_CLIENT_ALLOWED_HOSTS", "").split(",") if item.strip())
MCP_CLIENT_ORIGIN = os.environ.get("DMS_MCP_CLIENT_ORIGIN", "")
MCP_AUDIT_FAIL_CLOSED = os.environ.get("DMS_MCP_AUDIT_FAIL_CLOSED", "true").lower() in {"1", "true", "yes", "on"}
try:
    MCP_SERVER_TOKENS = json.loads(os.environ.get("DMS_MCP_SERVER_TOKENS", "{}"))
except json.JSONDecodeError:
    MCP_SERVER_TOKENS = {}
# Optional redacted Git-tracked control-plane snapshot used by the Agent Center.
# Leave empty to auto-discover docs/database/dms-control-plane-inventory-*.json
# in local development; production should mount an explicit safe snapshot.
CONTROL_PLANE_MANIFEST_PATH = os.environ.get("DMS_CONTROL_PLANE_MANIFEST_PATH", "")
AGENT_OPENAI_COMPATIBLE_BASE_URL = os.environ.get("DMS_AGENT_OPENAI_COMPATIBLE_BASE_URL", "http://127.0.0.1:8001/v1")
AGENT_OPENAI_COMPATIBLE_MODEL = os.environ.get("DMS_AGENT_OPENAI_COMPATIBLE_MODEL", "")
AGENT_OPENAI_COMPATIBLE_API_KEY = os.environ.get("DMS_AGENT_OPENAI_COMPATIBLE_API_KEY", "")
# strict：所有非只读动作需要确认；assisted：低风险动作可自动进入；
# autonomous：已发布且已授权动作可自动继续，仍受 Schema、幂等和审计约束。
AGENT_EXECUTION_MODE = os.environ.get("DMS_AGENT_EXECUTION_MODE", "strict")
# 仅允许登记为低风险的流程入口自动进入填报态；不会自动创建草稿、提交或审批。
AGENT_LOW_RISK_AUTO_EXECUTE = os.environ.get("DMS_AGENT_LOW_RISK_AUTO_EXECUTE", "true").lower() in {"1", "true", "yes", "on"}
# 统一认证到 DMS JWT 会话的门面，默认关闭；开启前先完成本地身份映射验收
# UNIFIED_AUTH_SESSION_ENABLED = False
# ================================================= #
# ****************** 图库 / ffmpeg  **************** #
# ================================================= #
# 视频封面与抽帧需要 ffmpeg；留空则使用系统 PATH
# GALLERY_FFMPEG_PATH = r"C:\envs\ffmpeg-7.1-full_build\ffmpeg-7.1-full_build\bin\ffmpeg.exe"
# GALLERY_FFPROBE_PATH = r"C:\envs\ffmpeg-7.1-full_build\ffmpeg-7.1-full_build\bin\ffprobe.exe"

# ================================================= #
# **************** 文件存储 / 设备切换 ************* #
# ================================================= #
# local：文件写入 backend/media；minio：文件写入对象存储。
# 切换设备时优先修改这些环境变量，不要修改业务代码或 MCP 工具。
FILE_ENGINE = os.environ.get("DMS_FILE_ENGINE", "local")
MINIO_HOST = os.environ.get("DMS_MINIO_HOST", "127.0.0.1")
MINIO_PORT = int(os.environ.get("DMS_MINIO_PORT", "9000"))
MINIO_ACCESS_KEY = os.environ.get("DMS_MINIO_ACCESS_KEY", "replace-with-minio-access-key")
MINIO_SECRET_KEY = os.environ.get("DMS_MINIO_SECRET_KEY", "replace-with-minio-secret-key")
MINIO_BUCKET = os.environ.get("DMS_MINIO_BUCKET", "dms")
MINIO_SECURE = os.environ.get("DMS_MINIO_SECURE", "false").lower() in {"1", "true", "yes", "on"}
MINIO_PATH = os.environ.get("DMS_MINIO_PATH", "media/")

# ================================================= #
# ****************** 其他 配置  ******************* #
# ================================================= #

# 内部多系统 SSO（DMS 全局票据中心；生产值只放服务器 env.py / 环境变量）
# 同服务器快速接入可以先复用一份共享密钥；生产建议为每个 target 配置独立 secret。
# INTERNAL_SSO_SHARED_SECRET = ""
# INTERNAL_SSO_REQUIRE_TARGET_SECRET = False
# INTERNAL_SSO_TARGETS = {
#     # "sys_x": {
#     #     "landing": "https://system-x.example/sso-ticket",
#     #     "introspect": "https://system-x.example/api/sso-ticket/introspect/",
#     #     "secret": "<target-specific-secret>",
#     # },
# }

# 本地没有 Redis 时可临时使用内存缓存（仅页面/登录测试，生产和真实 SSO 联调不要打开）
# PowerShell: $env:DMS_LOCAL_NO_REDIS = "1"

# Agent Runtime 后台任务发布失败时快速回退到同步执行，避免 HTTP 请求等待 Redis 重试。
# 生产环境如需更长连接等待，可按部署网络情况调整；通常不要打开 task publish retry。
CELERY_BROKER_CONNECTION_TIMEOUT = float(os.environ.get("DMS_CELERY_BROKER_CONNECTION_TIMEOUT", "3"))
CELERY_BROKER_CONNECTION_MAX_RETRIES = int(os.environ.get("DMS_CELERY_BROKER_CONNECTION_MAX_RETRIES", "1"))
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = os.environ.get("DMS_CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP", "false")
CELERY_TASK_PUBLISH_RETRY = os.environ.get("DMS_CELERY_TASK_PUBLISH_RETRY", "false")
CELERY_TASK_PUBLISH_MAX_RETRIES = int(os.environ.get("DMS_CELERY_TASK_PUBLISH_MAX_RETRIES", "0"))

ALLOWED_HOSTS = ["*"]
# 列权限中排除App应用
COLUMN_EXCLUDE_APPS = []
