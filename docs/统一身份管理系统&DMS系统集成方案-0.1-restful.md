潍柴动力股份有限公司
统一身份管理系统&DMS系统集成方案

编 制： ____________
生成日期： 2025-06-22
定稿日期： ____________
定稿版本： 0.1

1 文档控制
1.1 修改记录

编制日期    编制人    版本    编制内容
2025-06-22  _______   0.1    新建文档，DMS系统对接IAM

目 录
1 文档控制
1.1 修改记录
2 集成方案概述
2.1 数据同步
2.1.1 业务场景
2.1.2 接口清单
2.2 统一认证
2.2.1 业务场景
2.2.2 接口清单
3 附件一：IAM环境信息
3.1 测试环境
3.2 正式环境


2 集成方案概述

系统名称：数据管理系统（DMS）
系统代码：DMS

应用单点登录和上线问题须知(单点登录统一拦截地址为系统登录页面，其他地址作为逃生通道)

系统用户范围是 ☑ 内网员工 ☐ 内部员工+外部用户。

系统是 ☑ 内网应用 ☐ 外网应用，使用 ☐ OAUTH ☑ RESTFUL认证集成。

2.1 数据同步

统一身份管理系统（IAM）与数据管理系统（DMS）集成数据同步功能，DMS按照集成规范进行接口开发，提供给统一身份的系统名称建议跟U潍系统备案的保持一致。

系统返回guid要求必须是唯一标识，不能是账号名、组织代码等可变的信息。 ✅ 已满足：DMS返回数据库主键id作为uid。

系统接口地址不要写IP要写域名地址。 ⚠️ 待确认：DMS域名（当前服务器 10.4.1.161）

系统应用提供的接口返回的错误信息要尽可能清晰明确，如手机号不能为空，如组织机构不存在等。 ✅ 已满足：所有接口均返回中文错误描述。

请系统提前自测签名验证。 ✅ 已完成：SM4加密/SM3签名自测通过（当前签名验证已关闭，待IAM侧联调时开启）。

2.1.1 业务场景

与统一身份集成后，统一身份接管应用系统的账号管理、权限管理，不允许在系统中进行账号管理（新增、修改、启用、禁用等）。

2.1.1.1 组织机构

1.IAM首次回收DMS系统的组织
2.推送全部组织机构至DMS系统的机构管理下。
3.IAM定期回收DMS系统组织机构
4.IAM实时增量推送组织机构至DMS系统
5.涉及机构属性如下：

IAM字段名称  IAM字段代码  DMS系统字段名称  DMS系统字段代码  必须  多选  说明
机构编码     code         机构编码         bm               Y    N
父机构编码   parentCode   父机构编码       pbm              Y    N
机构全名     fullname     机构全名         fullName         Y    N
禁用         isDisabled   是否启用         enable           N    N    true=启用；false=禁用

2.1.1.2 角色

1.IAM定期回收DMS系统角色
2.涉及角色属性如下：

IAM字段名称  IAM字段代码  DMS系统字段名称  DMS系统字段代码  必须  多选  说明
角色ID       code         角色ID           id               Y    N
角色名称     name         角色名称         name             N    N

2.1.1.3 账号

1.IAM首次推送范围内用户账号至DMS系统
2.IAM定期回收DMS系统账号（仅作审计使用）
3.IAM按需增量推送用户账号至DMS系统，账号包含组织机构关系、角色信息及其他基础属性
4.涉及账号属性如下：

IAM字段名称  IAM字段代码  DMS系统字段名称  DMS系统字段代码  必须  多值  说明
用户名       username     用户登录名       username         Y    N
姓名         fullname     用户全名         fullUsername     Y    N
邮箱         email        邮箱地址         emailAddress     N    N
手机号       mobile       手机号           phoneNumber      N    N
性别         gender       性别             gender           N    N    传男、女
所属机构     code         所属机构编码     bm               Y    N
角色         roleIds      用户角色ID       roleIds          Y    Y    一般用户
禁用         isDisabled   是否启用         enable           N    N    true=启用；false=禁用

2.1.2 接口清单

涉及的接口有（接口地址中域名待确认后替换）：

接口名                   描述                          接口地址                                              不集成原因
SchemaService            对象属性字段查询               http://{DMS域名}/api/iam/SchemaService
UserCreateService        账号创建                       http://{DMS域名}/api/iam/UserCreateService
UserUpdateService        账号修改                       http://{DMS域名}/api/iam/UserUpdateService
UserDeleteService        账号删除                       http://{DMS域名}/api/iam/UserDeleteService
QueryAllUserIdsService   批量查询账号ID                  http://{DMS域名}/api/iam/QueryAllUserIdsService
QueryUserByIdService     根据账号ID查询账号详细内容      http://{DMS域名}/api/iam/QueryUserByIdService
OrgCreateService         组织机构创建                    http://{DMS域名}/api/iam/OrgCreateService
OrgUpdateService         组织机构修改                    http://{DMS域名}/api/iam/OrgUpdateService
OrgDeleteService         组织机构删除                    http://{DMS域名}/api/iam/OrgDeleteService
QueryAllOrgIdsService    批量查询组织机构ID              http://{DMS域名}/api/iam/QueryAllOrgIdsService
QueryOrgByIdService      根据组织机构ID查询详细内容      http://{DMS域名}/api/iam/QueryOrgByIdService
RoleCreateService        角色创建                        http://{DMS域名}/api/iam/RoleCreateService
RoleUpdateService        角色修改                        http://{DMS域名}/api/iam/RoleUpdateService
RoleDeleteService        角色删除                        http://{DMS域名}/api/iam/RoleDeleteService
QueryAllRoleIdsService   批量查询角色ID                  http://{DMS域名}/api/iam/QueryAllRoleIdsService
QueryRoleByIdService     根据角色ID查询角色详细内容      http://{DMS域名}/api/iam/QueryRoleByIdService
ResourceCreateService    资源创建                        http://{DMS域名}/api/iam/ResourceCreateService
ResourceUpdateService    资源修改                        http://{DMS域名}/api/iam/ResourceUpdateService
ResourceDeleteService    资源删除                        http://{DMS域名}/api/iam/ResourceDeleteService
QueryAllResourceIdsService 批量查询资源ID                 http://{DMS域名}/api/iam/QueryAllResourceIdsService
QueryResourceByIdService 根据资源ID查询资源详细内容      http://{DMS域名}/api/iam/QueryResourceByIdService

同步账号：dms_bim_sync
同步密码：Dms#Bim@Sync!2026#Kx9
SM4加密密钥：K7M2XQ9FVT3BGL6R
SM4加密模式：ECB / nopadding / Base64编码
签名算法：SM3（签名验证待IAM联调时开启，当前 IAM_SYNC_SIGNATURE_VERIFY=False）

备注：
- 全部21个BIM接口均已实现并自测通过（HTTP 200）。
- 接口已支持 text/plain Content-Type（兼容Java客户端）。
- 接口支持高并发，无最高并发量限制。
- 响应体中的 uid 均为DMS数据库主键（唯一且不可变）。

2.2 统一认证

2.2.1 业务场景

统一身份管理系统（IAM）与DMS系统集成统一认证功能，DMS系统按照Restful协议集成规范进行接口开发。

2.2.1.1 登录登出

1.DMS系统应用在系统登录页面进行登录，后端指向IAM，执行restful协议认证通过后进入系统首页。
2.DMS系统登出页面跳转系统的登出页面。
3.DMS系统的单点地址: http://{DMS域名}/login（应用系统提供）

应用单点登录和上线问题须知(单点登录统一拦截地址为系统登录页面，其他地址作为逃生通道)

认证集成方式：
- DMS为内网应用，只有内部员工：使用RESTFUL认证，登录地址作为单点地址。其他地址作为逃生地址。

2.2.2 接口清单

涉及的接口有（以下为IAM侧接口，由IAM提供）：

接口名              描述                  接口地址
authenticate        认证接口               https://iamtest.weichai.com/idp/restful/IDPAuthenticate
isTokenValid        验证票据接口            https://iamtest.weichai.com/idp/restful/isIDPTokenValid
GetUserAttributes   获取用户信息接口         https://iamtest.weichai.com/idp/restful/getIDPUserAttributes
getToken            获取票据接口            https://iamtest.weichai.com/idp/restful/getIDPToken
setToken            设置票据接口            https://iamtest.weichai.com/idp/restful/setIDPCookie
GLO                 全局登出接口(推荐)       https://iamtest.weichai.com/idp/profile/OAUTH2/Redirect/GLO

IAM需要提供以下参数，该参数依赖数据同步的SchemaService接口： ✅ DMS已实现SchemaService

3 附件一：IAM环境信息

3.1 测试环境
https://iamtest.weichai.com

3.2 正式环境
https://iam.weichai.com

---

*DMS系统侧同步接口完整地址（以实际域名替换 {DMS域名}）：*

| 接口 | 完整路径 |
|------|---------|
| SchemaService | `/api/iam/SchemaService` |
| UserCreateService | `/api/iam/UserCreateService` |
| UserUpdateService | `/api/iam/UserUpdateService` |
| UserDeleteService | `/api/iam/UserDeleteService` |
| QueryAllUserIdsService | `/api/iam/QueryAllUserIdsService` |
| QueryUserByIdService | `/api/iam/QueryUserByIdService` |
| OrgCreateService | `/api/iam/OrgCreateService` |
| OrgUpdateService | `/api/iam/OrgUpdateService` |
| OrgDeleteService | `/api/iam/OrgDeleteService` |
| QueryAllOrgIdsService | `/api/iam/QueryAllOrgIdsService` |
| QueryOrgByIdService | `/api/iam/QueryOrgByIdService` |
| RoleCreateService | `/api/iam/RoleCreateService` |
| RoleUpdateService | `/api/iam/RoleUpdateService` |
| RoleDeleteService | `/api/iam/RoleDeleteService` |
| QueryAllRoleIdsService | `/api/iam/QueryAllRoleIdsService` |
| QueryRoleByIdService | `/api/iam/QueryRoleByIdService` |
| ResourceCreateService | `/api/iam/ResourceCreateService` |
| ResourceUpdateService | `/api/iam/ResourceUpdateService` |
| ResourceDeleteService | `/api/iam/ResourceDeleteService` |
| QueryAllResourceIdsService | `/api/iam/QueryAllResourceIdsService` |
| QueryResourceByIdService | `/api/iam/QueryResourceByIdService` |

**DMS同步接口端口：** 80（Nginx → uvicorn 8000），也可使用IAM专用端口 **7001**

**IAM侧回调地址配置示例（测试环境）：**
```
http://{DMS域名}:7001/api/iam/SchemaService
http://{DMS域名}:7001/api/iam/UserCreateService
...
```
