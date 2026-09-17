序号 类型 对象 接口 测试内容 测试结果 说明
1 连接 schema schemaService 返回对应账号/机构/角色配置信息 提交文档前请先自测成功
2 回收 机构 QueryAllOrgIdsService 列表
3 QueryOrgByIdService 详情
4 角色 QueryAllRoleIdsService 列表
5 QueryRoleByIdService 详情
6 账号 QueryAllUserIdsService 列表
7 QueryUserByIdService 详情
8 供应 机构 OrgCreateService 新增
9 OrgUpdateService 修改
10 用户 UserCreateService 新增
11 UserUpdateService 修改
12 单点登陆 单点登陆 authenticate 认证接口 单点登录需要有client_id和client_sercet，这2个属性依托于SchemaService接口，需要统一根据集成方案配置完系统后才能提供。用postman自测
13 isTokenValid 验证票据接口
14 GetUserAttributes 获取用户信息接口
getToken 获取票据接口
setToken 设置票据接口
15 GLO 全局退出
通过/失败
所有接口都有签名验证，自测时请测试签名。
