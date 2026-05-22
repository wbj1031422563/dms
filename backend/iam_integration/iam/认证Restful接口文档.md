# **Restful接口文档**

目录

[Restful接口文档	](#_Toc17669)

[1. 文档介绍	](#_Toc11648)

[1.1. 文档目标	](#_Toc17993)

[1.2. 预期读者	](#_Toc6576)

[2. 开发指南	](#_Toc18665)

[2.1. 协议介绍	](#_Toc30437)

[2.2. 术语介绍	](#_Toc21031)

[2.3. 准备工作	](#_Toc2091)

[3. 接口说明	](#_Toc26735)

[3.1. 认证流程图	](#_Toc29603)

[3.2. 认证接口	](#_Toc30007)

[3.2.1. 接口说明	](#_Toc20828)

[3.2.2. 请求URL	](#_Toc31485)

[3.2.3. 请求方式	](#_Toc25052)

[3.2.4. 请求头	](#_Toc26660)

[3.2.5. 请求参数	](#_Toc12814)

[3.2.6. 请求示例	](#_Toc21946)

[3.2.7. 返回参数	](#_Toc24427)

[3.2.8. 正确返回示例	](#_Toc14702)

[3.2.9. 错误返回示例	](#_Toc1684)

[3.3. 验证票据接口	](#_Toc3138)

[3.3.1. 接口说明	](#_Toc30662)

[3.3.2. 请求URL	](#_Toc13244)

[3.3.3. 请求方式	](#_Toc26565)

[3.3.4. 请求头	](#_Toc10654)

[3.3.5. 请求参数	](#_Toc18729)

[3.3.6. 请求示例	](#_Toc32371)

[3.3.7. 返回参数	](#_Toc6468)

[3.3.8. 正确返回示例	](#_Toc30067)

[3.3.9. 错误返回示例	](#_Toc1265)

[3.4. 获取用户信息接口	](#_Toc11399)

[3.4.1. 接口说明	](#_Toc11525)

[3.4.2. 请求URL	](#_Toc6521)

[3.4.3. 请求方式	](#_Toc20294)

[3.4.4. 请求头	](#_Toc11666)

[3.4.5. 请求参数	](#_Toc12)

[3.4.6. 请求示例	](#_Toc15151)

[3.4.7. 返回参数	](#_Toc16892)

[3.4.8. 正确返回示例	](#_Toc21795)

[3.4.9. 错误返回示例	](#_Toc29816)

[3.5. 认证中心设置票据接口	](#_Toc24014)

[3.5.1. 接口说明	](#_Toc5819)

[3.5.2. 请求URL	](#_Toc27736)

[3.5.3. 请求方式	](#_Toc3265)

[3.5.4. 请求头	](#_Toc8315)

[3.5.5. 请求参数	](#_Toc15454)

[3.5.6. 请求示例	](#_Toc431)

[3.5.7. 返回参数	](#_Toc19518)

[3.5.8. 正确返回示例	](#_Toc11456)

[3.5.9. 错误返回示例	](#_Toc23450)

[3.6. 认证中心获取票据接口	](#_Toc27417)

[3.6.1. 接口说明	](#_Toc234)

[3.6.2. 请求URL	](#_Toc26941)

[3.6.3. 请求方式	](#_Toc3808)

[3.6.4. 请求头	](#_Toc11856)

[3.6.5. 请求参数	](#_Toc23143)

[3.6.6. 请求示例	](#_Toc17563)

[3.6.7. 返回参数	](#_Toc20868)

[3.6.8. 正确返回示例	](#_Toc17259)

[3.6.9. 错误返回示例	](#_Toc29251)

[3.7. 发送短信验证码接口	](#_Toc11458)

[3.7.1. 接口说明	](#_Toc27166)

[3.7.2. 请求URL	](#_Toc26032)

[3.7.3. 请求方式	](#_Toc10619)

[3.7.4. 请求头	](#_Toc1612)

[3.7.5. 请求参数	](#_Toc21553)

[3.7.6. 请求示例	](#_Toc26281)

[3.7.7. 返回参数	](#_Toc32573)

[3.7.8. 正确返回示例	](#_Toc14393)

[3.7.9. 错误返回示例	](#_Toc27914)

[3.8. 全局退出接口	](#_Toc14202)

[3.8.1. 接口说明	](#_Toc17650)

[3.8.2. 请求URL	](#_Toc8164)

[3.8.3. 请求方式	](#_Toc26603)

[3.8.4. 请求参数	](#_Toc7281)

[3.8.5. 请求示例	](#_Toc21372)

[3.8.6. 返回参数	](#_Toc309)

[3.8.7. 正确返回示例	](#_Toc19817)

[3.8.8. 错误返回示例	](#_Toc16095)

[3.9. 错误码表	](#_Toc9660)

 

# **1.** ***\*文档介绍\****

## 1.1. **文档目标**

本文档描述了第三方应用系统与统一身份管理认证平台（以下简称 IAM 系统）进行统一认证与单点登录集成的主要方式和关键步骤，旨在为应用开发人员提供快速实施指引。

## 1.2. **预期读者**

进行Restful认证集成的开发人员。

# **2.** ***\*开发指南\****

## 2.1. **协议介绍**

统一认证服务的REST提供了认证接口、验证Token有效性接口和获取用户信息接口；同时为了实现SSO，提供了2个认证辅助接口, 用于认证中心的票据获取和设置。应用可以根据这5个接口，编写应用的访问控制逻辑，实现SSO和访问控制。由于https URL自身限制，无论REST接口还是认证辅助接口，传入的参数值如果包含特殊字符如“+”、“空格”、“/”、“?”、“%”、“#”、“&”、“=”或中文时，需要先作urlEncode编码。推荐所有参数值先都作urlEncode编码再调用接口传入。

## 2.2. **术语介绍**

l Restful：REST(Representational State Transfer)，表现层状态转化，指一组架构约束条件和原则。满足这些约束条件和原则的应用程序或设计就是RESTful。Restful是一种软件架构风格，而不是标准，只是提供了一组设计原则和约束条件。它主要用于客户端和服务器交互类的软件。基于这个风格设计的软件可以更简洁，更有层次，更易于实现缓存等机制。如果一个架构符合REST原则，就称它为RESTful架构。

## 2.3. **准备工作**

l 应用系统提供注册的基本信息：应用中文名称、应用英文简称、应用地址、应用会话注销地址（非必须）。

l 统一身份管理平台注册应用系统。

l 统一身份管理平台提供应用系统的注册信息：应用注册 ID（appId）。

# **3.** ***\*接口说明\****

## 3.2. **认证接口**

### 3.2.1. **接口说明**

· 应用系统调用认证接口验证用户凭证，并获取用户认证（单点）票据。

### 3.2.2. **请求URL**

```json
 httpss://{host}:{port}/idp/restful/IDPAuthenticate
```

### 3.2.3. **请求方式**

POST

### 3.2.4. **请求头**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\****                  | ***\*描述\****         |
| ---------------- | ------------------ | -------------- | --------------------------------- | ---------------------- |
| Content-Type     | 数据类型           | 是             | application/x-www-form-urlencoded | 使用表单方式提交参数。 |

### 3.2.5. **请求参数**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\**** | ***\*描述\****                                               |
| ---------------- | ------------------ | -------------- | ---------------- | ------------------------------------------------------------ |
| appId            | 应用标识           | 是             | zxRestful        | 应用在认证中心中注册的标识。                                 |
| userName         | 用户名             | 是             | zx               | 用户登录名。                                                 |
| password         | 密码               | 是             | P@ssw0rd         | 当采用用户名+密码认证时，传入密码；当采用用户名+短信认证时，此参数被忽略。特殊字符需做转义等操作。 |
| checkcode        | 短信验证码         | 否             |                  | 当采用用户名+密码认证时，此参数被忽略；当采用用户名+短信认证时，传入短信验证码。短信验证码需要先通过“发送短信验证码”接口发到用户手机上。 |
| authnMethod      | 认证方式           | 是             | UsernamePassword | 当采用用户名+密码认证时，传入UsernamePassword或不传；当采用用户名+短信验证码认证时，传入UsernameSM。 |
| remoteIp         | 客户端IP           | 是             | 127.0.0.1        | 客户端请求IP，后续接口的remoteIp参数需与此一致，用于校验。   |

### 3.2.6. **请求示例**

```JSON
POST httpss://{host}:{port}/idp/restful/IDPAuthenticateHeader：Content-Type：application/x-www-form-urlencodedBoby：appId=zxRestful&userName=zx&password=P@ssw0rd&authnMethod=UsernamePassword&remoteIp=127.0.0.1
```

密码不能用明文，需要用DES加密，密钥为：PassB01II71。后续可能还需要调整加密方法。

P@sswOrd   加密后：U2FsdGVkX1+e5BiQFtGqS0CiRKpNSAC8Jee0wgBY4eE=

### 3.2.7. **返回参数**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\****                        | ***\*描述\****   |
| ---------------- | ------------------ | -------------- | --------------------------------------- | ---------------- |
| data             | 接口返回信息       | 是             | {"tokenId": "MTI3LjAuM...S+7uFDrgQB8="} | 接口返回的票据。 |

### 3.2.8. **正确返回示例**

```JSON
{  "data": {    "tokenId": "MTI3LjAuMC4x|NzkwZmM4MTE3ODY1Mjk1YjczMTMzOGRmMzYxNGExMTZhNDk1ODUwMGYzNTFhYTlkNTg5NmI3NTEyZmY3NDMxNA==|+/0sj6M8xmwuhWtXS+7uFDrgQB8="  }}
```



### 3.2.9. **错误返回示例**

```JSON
{  "message": {    "name": "login.form.error.userpass.invalidNumber",    "content": "001",    "count": "8"  }}
```



## 3.3. **验证票据接口**

### 3.3.1. **接口说明**

· 获取到用户单点登录票据后，应用系统调用验证票据接口验证认证（单点）票据是否有效。

### 3.3.2. **请求URL**

```JSON
httpss://{host}:{port}/idp/restful/isIDPTokenValid
```

### 3.3.3. **请求方式**

· POST

### 3.3.4. **请求头**

无

### 3.3.5. **请求参数**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\**** | ***\*描述\****               |
| ---------------- | ------------------ | -------------- | ---------------- | ---------------------------- |
| appId            | 应用标识           | 是             | zxRestful        | 应用在认证中心中注册的标识。 |
| tokenId          | 用户票据           | 是             | MTI3LjA...gQB8=  | 调用“认证接口”获取到的票据。 |
| remoteIp         | 客户端IP           | 是             | 127.0.0.1        | 客户端请求IP。               |

### 3.3.6. **请求示例**

```JSON
POST httpss://{host}:{port}/idp/restful/isIDPTokenValid?appId=restfulDemo&tokenId=MTI3LjAuMC4x%7CMGMzYjMyMzdhMmM3Y2Y0MDNkNDVjNjMzOWRjMjMzNmJhMzBiMTAwNjUyNzNiMWE3OGJkNTlmYzdkMTRkYThlNA%3D%3D%7CzSkv7jDSIR4eZMOzefhsI%2FSSRso%3D&remoteIp=127.0.0.1
```

### 3.3.7. **返回参数**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\****  | ***\*描述\****                    |
| ---------------- | ------------------ | -------------- | ----------------- | --------------------------------- |
| data             | 接口返回信息       | 是             | {"isValid": true} | true：票据有效；false：票据无效。 |

### 3.3.8. **正确返回示例**

```JSON
{  "data": {    "isValid": true  }}
```

### 3.3.9. **错误返回示例**

```JSON
{  "data": {    "isValid": false  }}
```

## 3.4. **获取用户信息接口**

### 3.4.1. **接口说明**

· 验证票据成功后调用此接口获取登录用户信息。

### 3.4.2. **请求URL**

```JSON
· httpss://{host}:{port}/idp/restful/getIDPUserAttributes
```

### 3.4.3. **请求方式**

· POST

### 3.4.4. **请求头**

无

### 3.4.5. **请求参数**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\**** | ***\*描述\****               |
| ---------------- | ------------------ | -------------- | ---------------- | ---------------------------- |
| appId            | 应用标识           | 是             | restfulDemo      | 应用在认证中心中注册的标识。 |
| tokenId          | 用户票据           | 是             | MTI3LjAu...%3D   | 调用“认证接口”获取到的票据。 |
| remoteIp         | 客户端IP           | 是             | 127.0.0.1        | 客户端请求IP。               |

### 3.4.6. **请求示例**

```JSON
POST httpss://{host}:{port}/idp/restful/getIDPUserAttributes?appId=restfulDemo&tokenId=MTI3LjAuMC4x%7CMGMzYjMyMzdhMmM3Y2Y0MDNkNDVjNjMzOWRjMjMzNmJhMzBiMTAwNjUyNzNiMWE3OGJkNTlmYzdkMTRkYThlNA%3D%3D%7CzSkv7jDSIR4eZMOzefhsI%2FSSRso%3D&remoteIp=127.0.0.1
```

### 3.4.7. **返回参数**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\****                                             | ***\*描述\****                                               |
| ---------------- | ------------------ | -------------- | ------------------------------------------------------------ | ------------------------------------------------------------ |
| data             | 接口返回信息       | 是             | {"tokenId": "MTI3L...gQB8=", "attributes": {"spRoleList": [],"displayName": "zx"}} | 调用成功时返回用户票据和用户详细信息，如"spRoleList"，"displayName"。 |

### 3.4.8. **正确返回示例**

```JSON
{  "data": {    "tokenId": "MTI3LjAuMC4x|MGMzYjMyMzdhMmM3Y2Y0MDNkNDVjNjMzOWRjMjMzNmJhMzBiMTAwNjUyNzNiMWE3OGJkNTlmYzdkMTRkYThlNA==|zSkv7jDSIR4eZMOzefhsI/SSRso=",    "attributes": {      "spRoleList": [],      "displayName": "gw"    }  }}
```

### 3.4.9. **错误返回示例**

```JSON
{  "message": {    "name": "com.bamboocloud.idaas.am.rest.GetUserAttributes",    "content": "Parameters_missing"  }}
```

## 3.5. **认证中心设置票据接口**

### 3.5.1. **接口说明**

· 认证中心调用此接口设置IDP票据。

### 3.5.2. **请求URL**

```JSON
· httpss://{host}:{port}/idp/restful/setIDPCookie
```

### 3.5.3. **请求方式**

· GET

### 3.5.4. **请求头**

无

### 3.5.5. **请求参数**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\**** | ***\*描述\****                                               |
| ---------------- | ------------------ | -------------- | ---------------- | ------------------------------------------------------------ |
| appId            | 应用标识           | 是             | restfulDemo      | 应用在认证中心中注册的标识。                                 |
| tokenId          | 用户票据           | 是             | MTI3LjA..Rso%3D  | 注：对返回的tokenId进行urlencode编码，使用编码后的tokenId调用设置票据接口。 |
| jsonpCallback    | 回调函数           | 是             | Token            | JS跨域访问返回方法名称。                                     |
| remoteIp         | 客户端IP           | 是             | 127.0.0.1        | 客户端请求IP。                                               |

### 3.5.6. **请求示例**

```json
GET httpss://{host}:{port}/idp/restful/setIDPCookie?appId=restfulDemo&remoteIp=127.0.0.1&jsonpCallback=token&tokenId=MTI3LjAuMC4x%7CMGMzYjMyMzdhMmM3Y2Y0MDNkNDVjNjMzOWRjMjMzNmJhMzBiMTAwNjUyNzNiMWE3OGJkNTlmYzdkMTRkYThlNA%3D%3D%7CzSkv7jDSIR4eZMOzefhsI%2FSSRso%3D
```



### 3.5.7. **返回参数**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\****    | ***\*描述\****                    |
| ---------------- | ------------------ | -------------- | ------------------- | --------------------------------- |
| data             | 接口返回信息       | 是             | {"setCookie":true}} | true：设置成功；false：设置失败。 |

### 3.5.8. **正确返回示例**

```JSON
Token({  "data": {    "setCookie": true  }})
```



### 3.5.9. **错误返回示例**

```JSON
Token({  "message": {    "name": "com.am.rest.setIDPCookie.error.015",    "content": "Parameters_missing"  }})
```



## 3.6. **认证中心获取票据接口**

### 3.6.1. **接口说明**

· 认证中心调用此接口获取用户单点登录票据，认证中心端用于返回tokenId并跳转回应用端的URL。

### 3.6.2. **请求URL**

```JSON
· httpss://{host}:{port}/idp/restful/getIDPToken
```



### 3.6.3. **请求方式**

· GET

### 3.6.4. **请求头**

无

### 3.6.5. **请求参数**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\**** | ***\*描述\****                          |
| ---------------- | ------------------ | -------------- | ---------------- | --------------------------------------- |
| appId            | 应用标识           | 是             | zxRestful        | 应用在认证中心中注册的标识。            |
| jsonpCallback    | 回调函数           | 否             | Token            | Jsonp回调函数，JS跨域访问返回方法名称。 |
| remoteIp         | 客户端IP           | 是             | 192.168.11.12    | 客户端请求IP。                          |

### 3.6.6. **请求示例**

```
GET httpss://{host}:{port}/idp/restful/getIDPToken?appId=restfulDemo&remoteIp=127.0.0.1
```



### 3.6.7. **返回参数**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\****                            | ***\*描述\****           |
| ---------------- | ------------------ | -------------- | ------------------------------------------- | ------------------------ |
| data             | 接口返回信息       | 是             | {"isValid":true,"tokenId":"MTkyL...WZAM="}} | 调用成功时返回用户票据。 |

### 3.6.8. **正确返回示例**

```
json({"data":{"isValid":true,"tokenid":"MTkyLjE2OC4xMS4xMg==|MmIxZDIwZWMyMDRjMGQ5YmRjZDFiNmZiYzFjMWM2ODE3YmNkYWMxMzlhOGJmODE0ZTYyMjQxYTZiNTA2NjgxNQ==|sGXtSRAdZvUUVL2UHZvh+YrWZAM="}})
```



### 3.6.9. **错误返回示例**

json({"data":"Parameters_missing"})

## 3.7. **发送短信验证码接口**

### 3.7.1. **接口说明**

· 认证中心调用此接口发送短信验证码给用户。

### 3.7.2. **请求URL**

```
· httpss://{host}:{port}/idp/restful/sendSMCheckCode
```



### 3.7.3. **请求方式**

· POST

### 3.7.4. **请求头**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\****                  | ***\*描述\****         |
| ---------------- | ------------------ | -------------- | --------------------------------- | ---------------------- |
| Content-Type     | 数据类型           | 是             | application/x-www-form-urlencoded | 使用表单方式提交参数。 |

### 3.7.5. **请求参数**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\**** | ***\*描述\****               |
| ---------------- | ------------------ | -------------- | ---------------- | ---------------------------- |
| appId            | 应用标识           | 是             | restfulDemo      | 应用在认证中心中注册的标识。 |
| userName         | 用户名             | 是             | zhuangguowei     | 用户的登录名。               |
| remoteIp         | 客户端IP           | 是             | 127.0.0.1        | 客户端请求IP。               |

### 3.7.6. **请求示例**

```
POST https://{host}:{port}/idp/restful/sendSMCheckCodeHeader：Content-Type：application/x-www-form-urlencodedBoby：appId=restfulDemo&userName=zhuangguowei&remoteIp=127.0.0.1
```



### 3.7.7. **返回参数**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\**** | ***\*描述\****                                               |
| ---------------- | ------------------ | -------------- | ---------------- | ------------------------------------------------------------ |
| code             | 返回码             | 是             | 0                | 接口调用出现异常时的错误代码。接口调用正常返回0。            |
| message          | 返回信息           | 是             | “发送成功”       | 接口调用出现异常时的错误消息。接口调用正常返回“发送成功”。错误消息会自动翻译成对应的语言。 |

### 3.7.8. **正确返回示例**

{  "code": 0,  "message": "发送成功"}

### 3.7.9. **错误返回示例**

{  "code": 303,  "message": "发送短信间隔过短"}

## 3.8. **全局退出接口**

### 3.8.1. **接口说明**

· 调用此接口全局退出。

### 3.8.2. **请求URL**

```
 httpss://{host}:{port}/idp/profile/OAUTH2/Redirect/GLO
```



### 3.8.3. **请求方式**

· GET

### 3.8.4. **请求头**

无

### 3.8.5. **请求参数**

| ***\*参数名\**** | ***\*中文名称\****             | ***\*必须\**** | ***\*示例值\****                         | ***\*描述\****                                               |
| ---------------- | ------------------------------ | -------------- | ---------------------------------------- | ------------------------------------------------------------ |
| redirctToUrl     | 回跳url                        | 否             | httpss%3A%2F%2Fauth-demo.bamboocloud.com | 统一认证注销SSO会话完成后，浏览器重定向到该应用地址，注：url必须为一个完整有效的地址。 |
| redirectToLogin  | 是否直接跳转至应用redirctToUrl | 否             | true                                     | true为跳转至redirctToUrl，false为停留在idp退出展示页面。     |
| entityId         | 应用ID                         | 是             | zxRestful                                | 客户端应用注册ID。                                           |

### 3.8.6. **请求示例**

POST [https://{host}:{port}/idp/profile/OAUTH2/Redirect/GLO?redirctToUrl=httpss://www.baidu.com&redirectToLogin=true&entityId=zxRestful](https://demo.bamboocloud.com/idp/profile/OAUTH2/Redirect/GLO?redirctToUrl=https://www.baidu.com&redirectToLogin=true&entityId=apphub)

 

GET [httpss://{host}:{port}/idp/profile/OAUTH2/Redirect/GLO?redirctToUrl=httpss://www.baidu.com&redirectToLogin=true&entityId=zxRestful](https://demo.bamboocloud.com/idp/profile/OAUTH2/Redirect/GLO?redirctToUrl=https://www.baidu.com&redirectToLogin=true&entityId=apphub)

### 3.8.7. **返回参数**

| ***\*参数名\**** | ***\*中文名称\**** | ***\*必须\**** | ***\*示例值\****                   | ***\*描述\****                                        |
| ---------------- | ------------------ | -------------- | ---------------------------------- | ----------------------------------------------------- |
| redirctToUrl     | 回跳url            | 否             | httpss://auth-demo.bamboocloud.com | 统一认证注销SSO会话完成后，浏览器重定向到该应用地址。 |

### 3.8.8. **正确返回示例**

```
https Status: 302 REDIRECThttpss://auth-demo.bamboocloud.com
```



### 3.8.9. **错误返回示例**

提示：无效IDP链接(https 404)

## 3.9. **错误码表**

| 序号 | 错误代码            | 错误说明                                           |
| ---- | ------------------- | -------------------------------------------------- |
| 1    | 001                 | userName，password错误，被删除的用户（用户名密码） |
| 2    | 002                 | 用户密码已过期                                     |
| 3    | 003                 | 用户被禁用                                         |
| 4    | 004                 | 用户被锁定                                         |
| 5    | 005                 | 管理员强制修改密码                                 |
| 6    | 009                 | 使用用户名密码认证，但未配置该认证方式（多种异常） |
| 7    | Parameters_missing  | 参数为空或缺失时                                   |
| 8    | invalid_appId       | appid错误                                          |
| 9    | invalid_auth_method | authmethod错误                                     |
| 10   | wrong_remoteIp      | tokenId，remoteIp错误                              |
| 11   | 0                   | 发送成功                                           |
| 12   | 301                 | 调用短信服务失败                                   |
| 13   | 302                 | 用户没有设置手机号                                 |
| 14   | 303                 | 发送短信间隔过短                                   |
| 15   | 304                 | 用户不存在                                         |

 