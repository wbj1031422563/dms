# 统一身份管理系统&XX系统集成方案

## 1 集成方案概述

应用单点登录和上线问题须知(单点登录统一拦截地址为系统登录页面，其他地址作为逃生通道)

系统用户范围是☐内网员工☐内部员工+外部用户。

系统是☐内网应用☐外网应用，使用☐OAUTH  ☐ RESTFUL认证集成。

### 1.1 数据同步

统一身份管理系统（IAM）与系统（系统代码）集成数据同步功能，按照集成规范进行接口开发，提供给统一身份的系统名称建议跟U潍系统备案的保持一致。

系统返回guid要求必须是唯一标识，不能是账号名  组织代码等可变的信息。

系统接口地址不要写IP要写域名地址。

系统应用提供的接口返回的错误信息要尽可能清晰明确，如手机号不能为空，如组织机构不存在等。

请系统提前自测签名验证。

#### 1.1.1  业务场景

与统一身份集成后，统一身份接管应用系统的账号管理、权限管理，不允许在系统中进行账号管理（新增、修改、启用、禁用等）

##### 1.1.1.1 组织机构

1.IAM首次回收系统的组织

2. 推送全部组织机构至XX系统的机构管理下。

3. IAM定期回收XX系统组织机构

4. IAM实时增量推送组织机构至XX系统

5.涉及机构属性如下：

| **IAM字段名称** | **IAM字段代码** | **XX系统字段名称** | **XX系统字段代码** | **必须** | **多选** | **说明**                 |
| --------------- | --------------- | ------------------ | ------------------ | -------- | -------- | ------------------------ |
| 机构编码        | code            | 机构编码           | bm                 | Y        | N        |                          |
| 父机构编码      | parentCode      | 父机构编码         | pbm                | Y        | N        |                          |
| 机构全名        | fullname        | 机构全名           | fullName           | Y        | N        |                          |
| 禁用            | isDisabled      | 是否启用           | enable             | N        | N        | true 是启用；false是禁用 |

##### 1.1.1.2  角色

1.IAM定期回收XX系统角色

2.涉及角色属性如下：

| **IAM字段名称** | **IAM字段代码** | **XX系统字段名称** | **XX系统字段代码** | **必须** | **多选** | **说明** |
| --------------- | --------------- | ------------------ | ------------------ | -------- | -------- | -------- |
| 角色ID          | code            | 角色ID             | id                 | Y        | N        |          |
| 角色名称        | name            | 角色名称           | name               | N        | N        |          |

1.1.1.3 账号

1. IAM首次推送范围内用户账号至XX系统

2. IAM定期回收XX系统账号（仅作审计使用）

3. IAM按需增量推送用户账号XX系统，账号包含组织机构关系、角色信息及其他基础属性

4. 涉及账号属性如下：

| ***\*IAM字段名称\**** | ***\*IAM字段代码\**** | ***\*XX系统字段名称\**** | ***\*XX系统字段代码\**** | ***\*必须\**** | ***\*多值\**** | ***\*说明\****           |
| --------------------- | --------------------- | ------------------------ | ------------------------ | -------------- | -------------- | ------------------------ |
| 用户名                | username              | 用户登录名               | username                 | Y              | N              |                          |
| 姓名                  | fullname              | 用户全名                 | fullUsername             | Y              | N              |                          |
| 邮箱                  | email                 | 邮箱地址                 | emailAddress             | N              | N              |                          |
| 手机号                | mobile                | 手机号                   | phoneNumber              | N              | N              |                          |
| 性别                  | gender                | 性别                     | gender                   | N              | N              | 传男、女                 |
| 所属机构              | code                  | 所属机构编码             | bm                       | Y              | N              |                          |
| 角色                  | roleIds               | 用户角色ID               | roleIds                  | Y              | Y              | 一般用户                 |
| 禁用                  | isDisabled            | 是否启用                 | enable                   | N              | N              | true 是启用；false是禁用 |

####  1.1.2 接口清单

涉及接口清单

| ***\*接口名\****       | ***\*描述\****                 | ***\*接口地址\****                                           | ***\*不集成原因\**** |
| ---------------------- | ------------------------------ | ------------------------------------------------------------ | -------------------- |
| SchemaService          | 对象属性字段查询               | [http://**.**/SchemaService](http://{host}:{port}/../SchemaService) |                      |
| UserCreateService      | 账号创建                       | http://**.**/UserCreateService                               |                      |
| UserUpdateService      | 账号修改                       | http://**.**/UserUpdateService                               |                      |
| UserDeleteService      | 账号删除                       | http://**.**/UserDeleteService                               |                      |
| QueryAllUserIdsService | 批量查询账号ID                 | http://**.**/QueryAllUserIdsService                          |                      |
| QueryUserByIdService   | 根据账号ID查询账号详细内容     | http://**.**/QueryUserByIdService                            |                      |
| OrgCreateService       | 组织机构创建                   | http://**.**/OrgCreateService                                |                      |
| OrgUpdateService       | 组织机构修改                   | http://**.**/OrgUpdateService                                |                      |
| OrgDeleteService       | 组织机构删除                   | http://**.**/OrgDeleteService                                |                      |
| QueryAllOrgIdsService  | 批量查询组织机构ID             | http://**.**/QueryAllOrgIdsService                           |                      |
| QueryOrgByIdService    | 根据组织机构ID查询账号详细内容 | http://**.**/QueryOrgByIdService                             |                      |
| QueryAllRoleIdsService | 批量查询角色ID                 | http://**.**/QueryAllRoleIdsService                          |                      |
| QueryRoleByIdService   | 根据角色ID查询角色详细内容     | http://**.**/QueryRoleByIdService                            |                      |

账号/密码：******（账号建议有系统标识、密码为强密码）

默认密钥：JLB6L6MJVIT5Z7IL

备注：如果不集成相关接口，在“不集成原因”中写明具体原因。

注意接口需要支持高并发，并且不能限制最高并发量，会出现批量推送数千条账号的情况。

## 1.2 统一认证

#### 1.2.1 业务场景

统一身份管理系统（IAM）与XX系统集成统一认证功能，XX系统按照Restful协议集成规范进行接口开发。

##### 1.2.1.1 登录登出

1. XX系统应用在系统登录页面进行登录，后端指向IAM， 执行restful协议认证通过后进入系统首页。

2. XX系统登出页面跳转系统的登出页面。

3. XX系统的单点地址:http://********88888（应用系统提供）

 

应用单点登录和上线问题须知(单点登录统一拦截地址为系统登录页面其他地址作为逃生通道)

认证集成方式按以下顺序：

1、内网应用，只有内部员工：使用OAUTH认证，登录地址作为单点地址。其他地址作为逃生地址，与AD集成

2、内网应用，有外部员工：使用OAUTH认证，登录地址作为单点地址。其他地址作为逃生地址，并提供给外部员工使用，与AD集成

3、外网应用：使用REST认证，内部用户指向IAM认证。外部用户指向AD认证/本地认证。

#### 1.2.2 接口清单

| ***\*接口名\****  | ***\*描述\****     | ***\*接口地址\****                                           |
| ----------------- | ------------------ | ------------------------------------------------------------ |
| authenticate      | 认证接口           | https://iamtest.weichai.com/idp/restful/IDPAuthenticate      |
| isTokenValid      | 验证票据接口       | https://iamtest.weichai.com/idp/restful/isIDPTokenValid      |
| GetUserAttributes | 获取用户信息接口   | https://iamtest.weichai.com/idp/restful/getIDPUserAttributes |
| getToken          | 获取票据接口       | https://iamtest.weichai.com/idp/restful/getIDPToken          |
| setToken          | 设置票据接口       | https://iamtest.weichai.com/idp/restful/setIDPCookie         |
| GLO               | 全局登出接口(推荐) | https://iamtest.weichai.com/idp/profile/OAUTH2/Redirect/GLO  |

IAM需要提供以下参数，该参数依赖数据同步的SchemaService接口：

IAM环境信息

测试环境：[https://iamtest.weichai.com](https://iam.weichai.com) 

正式环境：https://iam.weichai.com