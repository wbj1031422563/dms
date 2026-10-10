泛微OA_Token认证功能介绍〔异构系统跳转OA〕
Tips:KB9002212以后版本Token认证功能介绍，现在OA版本为版本: 9.00.2504.01

1. 引言
   1.1. 背景以及功能说明
   e-cology9有提供单点登录地址及参数，供第三方系统调用单点登录到e-cology9系统。
   单点登录地址：/login/VerifyLoginE9.jsp
   post方式
   账号参数：loginid
   密码参数：userpassword
   固定参数：logintype=1
   若想单点登录后跳转指定页面，可携带gopage参数，指定跳转页面，注意encode编码，如：
   /login/VerifyLoginE9.jsp?gopage=%2fwui%2findex.html%3f%23%2fmain%2fworkflow%2fadd
   e-cology9也提供token验证的方式，第三方系统先调用获取token接口获取token，然后将“ssoToken=token值”拼接到OA指定页面的url后面，访问这个页面，OA将验证token，验证成功后， 直接打开OA指定页面，验证不通过，则跳转到OA登录页面。
   整个单点登录逻辑：
   1、OA这边部署Token认证（web.xml中有相关token配置）， 注册token应用， 将token应用标识提供给第三方；
   2、第三方系统拿到token应用标识，调用token接口获取token值；
   3、第三方系统将“ssoToken=token值”拼接到OA指定页面的url后面；
   【注意：携带拼接ssoToken时,注意拼接位置,E9的很多页面是单页面，不要拼在#路由地址后面,如:
   http://127.0.0.1/wui/index.html#/main?ssoToken=XXX，这是错的,需要这样拼:
   http://127.0.0.1/wui/index.html?ssoToken=XXX#/main】
   4、第三方系统访问这个页面， OA中过滤器会验证token，验证成功后， 直接打开OA指定页面， 验证不通过，则跳转到OA登录页面。
   【注意：token值的有效时间 根据对应token认证应用配置的生效规则匹配，若配置的生效规则为仅一次有效，即使用token值进入到OA页面后，若关闭浏览器， 再次使用原来的token值，token已失效，将验证不通过，直接到OA登录页面；若配置的生效规则为 规定时间内有效，则token值有效时间与配置的生效时间一致，最大生效时间为30分钟 即1800秒。】
   E-cology9.0版， 分别在KB9001910、KB9002003、KB9002011、KB9002212对Token接口有稍微做了调整，本文档是针对KB9002212以后版本的配置说明。
2. Token认证配置
   KB9002212版本之后，新增token认证应用生效规则，支持 仅一次有效 和 规定时间内有效（1-1800秒）；移除了token认证应用中的 应用秘钥 配置项；支持次账号获取token单点。
   2.1. 开启Token认证
   路径：【集成中心】-【统一认证中心】-【认证服务管理】-【Token认证】
   注：需要在系统设置中配置OA访问地址
   点击“Token认证”，显示如下图所示：

启用：是否开启Token认证。默认关闭。
获取Token地址：只读显示：OA访问地址/ssologin/getToken
校验Token地址：只读显示：OA访问地址/ssologin/checkToken
保存：会向ecology\WEB-INF\web.xml文件中加入或移除Token的配置信息。点击之后会自动重启服务， 若重启失败请手动重启一下。
附：自动向ecology\WEB-INF\web.xml文件中加入或移除Token的配置信息：
<filter>
<filter-name>WeaverLoginFilter</filter-name>
<filter-class>weaver.weaversso.WeaverLoginFilter</filter-class>
</filter>
<filter-mapping>
<filter-name>WeaverLoginFilter</filter-name>
<url-pattern>_.jsp</url-pattern>
</filter-mapping>
<filter-mapping>
<filter-name>WeaverLoginFilter</filter-name>
<url-pattern>_.html</url-pattern>
</filter-mapping>
<servlet>
<servlet-name>GetToken</servlet-name>
<servlet-class>weaver.weaversso.GetToken</servlet-class>
</servlet>
<servlet-mapping>
<servlet-name>GetToken</servlet-name>
<url-pattern>/ssologin/getToken</url-pattern>
</servlet-mapping>
<servlet>
<servlet-name>CheckToken</servlet-name>
<servlet-class>weaver.weaversso.CheckToken</servlet-class>
</servlet>
<servlet-mapping>
<servlet-name>CheckToken</servlet-name>
<url-pattern>/ssologin/checkToken</url-pattern>
</servlet-mapping>

2.2 配置Token应用
路径：【集成中心】-【统一认证中心】-【认证服务管理】-【认证应用管理】
第三方若想使用Token认证单点登录OA， 需要在认证应用管理中注册第三方的TOKEN应用（开启Token认证之后才可设置TOKEN应用），如下图所示：

TOKEN应用中需要设置应用标识、应用密钥、IP白名单、账号映射规则，如下图所示：

认证方式： 选择TOKEN， 只有开启Token认证后才可选择。
应用标识： 对应获取Token接口中的 appid， 注册后， 需将此标识给到第三方。可点击“生成”按钮，自动生成一组随机数作为标识。
生效规则：token值的生效规则，默认为 仅一次有效，即 使用token值进入OA后该token值便失效，不可重复使用；若生效时间设置为 规定时间内有效；则token值在设置的生效时间内可重复使用。
生效时间： 当生效规则为规定时间内有效时带出，单位：秒，可配置1秒-1800秒（30分钟），token值获取后在配置的生效时间内可重复使用。
IP白名单： 是限制哪些IP可以通过此TOKEN应用获取token值。故，需要第三方是在应用后台请求获取token接口获取token值，从而IP白名单中只需配置应用服务的IP即可。 不建议第三方在前端请求获取token接口， 因若在前端， 则每次调用token接口的IP都是不一样的， 从而需在IP白名单中配置各个访问第三方的客户端IP。若第三方服务有配置nginx， 则需要配置nginx IP，非调用服务器IP。
账号映射规则： 默认用户名（OA账号loginid）， 对应获取Token接口中的loginid参数取值， 若此参数提供的是OA账号， 则选择用户名； 若此参数提供的是OA的邮箱， 则选择邮箱。3. Token接口说明
3.1. 获取Token接口
Token认证页面可查看到获取token地址： OA访问地址/ssologin/getToken
接口说明：
地址 OA访问地址/ssologin/getToken
请求方式 GET/POST
输入参数
appid appid与clientid必须有一个。TOKEN应用中应用标识。
loginid 必填。应用管理中帐号映射规则对应的字段参数。
如，帐号映射规则选择的是OA帐号， 则 此参数输入OA人员的帐号； 如， 帐号映射规则选择的是 工号， 则此参数输入的是OA人员工号
clientid appid与clientid必须有一个。clientid优先级高于appid，即同时传递appid和clientid时，以clientid中的数据为有效数据。
languageid 非必填，指定系统语言返回错误信息。
未设置时：
默认为系统默认语言
未设置系统默认语言，默认为中文

返回说明
若参数以及IP都符合要求， 返回具体Token值。
若获取token失败， 会返回以下信息的一种， 请根据具体返回进行调整。
1、Token获取失败：Token认证未启用
2、Token获取失败：认证应用未注册
3、Token获取失败：认证应用未启用
4、Token获取失败：认证应用中没有设置此IP: 192.168.41.118
5、Token获取失败：OA中找不到相关人员
6、Token获取失败：人员不存在
7、Token获取失败：该人员状态不是在职状态
8、Token获取失败：无账号人员登录
9、Token获取失败：次账号：次账号只能通过主账号切换登录
10、Token获取失败：锁定帐号：密码已被锁定，请联系管理员
11、Token获取失败：License信息错误，License已过期！
12、Token获取失败：license达到上限
Postman调用示例：
若传入正确的appid以及loginid，可返回具体的token值的：

若传入的appid在OA中没有注册， 会返回相应错误信息：

若有传语言参数languageid， 则信息会多语言返回：（OA是需要开启语言非标的，若还未开启， 都是根据默认语言进行返回的）

3.2. 校验Token接口
Token认证页面可查看到校验token地址： OA访问地址/ssologin/checkToken
接口说明：
地址 OA访问地址/ssologin/checkToken
请求方式 GET/POST
输入参数
token 用户登录令牌

返回说明
true 表示token还有效
false 表示token已失效
Postman调用示例：
如传入还未使用的token值， 则可返回true：

4. 第三方系统单点登录OA实例
   4.1. 单点登录PC页面
   通过接口获取到token值后，拼接到OA地址后面，可直接进行单点登录。若token认证应用生效规则为仅一次有效，则token有且只有一次有效。
   比如：
   http://10.12.12.11:8080/wui/index.html?ssoToken=A0F2117B3434C6F84D902DB6A6D7166EFF36CA3B97C3C9A8CE75C1726DC8D18B597646A5915E9243439E8B9F04EB8E02A2A7E49DCA88B3E75614B2B114A477D7#/main
   可单点登录到OA登录后页面。

如流程待办页面：
http://10.12.21.13:8080/spa/workflow/static4form/index.html?ssoToken=9F0966FD9B633760794B988DE85118F51481156076FDDC40C4B7D48595F5849BE30A0C927FAA0E2B0B06CCB0C2B06A0FE7008DD0F3D9A4A5BB250541E961939E#/main/workflow/req?requestid=6112494
可单点登录到流程页面。

4.2 单点登录移动端H5页面
移动端H5，也可使用token值进行单点登录。
比如，打开工作台，使用地址/spa/em/mobile.html， 进行拼接：
http://10.12.21.20:8080/spa/em/mobile.html?ssoToken=E5663B34BF09B9CC57E643F3E44A473D9AA8CE97204A51AD26BF441A7D65E313B003CAA1465E870755B68537113DFBA9D6DFBC9B615993DBF0D3DA91A1BBECAA
可直接单点打开移动端工作台页面。

比如，待办流程H5页面， 进行拼接：
http://10.12.21.13:8080/spa/workflow/static4mobileform/index.html?ssoToken=9E6749255C305FB6E9980293708021B74E2E68ED60F2D1B0E77E82B273BEF9A9E30A0C927FAA0E2B0B06CCB0C2B06A0FE7008DD0F3D9A4A5BB250541E961939E#/req?requestid=6112494
可直接单点打开待办流程H5页面。

4.3 多语言登录
KB9002008\*\* 以后版本支持多语言登录。
通过获取token接口获取到token值后， 拼接url比如：
http://10.10.10.42/wui/index.html?ssoToken=72A688509445B89E0FE432B8F6D2007E61E0C93D749CC561B45198E2C98EF272#/main
访问，登录语言默认是当前人员数据库中SYSTEMLANGUAGE（人力资源表hrmresource中字段）的值， 若 当前人员SYSTEMLANGUAGE为8， 则访问url是English登录的。

若想要单点的时候，直接指定多语言，则是在url中再增加参数 languid 。比如：
http://10.10.10.42/wui/index.html?ssoToken=953C527F07800A0C3269CA8E2324562F4564C5433FC717129E33A134AA1F4512&languid=9#/main
则访问url， 单点登录后， 登录语言将以 languid 为准。

请注意：使用languid 指定多语言， 请确保当前系统有此语言。
4.4 支持次账号获取token
根据token认证应用配置的账号映射规则，loginid输入次账号对应字段值，可获取到token：

通过接口获取到token值后，拼接到OA地址后面，可直接进行单点登录。
http://10.12.21.15/wui/index.html?ssoToken=7419F9B8D2E9E4140C7F06BAAFD7450A9566BF10B724BC6A6BD3F73332437C967AEA1C1DB84B87022705D016508DEB8E70026330DA21D3EDF830803ED4CDE119#/main

单点登录后可根据需求切换至主账号：
