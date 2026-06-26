# IAM 接口 Postman 测试指南

> 服务器：10.4.1.161（IAM 专用端口 7001，也支持 80 端口）
> SM4 密钥：K7M2XQ9FVT3BGL6R
> 同步账号：dms_bim_sync / Dms#Bim@Sync!2026#Kx9

---

## 方式一：明文测试（推荐先用这个验证连通性）

先在服务器上临时关闭 SM4 加密：

```bash
# SSH 到服务器，修改 env.py
cd /opt/dms/backend/conf
# 将 IAM_SYNC_SM4_ENABLE 临时改为 False
```

改完后重启后端：

```bash
systemctl restart dms-backend
```

测试完记得改回来。

### 通用 Header

```
Content-Type: application/json
```

### 通用 Body 字段（所有接口都需要）

| 字段 | 值 | 说明 |
|------|-----|------|
| `bimRemoteUser` | `dms_bim_sync` | 同步账号 |
| `bimRemotePwd` | `Dms#Bim@Sync!2026#Kx9` | 同步密码 |
| `bimRequestId` | `test-001`（每次自增） | 请求唯一ID |
| `signature` | `""` | 签名（当前关闭验证） |

---

### 1. SchemaService — 对象属性字段查询

**POST** `http://10.4.1.161:7001/api/iam/SchemaService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-schema-001",
    "signature": ""
}
```

**预期响应：**
```json
{
    "bimRequestId": "test-schema-001",
    "resultCode": "0",
    "message": "success",
    "account": [...],
    "organization": [...],
    "role": [...]
}
```

---

### 2. UserCreateService — 创建账号

**POST** `http://10.4.1.161:7001/api/iam/UserCreateService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-usercreate-001",
    "signature": "",
    "username": "testuser01",
    "fullUsername": "测试用户01",
    "bm": "11000001",
    "emailAddress": "test01@weichai.com",
    "phoneNumber": "13800138000",
    "gender": "男",
    "roleIds": "public",
    "enable": true
}
```

**预期响应：**
```json
{
    "bimRequestId": "test-usercreate-001",
    "resultCode": "0",
    "message": "success",
    "uid": "123"
}
```

---

### 3. UserUpdateService — 修改账号

**POST** `http://10.4.1.161:7001/api/iam/UserUpdateService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-userupdate-001",
    "signature": "",
    "bimUid": "123",
    "fullUsername": "测试用户01-改",
    "enable": false
}
```

> `bimUid` 是创建时返回的 `uid`，即 DMS 的用户 ID

---

### 4. UserDeleteService — 删除账号

**POST** `http://10.4.1.161:7001/api/iam/UserDeleteService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-userdelete-001",
    "signature": "",
    "bimUid": "123"
}
```

---

### 5. QueryAllUserIdsService — 批量查询账号ID

**POST** `http://10.4.1.161:7001/api/iam/QueryAllUserIdsService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-queryallusers-001",
    "signature": ""
}
```

**预期响应：**
```json
{
    "bimRequestId": "test-queryallusers-001",
    "resultCode": "0",
    "message": "success",
    "userIdList": ["1", "2", "3", ...]
}
```

---

### 6. QueryUserByIdService — 按ID查询账号详情

**POST** `http://10.4.1.161:7001/api/iam/QueryUserByIdService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-queryuser-001",
    "signature": "",
    "bimUid": "123"
}
```

---

### 7. OrgCreateService — 创建组织机构

**POST** `http://10.4.1.161:7001/api/iam/OrgCreateService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-orgcreate-001",
    "signature": "",
    "bm": "DEPT-TEST-01",
    "fullName": "测试部门01",
    "pbm": "11000001",
    "enable": true
}
```

---

### 8. OrgUpdateService — 修改组织机构

**POST** `http://10.4.1.161:7001/api/iam/OrgUpdateService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-orgupdate-001",
    "signature": "",
    "bimOrgId": "5",
    "fullName": "测试部门01-改",
    "enable": false
}
```

---

### 9. OrgDeleteService — 删除组织机构

**POST** `http://10.4.1.161:7001/api/iam/OrgDeleteService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-orgdelete-001",
    "signature": "",
    "bimOrgId": "5"
}
```

---

### 10. QueryAllOrgIdsService — 批量查询组织机构ID

**POST** `http://10.4.1.161:7001/api/iam/QueryAllOrgIdsService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-queryallorgs-001",
    "signature": ""
}
```

---

### 11. QueryOrgByIdService — 按ID查询组织机构详情

**POST** `http://10.4.1.161:7001/api/iam/QueryOrgByIdService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-queryorg-001",
    "signature": "",
    "bimOrgId": "5"
}
```

---

### 12. RoleCreateService — 创建角色

**POST** `http://10.4.1.161:7001/api/iam/RoleCreateService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-rolecreate-001",
    "signature": "",
    "roleId": "TEST_ROLE_01",
    "roleName": "测试角色01",
    "enable": true
}
```

---

### 13. RoleUpdateService — 修改角色

**POST** `http://10.4.1.161:7001/api/iam/RoleUpdateService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-roleupdate-001",
    "signature": "",
    "bimRid": "7",
    "roleName": "测试角色01-改"
}
```

---

### 14. RoleDeleteService — 删除角色

**POST** `http://10.4.1.161:7001/api/iam/RoleDeleteService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-roledelete-001",
    "signature": "",
    "bimRid": "7"
}
```

---

### 15. QueryAllRoleIdsService — 批量查询角色ID

**POST** `http://10.4.1.161:7001/api/iam/QueryAllRoleIdsService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-queryallroles-001",
    "signature": ""
}
```

---

### 16. QueryRoleByIdService — 按ID查询角色详情

**POST** `http://10.4.1.161:7001/api/iam/QueryRoleByIdService`

```json
{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-queryrole-001",
    "signature": "",
    "bimRid": "7"
}
```

---

### 17-21. Resource 资源接口（结构同理）

| 接口 | URL | 关键字段 |
|------|-----|---------|
| ResourceCreateService | `/api/iam/ResourceCreateService` | `resourceId`, `resourceName`, `resourceType`, `parentResourceId` |
| ResourceUpdateService | `/api/iam/ResourceUpdateService` | `bimRid` + 同上方 |
| ResourceDeleteService | `/api/iam/ResourceDeleteService` | `bimRid` |
| QueryAllResourceIdsService | `/api/iam/QueryAllResourceIdsService` | — |
| QueryResourceByIdService | `/api/iam/QueryResourceByIdService` | `bimRid` |

---

## 方式二：SM4 密文测试（真实联调场景）

当 `IAM_SYNC_SM4_ENABLE=True` 时，所有业务字段必须放在 SM4 密文中。

### 加密原理

```
请求：业务字段 JSON → SM4 ECB 加密 → Base64 编码 → 放入 "data" 字段
响应：提取 "data" 字段 → Base64 解码 → SM4 ECB 解密 → 得到明文 JSON
```

### 使用服务器辅助脚本

SSH 到服务器后：

```bash
python3 /opt/iam-postman-helper.py
```

如果没有这个脚本，在服务器上创建：

```bash
cat > /opt/iam-postman-helper.py << 'PYEOF'
"""IAM Postman 辅助：生成加密请求体 & 解密响应体"""
import json, base64, sys

SM4_KEY = "K7M2XQ9FVT3BGL6R"

def sm4_encrypt(plain_text: str) -> str:
    from gmssl.sm4 import CryptSM4, SM4_ENCRYPT
    data = plain_text.encode("utf-8")
    # nopadding: 补 \x00 到 16 的倍数
    rem = len(data) % 16
    if rem:
        data += b"\x00" * (16 - rem)
    crypt = CryptSM4()
    crypt.set_key(SM4_KEY.encode("utf-8"), SM4_ENCRYPT)
    encrypted = crypt.crypt_ecb(data)
    return base64.b64encode(encrypted).decode("utf-8")

def sm4_decrypt(cipher_text: str) -> str:
    from gmssl.sm4 import CryptSM4, SM4_DECRYPT
    encrypted = base64.b64decode(cipher_text)
    crypt = CryptSM4()
    crypt.set_key(SM4_KEY.encode("utf-8"), SM4_DECRYPT)
    decrypted = crypt.crypt_ecb(encrypted)
    return decrypted.rstrip(b"\x00").decode("utf-8")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法:")
        print("  python3 iam-postman-helper.py enc '{"username":"test","fullUsername":"测试"}'")
        print("  python3 iam-postman-helper.py dec '<base64密文>'")
        sys.exit(0)

    action = sys.argv[1]
    if action == "enc":
        plain = sys.argv[2] if len(sys.argv) > 2 else "{}"
        encrypted = sm4_encrypt(plain)
        body = {
            "bimRemoteUser": "dms_bim_sync",
            "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
            "bimRequestId": "test-" + ("".join(str(ord(c) % 10) for c in plain[:6]) or "001"),
            "signature": "",
            "data": encrypted,
        }
        print("=== 复制以下 JSON 到 Postman Body (raw JSON) ===")
        print(json.dumps(body, indent=2, ensure_ascii=False))
        print()
        print("=== 仅密文（用于 text/plain 模式）===")
        print(encrypted)

    elif action == "dec":
        cipher = sys.argv[2]
        plain = sm4_decrypt(cipher)
        print("=== 解密结果 ===")
        print(json.dumps(json.loads(plain), indent=2, ensure_ascii=False))
PYEOF
```

### 加密请求示例

**Step 1**: 在服务器上生成加密请求体

```bash
# SchemaService（空业务体）
python3 /opt/iam-postman-helper.py enc '{}'

# UserCreateService
python3 /opt/iam-postman-helper.py enc '{"username":"testuser01","fullUsername":"测试用户01","bm":"11000001","emailAddress":"test01@weichai.com","phoneNumber":"13800138000","gender":"男","roleIds":"public","enable":true}'

# OrgCreateService
python3 /opt/iam-postman-helper.py enc '{"bm":"DEPT-TEST-02","fullName":"测试部门02","pbm":"11000001","enable":true}'
```

**Step 2**: 复制输出的 JSON 到 Postman

```
POST http://10.4.1.161:7001/api/iam/SchemaService
Content-Type: application/json

{
    "bimRemoteUser": "dms_bim_sync",
    "bimRemotePwd": "Dms#Bim@Sync!2026#Kx9",
    "bimRequestId": "test-001",
    "signature": "",
    "data": "<生成的 base64 密文>"
}
```

**Step 3**: 收到响应后解密

响应示例：
```json
{
    "data": "<base64 密文>"
}
```

在服务器上解密：
```bash
python3 /opt/iam-postman-helper.py dec '<复制密文>'
```

---

## Postman 环境变量（可选）

在 Postman 中创建环境，方便切换：

| 变量名 | 值 |
|--------|-----|
| `base_url` | `http://10.4.1.161:7001` |
| `sync_user` | `dms_bim_sync` |
| `sync_pwd` | `Dms#Bim@Sync!2026#Kx9` |

然后在 Body 中使用 `{{base_url}}` 等变量即可。

---

## Postman Pre-request Script（高级）

如果不想每次手动跑服务器脚本，可以在 Postman 的 Pre-request Script 中写加密逻辑，
但 Postman 原生不支持 SM4。变通方案：

1. 在本地 Windows 安装 `gmssl`：`pip install gmssl`
2. 写一个本地 Flask/FastAPI 小服务提供加密接口
3. Postman Pre-request 调用 `http://127.0.0.1:9999/encrypt` 获取密文后自动填充

---

## 错误排查

| 错误现象 | 可能原因 |
|---------|---------|
| `bimRemoteUser 校验失败` | 账号名不匹配 |
| `bimRemotePwd 校验失败` | 密码不匹配 |
| `SM4 解密失败：密文 base64 非法` | 密文不是合法 base64 |
| `SM4 解密后不是合法 JSON` | 密钥不匹配 |
| `组织机构不存在` | bm 对应的部门在 DMS 中不存在 |
| `账号已存在` | username 重复 |
| `不支持的媒体类型` | Content-Type 不是 application/json 或 text/plain |
