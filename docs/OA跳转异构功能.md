# 潍柴雷沃泛微OA单点登录文档

## OA系统单点的调用接口步骤

（1）异构系统获取token，调用 http://OA_ip:port/getAccessToken获取到accessToken
（2）获取ticket，ticket是访问OA系统的/weaverjn/sso/ssoapp.jsp生成的，需要OA端配置异构系 统获取ticket的地址后，回写至异构系统
举例：在OA中配置好单点地址：
http://OA_ip:port/weaverjn/sso/ssoapp.jsp?appid=对应appid参数&url=https://异构系统/getticket OA中用户点击该地址后，生成跳转到异构系统的如下链接：
https://异构系统/getticket?ticket=OA生成的ticket，异构系统获取到ticket
（3）异构系统获取到accessToken和ticket后，调用http://OA_ip:port/getTicketInfo获取用户信 息，判断用户是否合法后进行异构系统登录。
Tips:OA测试环境地址：http://10.3.61.223:8080

## 1 第三方系统提供跳转链接

第三方系统跳转链接需要接收ticket参数，在获取用户信息后需要实现登录●
OA在跳转上述链接时，会把ticket参数及参数值拼接到链接的URL参数中● 示例：
http://第三方系统跳转链接?ticket=e94f34d6-f2fe-45d6-ab59-bd0d98fad

## 2 AccessToken获取接口

## 2.1请求URL

http://ip:port/getAccessToken

## 2.2请求方式

post
Content-Type:application/json
1

## 2.3请求参数

<table><tr><td>参数名</td><td>必选</td><td>类型</td><td>说明</td></tr><tr><td>appId</td><td>是</td><td>string</td><td>在OA系统注册的应用id</td></tr><tr><td>appSecret</td><td>是</td><td>string</td><td>在OA系统注册的应用秘钥</td></tr></table>
## 2.4请求示例
Markdown 
2 "appId":"appid", 
3 "appSecret":"appsecret" 
## 2.5返回示例
Markdown 
2 "code":"200", 
3 "massage":"调用成功", 
4 "accessToken":"ABCDFEG" 
}5 
## 2.6返回参数说明
参数名 类型 说明 code string code为200代表调用成功，如果失败返回其他编码值 message string 接口相应信息 accessToken string 接口调用时的授权凭证 
## 3.票据换区用户信息接口
2 
## 3.1请求URL
http://ip:port/getTicketInfo 
## 3.2请求方式
post 
content-Type:application/json 
## 3.3请求参数
<table><tr><td>参数名</td><td>必选</td><td>类型</td><td>说明</td></tr><tr><td>accessToken</td><td>是</td><td>string</td><td>接口调用时的授权凭证</td></tr><tr><td>ticket</td><td>是</td><td>string</td><td>在OA系统(移动应用)配置跳转页面时携带的票据信息</td></tr></table>
## 3.4. 请求示例
Markdown 
{1 
"accessToken": "ABCDEFG",2 
"ticket": "e94f34d6-f2fe-45d6-ab59-bd0ec0d98fad"3 
}4 
## 3.5. 返回示例
Markdown 
{1 
"code": "200",2 
"message": "调用成功",3 
"userName": "zhangsan"，4 
"realName": "张三",5 
"workNo": "1234567890",6 
"avatar": ""7 
}8 
3 
## 3.6. 返回参数说明
<table><tr><td>参数名</td><td>类型</td><td>说明</td></tr><tr><td>code</td><td>string</td><td>code为200时代表调用成功,如果调用失败请返回其它编码</td></tr><tr><td>message</td><td>string</td><td>接口响应信息</td></tr><tr><td>userName</td><td>string</td><td>OA系统登录用户名</td></tr><tr><td>realName</td><td>string</td><td>用户真实姓名</td></tr><tr><td>workNo</td><td>string</td><td>用户工号</td></tr><tr><td>avatar</td><td>string</td><td>用户头像(可为空)</td></tr></table>
## 4.OA相关参数
OA测试环境地址：http://10.3.61.223:8080/ 
appId及appSecret需要OA端提供。 
示例参数： 
OA测试环境地址：http://10.3.61.223:8080 
appId：d36460ec 
appSecret：ddb6826d56ed 
系统名称：lovol-WMS 
## 5.疑问
Q1：appid和appSecret是通过建模表应用信息直接写入吗？ 
/spa/cube/index.html#/main/cube/search?customid=1502&_key=oyjby4 
A1：直接通过建模表写入即可，可以使用uuid生成工具来获取appid和appSecret 
4
