import { request } from '/@/utils/service';

const BASE = '/api/sso_app_links';
const CAPABILITY_BASE = '/api/sso_capabilities';

export function GetList(query: any) {
  return request({ url: BASE + '/', method: 'get', params: query });
}

export function GetObj(id: number) {
  return request({ url: BASE + '/' + id + '/', method: 'get' });
}

export function AddObj(data: any) {
  return request({ url: BASE + '/', method: 'post', data });
}

export function UpdateObj(data: any) {
  return request({ url: BASE + '/' + data.id + '/', method: 'put', data });
}

export function DelObj(id: number) {
  return request({ url: BASE + '/' + id + '/', method: 'delete' });
}

export function BatchDelete(keys: number[]) {
  return request({ url: BASE + '/multiple_delete/', method: 'delete', data: keys });
}

/** 首页调用：获取已启用的快捷入口 */
export function getSsoAppLinksPublic() {
  return request({ url: BASE + '/public/', method: 'get' });
}

/** 拖拽排序：批量更新 sort 值 */
export function BatchUpdateSort(items: { id: number; sort: number }[]) {
  return request({ url: BASE + '/batch_sort/', method: 'put', data: { items } });
}

/** 上传自定义图标 */
export function UploadIcon(file: File) {
  const formData = new FormData();
  formData.append('file', file);
  return request({ url: BASE + '/upload_icon/', method: 'post', data: formData, headers: { 'Content-Type': 'multipart/form-data' } });
}

/** 登记真实链路验证通过，后端自动记录验证时间和人员 */
export function MarkVerified(id: number) {
  return request({ url: `${BASE}/${id}/mark-verified/`, method: 'post' });
}

/** 外部系统变更或链路失效时撤销验证状态 */
export function InvalidateVerification(id: number) {
  return request({ url: `${BASE}/${id}/invalidate-verification/`, method: 'post' });
}

/** 只检查登记册中的健康检查地址，不接受前端临时 URL */
export function CheckHealth(id: number) {
  return request({ url: `${BASE}/${id}/check-health/`, method: 'post' });
}

/** 只检查登记过的业务 API 地址，不携带业务凭证 */
export function CheckApi(id: number) {
  return request({ url: `${BASE}/${id}/check-api/`, method: 'post' });
}

/** SSO 管理中心低敏概览 */
export function GetManagementSummary() {
  return request({ url: `${BASE}/management-summary/`, method: 'get' });
}

/** 读取统一认证能力清单；只返回低敏配置状态，不触发 IAM/OA 网络探测 */
export function GetAuthConfig() {
  return request({ url: '/api/auth/config/', method: 'get' });
}

/** 获取 SSO 管理中心低敏运行状态，不返回连接串、密码、ticket 或异常详情 */
export function GetRuntimeStatus() {
  return request({ url: `${BASE}/runtime-status/`, method: 'get' });
}

/** 集成中心首版接入阶段；复用应用登记册，不探测外部系统 */
export function GetIntegrationSummary() {
  return request({ url: `${BASE}/integration-summary/`, method: 'get' });
}

/** 检查数据库应用登记与服务端 INTERNAL_SSO_TARGETS 是否对齐；不探测外部网络 */
export function GetSsoConfigConsistency() {
  return request({ url: `${BASE}/config-consistency/`, method: 'get' });
}

/** 获取当前用户可见的来源系统能力目录，不返回外部跳转地址或凭据。 */
export function GetSourceRegistry() {
  return request({ url: `${BASE}/source-registry/`, method: 'get' });
}

/** 获取 SSO 接入验证历史；只返回低敏检查项和结果摘要 */
export function GetVerificationRecords(appId?: number | '', environment?: 'test' | 'production' | '') {
  const params: Record<string, any> = { limit: 200 };
  if (appId) params.app_id = appId;
  if (environment) params.environment = environment;
  return request({
    url: `${BASE}/verification-records/`,
    method: 'get',
    params,
  });
}

/** 获取当前系统的新系统接入契约包；只返回低敏元数据和布尔配置状态 */
export function GetOnboardingPack(id: number) {
  return request({ url: `${BASE}/${id}/onboarding-pack/`, method: 'get' });
}

/** 执行 L0 配置检查或 L1 静态协议配置检查 */
export function ValidateRegistration(id: number, level: 'l0' | 'l1', environment = 'test') {
  return request({
    url: `${BASE}/${id}/validate-registration/`,
    method: 'post',
    data: { level, environment },
  });
}

/** 登记 L2/L3 人工验收结果 */
export function RecordVerification(id: number, data: {
  level: 'l2' | 'l3';
  result: 'pending' | 'passed' | 'failed';
  environment: 'test' | 'production';
  summary: string;
  evidence_url?: string;
  error_code?: string;
}) {
  return request({ url: `${BASE}/${id}/record-verification/`, method: 'post', data });
}

/** 获取子系统 API 能力登记列表。 */
export function GetCapabilities(query: Record<string, any> = {}) {
  return request({ url: `${CAPABILITY_BASE}/`, method: 'get', params: query });
}

/** 新增子系统 API 能力登记。 */
export function AddCapability(data: Record<string, any>) {
  return request({ url: `${CAPABILITY_BASE}/`, method: 'post', data });
}

/** 更新子系统 API 能力登记；更新核心定义会自动退回草稿。 */
export function UpdateCapability(data: Record<string, any>) {
  return request({ url: `${CAPABILITY_BASE}/${data.id}/`, method: 'put', data });
}

/** 删除能力登记（软删除）。 */
export function DeleteCapability(id: number) {
  return request({ url: `${CAPABILITY_BASE}/${id}/`, method: 'delete' });
}

/** 提交能力审核。 */
export function SubmitCapabilityReview(id: number) {
  return request({ url: `${CAPABILITY_BASE}/${id}/submit-review/`, method: 'post' });
}

/** 审核通过能力。 */
export function ApproveCapability(id: number, review_note = '') {
  return request({ url: `${CAPABILITY_BASE}/${id}/approve/`, method: 'post', data: { review_note } });
}

/** 驳回能力。 */
export function RejectCapability(id: number, review_note = '') {
  return request({ url: `${CAPABILITY_BASE}/${id}/reject/`, method: 'post', data: { review_note } });
}

/** 进入 Agent/MCP 运行时目录。 */
export function EnableCapability(id: number) {
  return request({ url: `${CAPABILITY_BASE}/${id}/enable/`, method: 'post' });
}

/** 从 Agent/MCP 运行时目录停用。 */
export function DisableCapability(id: number) {
  return request({ url: `${CAPABILITY_BASE}/${id}/disable/`, method: 'post' });
}

/** 管理员试调用已审核启用的 GET 只读能力；服务端会执行白名单、Schema、超时和审计。 */
export function ProbeCapability(id: number, argumentsValue: Record<string, unknown> = {}) {
  return request({ url: `${CAPABILITY_BASE}/${id}/probe/`, method: 'post', data: { arguments: argumentsValue } });
}

/** 获取已审核并启用的能力目录；当前只读，不执行 API。 */
export function GetCapabilityCatalog(query: Record<string, any> = {}) {
  return request({ url: `${CAPABILITY_BASE}/catalog/`, method: 'get', params: query });
}

/** 获取子系统 API 的脱敏调用审计记录。 */
export function GetCapabilityInvocations(query: Record<string, any> = {}) {
  return request({ url: `${CAPABILITY_BASE}/invocations/`, method: 'get', params: query });
}

const IAM_ROLE_BASE = '/api/iam/roles';

/** 获取 IAM 角色到 DMS 本地角色的映射。 */
export function GetIAMRoleMappings(query: Record<string, any> = {}) {
  return request({ url: `${IAM_ROLE_BASE}/mappings/role/`, method: 'get', params: query });
}

/** 创建 IAM 角色映射。 */
export function AddIAMRoleMapping(data: Record<string, any>) {
  return request({ url: `${IAM_ROLE_BASE}/mappings/role/`, method: 'post', data });
}

/** 更新 IAM 角色映射；当前使用完整 PUT，兼容旧版过滤器。 */
export function UpdateIAMRoleMapping(data: Record<string, any>) {
  return request({ url: `${IAM_ROLE_BASE}/mappings/role/${data.id}/`, method: 'put', data });
}

/** 获取 IAM 部门到 DMS 本地部门的映射。 */
export function GetIAMDeptMappings(query: Record<string, any> = {}) {
  return request({ url: `${IAM_ROLE_BASE}/mappings/dept/`, method: 'get', params: query });
}

/** 创建 IAM 部门映射。 */
export function AddIAMDeptMapping(data: Record<string, any>) {
  return request({ url: `${IAM_ROLE_BASE}/mappings/dept/`, method: 'post', data });
}

/** 更新 IAM 部门映射；当前使用完整 PUT，兼容旧版过滤器。 */
export function UpdateIAMDeptMapping(data: Record<string, any>) {
  return request({ url: `${IAM_ROLE_BASE}/mappings/dept/${data.id}/`, method: 'put', data });
}

/** 获取本地角色和部门下拉选项，不触发 IAM 请求。 */
export function GetLocalIAMOptions() {
  return Promise.all([
    request({ url: '/api/system/role/all_role/', method: 'get' }),
    request({ url: '/api/system/dept/all_dept/', method: 'get' }),
  ]);
}
