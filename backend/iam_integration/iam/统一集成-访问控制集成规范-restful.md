# **1** ***\*文档介绍\****

## 1.1 文档目的

本文档旨在为企业应用系统集成统一身份认证系统，提供详细的集成流程、方案和接口描述，为系统集成人员提供技术指导。

## 1.2 读者对象

本文档的阅读对象为应用集成方项目经理、开发人员、测试人员。

## 1.3 集成说明

统一身份认证系统认证集成支持Restful认证接口。应用数据同步采用Restful接口协议。

# **2** ***\*Restful认证集成指引\****

## 2.1 Restful介绍

u 统一认证服务的REST提供了认证接口、验证Token有效性接口和获取用户信息接口，同时为了实现SSO，提供了2个认证辅助接口, 用于认证中心的票据获取和设置。应用可以根据这5个接口，编写应用的访问控制逻辑，实现SSO和访问控制。

u 由于HTTP URL自身限制，无论REST接口还是认证辅助接口，传入的参数值如果包含例如”%”、”&”、” ”、”=”等特殊字符或中文时，需要先作urlEncode编码。推荐所有参数值先都作urlEncode编码再调用接口传入。

u Restful认证接口一般不推荐，只用于个别登录页面不是IAM的场景，适应场景相对较少。

## 2.2 Restful集成流程

流程介绍：上图是子系统通过restful接口和认证中心集成的流程，打开子系统登录页面，输入用户名密码，调用接口规范里面的认证接口，获取凭证，第二步验证凭证对应接口规范里面的验证票据接口，第三步通过IDP写入单点票据对应接口规范里面的设置票据接口，在票据写入浏览器，第四步获取用户信息对应接口规范里面的获取用户信息接口。

## 2.3 Restful集成分工

![img](file:///C:\Users\ThinkPad\AppData\Local\Temp\ksohtml25668\wps3.jpg) 

## 2.4 Restful接口规范

### 2.4.1 获取票据接口

| 接口名        | getToken                                                     |                                        |      |
| ------------- | ------------------------------------------------------------ | -------------------------------------- | ---- |
| URL Path      | https://{host}:{port}/ idp/restful/getIDPToken               |                                        |      |
| 请求类型      | POST、GET                                                    |                                        |      |
| 请求参数示例  | https://{host}:{port}/ idp/restful/getIDPToken?appId=xxx& jsonpCallback=&remoteIp= |                                        |      |
| 参数          | 参数名                                                       | 中文说明                               | 描述 |
| appId         | 应用标识                                                     | 客户端应用注册ID(统一身份认证系统提供) |      |
| jsonpCallback | 回调函数                                                     | Jsonp回调函数，测试时可不填忽略不计    |      |
| remoteIp      | 客户端IP                                                     |                                        |      |
| 处理逻辑      | 判断参数验证appId，remoteIp获取浏览器中的SSO Cookie验证token根据SSO Cookie存在情况跳转到app并附加参数 |                                        |      |
| 返回值        | tokenId: 用户票据                                            |                                        |      |
| 返回URL       | 有cookie时:{"data":{"isValid":true,"tokenid":"MTI3LjAuMC4x\|MDE4ZTI1ODM3ZjRjNmQxNzk3NzExNzA4MGVmMjIzZDgzZTU3NzU3NjAxMDEwMGU1NTM1ZTljYWUxNjE0OGQyNw==\|mnY4Qafcdz9hc2gdGv2DSq1tYEo="}}没有cookie时: {}appUrl参数错误或异常时不跳转且页面显示：”invalid_remoteIp”  客户端IP和cookie认证的IP不匹配”invalid_appId_error”  appId 不存在或不匹配 |                                        |      |

### 2.4.2 认证接口

| 接口名      | authenticate                                                 |                                                              |      |
| ----------- | ------------------------------------------------------------ | ------------------------------------------------------------ | ---- |
| URL Path    | https://{host}:{port}/idp/restful/IDPAuthenticate            |                                                              |      |
| 请求类型    | GET、POST                                                    |                                                              |      |
| 请求示例    | https://{host}:{port}/idp/restful/IDPAuthenticate?appId=xxx&userName=xxx&password=xxx&authnMethod=xxx&remoteIp= |                                                              |      |
| 参数        | 参数名                                                       | 中文说明                                                     | 描述 |
| appId       | 应用标识                                                     | 客户端应用注册ID(统一身份认证系统提供)                       |      |
| userName    | 用户名                                                       | 用户登录名                                                   |      |
| password    | 密码                                                         | 当采用用户名+密码认证时，传入密码，不能用明文，SM4加密，测试环境密钥：Q8E%YTU2)gZrc~AG生产环境密钥：cKR)4UX~vSUN%P3v当采用用户名+短信认证时，此参数被忽略当采用用户名+OTP认证时，此参数被忽略当采用用户名+密码+OTP认证时，传入密码 |      |
| checkcode   | 短信验证码                                                   | 当采用用户名+密码/OTP认证时，此参数被忽略当采用用户名+短信认证时，传入短信验证码。短信验证码需要先通过“发送短信验证码”接口发到用户手机上。 |      |
| remoteIp    | 客户端IP                                                     | 必传                                                         |      |
| j_otpcode   | OTP动态码                                                    | 当采用用户名+密码/短信认证时，此参数被忽略当采用用户名+OTP认证时，传入OTP动态码。当采用用户名+密码+OTP认证时，传入OTP动态码 |      |
| authnMethod | 认证方式                                                     | 当采用用户名+密码认证时，传入UsernamePassword当采用用户名+密码+OTP双因素认证时，传入UsernamePassword当采用用户名+短信验证码认证时，传入UsernameSM当采用用户名+OTP认证时，传入UsernameOTP |      |
| 处理逻辑    | 判断参数验证appId是否有效，用户名/密码是否有效调用IDP认证接口根据以上判断、验证及认证结果返回JSON数据 |                                                              |      |
| 返回值      | 用户密码认证通过时： {	"data": {		"tokenId": "MTI3LjAuMC4x\|NGY3ZGJkNzkzYmQwMmE5ZTAwZGQ3YmNlYTM3YTI3M2JhYzc1NjkxOThmMWMwMDE0OGQ3NmQzNmUxMmU2MDcyZQ==\|/1xHjeNfqenI6T9khG5RUntJcnU="	}} |                                                              |      |
| 注意事项    | 1. 建议使用POST请求2. 测试时remoteIp必须和后面需要的remoteIp保持一致，不然后续接口会校验失败 |                                                              |      |

### 2.4.3 验证票据接口

| 接口名       | isTokenValid                                                 |                                        |      |
| ------------ | ------------------------------------------------------------ | -------------------------------------- | ---- |
| URL Path     | https://{host}:{port}/idp/restful/isIDPTokenValid            |                                        |      |
| 请求类型     | POST、GET                                                    |                                        |      |
| 请求参数示例 | https://{host}:{port}/ idp/restful/isIDPTokenValid?appId=xxx&tokenId=xxx&remoteIp |                                        |      |
| 参数         | 参数名                                                       | 中文说明                               | 描述 |
| appId        | 应用标识                                                     | 客户端应用注册ID(统一身份认证系统提供) |      |
| tokenId      | 用户票据                                                     |                                        |      |
| remoteIp     | 客户端IP                                                     |                                        |      |
| 处理逻辑     | 判断参数 验证appId是否有效 验证tokenId是否有效 根据以上判断、验证结果返回JSON数据 |                                        |      |
| 返回值       | 类型：JSON正确返回时：{"data":{"isValid":true}}              |                                        |      |
| 注意事项     | 1. 建议使用POST请求2. 测试时remoteIp必须和后面需要的remoteIp保持一致，不然后续接口会校验失败 |                                        |      |

### 2.4.4 获取用户信息接口

| 接口名         | GetUserAttributes                                            |                                                              |      |
| -------------- | ------------------------------------------------------------ | ------------------------------------------------------------ | ---- |
| URL Path       | https://{host}:{port}/idp/restful/getIDPUserAttributes       |                                                              |      |
| 请求类型       | POST、GET                                                    |                                                              |      |
| 请求参数示例   | https://{host}:{port}/ idp/restful/getIDPUserAttributes?appId=xxx&tokenId=xxx&remoteIp=&attributeNames=xxxx |                                                              |      |
| 参数           | 参数名                                                       | 中文说明                                                     | 描述 |
| appId          | 应用标识                                                     | 客户端应用注册ID(统一身份认证系统提供)                       |      |
| tokenId        | 用户票据                                                     |                                                              |      |
| remoteIp       | 客户端IP                                                     |                                                              |      |
| attributeNames | 属性名                                                       | 逗号分割字符串: “spOrgCodePath,sn,givenName,uid”该参数没有时使用IDP默认的用户属性 |      |
| 处理逻辑       | 判断参数验证appId是否有效验证tokenId是否有效获取用户信息根据以上判断及结果返回JSON数据 |                                                              |      |
| 返回值         | 类型：JSON正确返回时：{	"data": {		"tokenId": "MTI3LjAuMC4x\|OWMyNzZkZmI3OGRjYjM5NDZkMjY0YmMyMWFiNGE2MDBiMTE3OTAwZmUwMzkwMzU1YjQ1NWNmN2RlMTc1NDBlMg==\|pbE+SW/eiXlpzVG4V8QbA57v7TM=",		"attributes": {			"spRoleList": [				"zhaoyun"			],			"uid": "20201125144720612-EEF2-5A66B6EAB",			"mail": "zhaoyun@qq.com",			"displayName": "赵云",			"loginName": "zhaoyun",			"secAccValid": 1,			"mobile": "15411112222",			"employeeNumber": null		}	}} |                                                              |      |
| 注意事项       | 1. 建议使用POST请求2. spRoleList为账号名的数组               |                                                              |      |

### 2.4.5 设置票据接口（前端调用）

| 接口名        | setToken                                                     |                                        |      |
| ------------- | ------------------------------------------------------------ | -------------------------------------- | ---- |
| URL Path      | https://{host}:{port}/ idp/restful/setIDPCookie              |                                        |      |
| 请求类型      | GET                                                          |                                        |      |
| 请求参数示例  | https://{host}:{port}/ idp/restful/setIDPCookie?appId=xxx&tokenId=xxx& jsonpCallback=& remoteIp= |                                        |      |
| 参数          | 参数名                                                       | 中文说明                               | 描述 |
| appId         | 应用标识                                                     | 客户端应用注册ID(统一身份认证系统提供) |      |
| tokenId       | 用户票据                                                     |                                        |      |
| jsonpCallback | 回掉函数                                                     | Jsonp回调函数                          |      |
| remoteIp      | 客户端IP                                                     |                                        |      |
| 处理逻辑      | 判断参数验证appId验证tokenId往浏览器中写入SSO Cookie返回app  |                                        |      |
| 返回值        | 无                                                           |                                        |      |
| 返回URL       | appUrl参数错误或异常时不跳转且页面显示”invalid_appId_error”、”wrong_tokenId”等错误信息 |                                        |      |

### 2.4.6 全局登出接口(登出使用全局登出)

| 接口名          | GLO                                                          |                                                              |      |
| --------------- | ------------------------------------------------------------ | ------------------------------------------------------------ | ---- |
| 请求类型        | GET                                                          |                                                              |      |
| 请求示例        | [https://{host}:{port}](https://IDP)/idp/profile/OAUTH2/Redirect/GLO?redirctToUrl=https://{host}:{port}&redirectToLogin=true&entityId=20170830061623854-E5A8-B2FABDC35 |                                                              |      |
| 参数            | 参数名                                                       | 中文说明                                                     | 描述 |
| redirctToUrl    | 回跳url                                                      | 应用的登录地址注:url必须为一个完整有效的地址                 |      |
| redirectToLogin | true                                                         | 是否直接跳转至应用redirctToUrl，true为跳转至redirctToUrl，false为停留在idp退出展示页面，默认为true |      |
| entityId        | 应用ID                                                       | 统一身份认证系统提供                                         |      |
| 处理逻辑        | 判断参数根据以上判断、验证及认证结果返回JSON数据             |                                                              |      |
| 返回值          |                                                              |                                                              |      |
| 注意事项        | 1. 需要应用提供注销会话地址，提供给统一身份认证系统配置（必须https）2. 此接口需要清除当前浏览器存在的用户会话信息，因此需要前端使用此接口跳转，例如jsp直接跳转或ajax调用等，后台httpclient方式会存在问题 |                                                              |      |

### 2.4.7 Restful错误码参考

| 序号 | 错误代码                               | 错误说明                                           |
| ---- | -------------------------------------- | -------------------------------------------------- |
| 1    | Parameters_missing                     | 参数为空或缺失时                                   |
| 2    | invalid_appId                          | appid错误                                          |
| 3    | invalid_auth_method                    | authmethod错误                                     |
| 4    | 009                                    | 使用用户名密码认证，但未配置该认证方式（多种异常） |
| 5    | 002                                    | 用户密码已过期                                     |
| 6    | 005                                    | 管理员强制修改密码                                 |
| 7    | 004                                    | 用户被锁定                                         |
| 8    | 003                                    | 用户被禁用                                         |
| 9    | 001                                    | userName，password错误，被删除的用户（用户名密码） |
| 10   | login.form.error.otpCode.invalidNumber | Otp动态码错误                                      |

 