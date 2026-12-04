import { h } from 'vue';
import * as api from './api';
import { AddReq, DelReq, EditReq, CreateCrudOptionsProps, CreateCrudOptionsRet, dict, useCompute } from '@fast-crud/fast-crud';
import { ElMessage } from 'element-plus';
import { auth } from '/@/utils/authFunction';
import { ref, nextTick } from 'vue';
import XEUtils from 'xe-utils';
import { getMediaURL } from '/@/utils/baseUrl';

const ICON_OPTIONS = [
  'Link', 'ChatDotRound', 'Key', 'Download', 'Reading', 'Flag', 'Bell',
  'Sunny', 'DataAnalysis', 'Document', 'Setting', 'Monitor', 'Connection',
  'OfficeBuilding', 'Platform', 'Files', 'Postcard', 'Tickets', 'Notebook',
  'Grid', 'Histogram', 'TrendCharts', 'Management', 'User', 'List',
  'Promotion', 'Van', 'Collection', 'TakeawayBox',
];

export const createCrudOptions = function ({ crudExpose }: CreateCrudOptionsProps): CreateCrudOptionsRet {
  const { compute } = useCompute();
  const pageRequest = async (query: any) => await api.GetList(query);
  const editRequest = async ({ form, row }: EditReq) => { form.id = row.id; return await api.UpdateObj(form); };
  const delRequest = async ({ row }: DelReq) => await api.DelObj(row.id);
  const addRequest = async ({ form }: AddReq) => await api.AddObj(form);

  const selectedRows = ref<any[]>([]);
  const onSelectionChange = (changed: any[]) => {
    const tableData = crudExpose.getTableData();
    const unChanged = tableData.filter((row: any) => !changed.includes(row));
    XEUtils.arrayEach(changed, (item: any) => {
      const ids = XEUtils.pluck(selectedRows.value, 'id');
      if (!ids.includes(item.id)) selectedRows.value = XEUtils.union(selectedRows.value, [item]);
    });
    XEUtils.arrayEach(unChanged, (unItem: any) => {
      selectedRows.value = XEUtils.remove(selectedRows.value, (item: any) => item.id !== unItem.id);
    });
  };
  const toggleRowSelection = () => {
    const tableRef = crudExpose.getBaseTableRef();
    const tableData = crudExpose.getTableData();
    const selected = XEUtils.filter(tableData, (item: any) => {
      const ids = XEUtils.pluck(selectedRows.value, 'id');
      return ids.includes(item.id);
    });
    nextTick(() => XEUtils.arrayEach(selected, (item: any) => tableRef.toggleRowSelection(item, true)));
  };

  return {
    selectedRows,
    crudOptions: {
      request: { pageRequest, addRequest, editRequest, delRequest },
      actionbar: {
        buttons: {
          add: { show: auth('ssoAppLink:Create') },
        },
      },
      table: {
        rowKey: 'id',
        onSelectionChange,
        onRefreshed: () => toggleRowSelection(),
      },
      rowHandle: {
        fixed: 'right',
        width: 300,
        buttons: {
          view: { type: 'text', show: auth('ssoAppLink:Retrieve') },
          edit: { type: 'text', show: auth('ssoAppLink:Update') },
          remove: { type: 'text', show: auth('ssoAppLink:Delete') },
          verify: {
            text: '验证通过',
            type: 'text',
            show: compute((ctx: any) => auth('ssoAppLink:Update') && ctx.row?.verification_status !== 'verified') as any,
            click: async ({ row }: any) => {
              await api.MarkVerified(row.id);
              ElMessage.success('已登记为真实链路验证通过');
              crudExpose.doRefresh();
            },
          },
          invalidate: {
            text: '撤销验证',
            type: 'text',
            show: compute((ctx: any) => auth('ssoAppLink:Update') && ctx.row?.verification_status === 'verified') as any,
            click: async ({ row }: any) => {
              const res: any = await api.InvalidateVerification(row.id);
              ElMessage.warning(res?.msg || '已撤销验证状态');
              crudExpose.doRefresh();
            },
          },
          health: {
            text: '检查健康',
            type: 'text',
            show: compute((ctx: any) => auth('ssoAppLink:Update') && !!ctx.row?.health_check_url) as any,
            click: async ({ row }: any) => {
              if (!String(row?.health_check_url || '').trim()) {
                ElMessage.warning('请先在编辑中登记健康检查地址');
                return;
              }
              const res: any = await api.CheckHealth(row.id);
              const status = res?.data?.health_status || 'unknown';
              const message = res?.data?.last_health_message || res?.msg || '健康检查完成';
              if (status === 'healthy') ElMessage.success(message);
              else ElMessage.warning(message);
              crudExpose.doRefresh();
            },
          },
          api: {
            text: '检查 API',
            type: 'text',
            show: compute((ctx: any) => auth('ssoAppLink:Update') && !!ctx.row?.api_base_url) as any,
            click: async ({ row }: any) => {
              const res: any = await api.CheckApi(row.id);
              const status = res?.data?.api_status || 'unknown';
              const message = res?.data?.last_api_message || res?.msg || 'API 检查完成';
              if (status === 'available') ElMessage.success(message);
              else if (status === 'unauthorized') ElMessage.warning(`API 可达但需要授权：${message}`);
              else ElMessage.warning(message);
              crudExpose.doRefresh();
            },
          },
        },
      },
      columns: {
        _selection: {
          title: '选择', form: { show: false },
          column: { type: 'selection', align: 'center', width: '55px', columnSetDisabled: true },
        },
        _index: {
          title: '序号', form: { show: false },
          column: { type: 'index', align: 'center', width: '70px', columnSetDisabled: true },
        },
        name: {
          title: '系统名称', type: 'input', search: { show: true },
          column: { minWidth: 140 },
          form: { rules: [{ required: true, message: '请输入系统名称' }], component: { placeholder: '系统名称' } },
        },
        system_code: {
          title: '系统标识', type: 'input',
          search: { show: true },
          column: { minWidth: 120 },
          form: {
            component: { placeholder: '如研发试验平台，保持稳定且唯一' },
            helper: '用于接入登记、日志和后续健康检查，不建议频繁修改',
          },
        },
        url: {
          title: '跳转地址', type: 'input',
          column: { minWidth: 220 },
          form: { rules: [{ required: true, message: '请输入跳转地址' }], component: { placeholder: 'https://...' } },
        },
        api_base_url: {
          title: '业务 API 地址', type: 'input',
          column: { show: false },
          form: { value: '', component: { placeholder: 'https://.../api，可选；供适配器或 Agent 使用' }, helper: '与浏览器跳转地址分开登记，后续数据适配和 Agent 调用使用此地址' },
        },
        api_status: {
          title: 'API 状态', type: 'dict-select',
          search: { show: true },
          dict: dict({
            data: [
              { label: '未检查', value: 'unknown', color: '#909399' },
              { label: '可访问', value: 'available', color: '#67C23A' },
              { label: '需要授权', value: 'unauthorized', color: '#E6A23C' },
              { label: '不可用', value: 'unavailable', color: '#F56C6C' },
            ],
          }),
          column: { width: 95 },
          form: { show: false },
        },
        last_api_checked_at: {
          title: '最近 API 检查', type: 'datetime',
          column: { width: 170 },
          form: { show: false },
        },
        last_api_message: {
          title: 'API 检查摘要', type: 'text',
          column: { minWidth: 150 },
          form: { show: false },
        },
        logout_url: {
          title: '退出地址', type: 'input',
          column: { show: false },
          form: { value: '', component: { placeholder: 'https://.../logout，可选' } },
        },
        deployment_topology: {
          title: '部署拓扑', type: 'dict-select',
          dict: dict({
            data: [
              { label: '同服务器/同主机', value: 'same_host' },
              { label: '跨服务器可联通', value: 'reachable_network' },
              { label: '跨网络或外部系统', value: 'external_network' },
              { label: '待确认', value: 'unknown' },
            ],
          }),
          column: { width: 120 },
          form: { value: 'unknown', helper: '用于判断服务间 API、反向代理和网络白名单配置' },
        },
        user_master_source: {
          title: '用户主数据来源', type: 'dict-select',
          dict: dict({
            data: [
              { label: 'DMS 门户', value: 'dms' },
              { label: 'IAM/OA 认证中心', value: 'provider' },
              { label: '子系统本地', value: 'target' },
            ],
          }),
          column: { width: 125 },
          form: { value: 'dms', helper: '推荐 DMS 为主数据源；目标系统保留本地映射和业务角色' },
        },
        version: {
          title: '系统版本', type: 'input',
          column: { width: 100 },
          form: { value: '', component: { placeholder: '例如 v1.2.0' } },
        },
        integration_contract_version: {
          title: '接入契约版本', type: 'input',
          column: { show: false },
          form: { value: 'sso-onboarding-v1', component: { placeholder: 'sso-onboarding-v1' }, helper: '用于子系统接入模板和接口兼容追踪' },
        },
        iam_target_system_id: {
		  title: '认证目标标识', type: 'input',
          column: {
            minWidth: 120,
            cellRender: ({ row }: any) => row?.iam_target_system_id || '-',
          },
		  form: {
            value: '',
            component: { placeholder: '竹云 appId，或 internal:sys_x' },
            helper: '竹云免密填写 appId；同服务器自研子系统推荐填写 internal:<系统标识>，由 DMS 内部票据中心统一签发一次性票据',
          },
        },
        scene_group: {
          title: '场景分组', type: 'dict-select',
          dict: dict({
            data: [
              { label: '项目', value: 'project' },
              { label: '试验', value: 'test' },
              { label: '数据', value: 'data' },
              { label: '质量', value: 'quality' },
              { label: '知识', value: 'knowledge' },
              { label: '办公', value: 'office' },
              { label: '未分类', value: 'other' },
            ],
          }),
          column: { width: 90 },
          form: { value: 'other' },
        },
        access_mode: {
          title: '接入方式', type: 'dict-select',
          search: { show: true },
          dict: dict({
            data: [
              { label: '普通链接', value: 'link' },
              { label: '竹云免密', value: 'iam' },
              { label: '经 OA', value: 'oa' },
              { label: 'DMS 内部票据（推荐）', value: 'internal' },
            ],
          }),
          column: { width: 100 },
          form: {
            value: 'link',
            helper: '同服务器自研系统优先使用 DMS 内部票据；经 OA 的免密需完成真实链路验证',
          },
        },
        release_state: {
          title: '发布状态', type: 'dict-select',
          search: { show: true },
          dict: dict({
            data: [
              { label: '仅链接', value: 'link' },
              { label: '可免密', value: 'sso' },
              { label: '建设中', value: 'building' },
            ],
          }),
          column: { width: 90 },
          form: {
            value: 'link',
            helper: '可免密仅在 IAM 或 DMS 内部票据完成生产 L2 后走中转页；建设中的卡片可见但不能点',
          },
        },
        scope_type: {
          title: '可见范围', type: 'dict-select',
          dict: dict({
            data: [
              { label: '全员', value: 3 },
              { label: '按部门', value: 2 },
              { label: '按角色', value: 1 },
            ],
          }),
          column: { width: 90 },
          form: {
            value: 3,
            helper: '与通知的接收范围同一套规则。选上级部门时，其下级科室人员也能看见',
          },
        },
        target_dept: {
          title: '可见部门', type: 'dict-tree',
          dict: dict({
            isTree: true,
            url: '/api/system/dept/all_dept/',
            value: 'id',
            label: 'name',
          }),
          column: { show: false },
          form: {
            value: [],
            component: {
              filterable: true,
              multiple: true,
              placeholder: '按部门可见时选择',
              clearable: true,
              collapseTags: true,
              maxCollapseTags: 2,
              props: { checkStrictly: true, props: { value: 'id', label: 'name' } },
            },
          },
        },
        target_role: {
          title: '可见角色', type: 'dict-select',
          dict: dict({
            url: '/api/system/role/all_role/',
            value: 'id',
            label: 'name',
          }),
          column: { show: false },
          form: {
            value: [],
            component: { multiple: true, filterable: true, placeholder: '按角色可见时选择' },
          },
        },
        owner_name: {
          title: '负责人', type: 'input',
          column: { width: 100 },
          form: { value: '', component: { placeholder: '出问题找谁' } },
        },
        owner_department: {
          title: '责任部门', type: 'input',
          column: { show: false },
          form: { value: '', component: { placeholder: '系统维护或业务责任部门' } },
        },
        vendor_name: {
          title: '厂商/维护方', type: 'input',
          column: { show: false },
          form: { value: '', component: { placeholder: '外部厂商或内部维护团队' } },
        },
        oa_app_id: {
          title: 'OA 应用标识', type: 'input',
          column: { show: false },
          form: { value: '', component: { placeholder: '仅 OA 系统填写，不填写密钥' } },
        },
        getticket_url: {
          title: 'Ticket 地址', type: 'input',
          column: { show: false },
          form: { value: '', component: { placeholder: 'OA 异构系统接收/验证 Ticket 地址' } },
        },
        health_check_url: {
          title: '健康检查地址', type: 'input',
          column: { show: false },
          form: { value: '', component: { placeholder: '可选，仅登记受控地址' } },
        },
        health_status: {
          title: '健康状态', type: 'dict-select',
          search: { show: true },
          dict: dict({
            data: [
              { label: '未检查', value: 'unknown', color: '#909399' },
              { label: '正常', value: 'healthy', color: '#67C23A' },
              { label: '异常', value: 'unhealthy', color: '#F56C6C' },
            ],
          }),
          column: { width: 90 },
          form: { show: false },
        },
        last_health_checked_at: {
          title: '最近健康检查', type: 'datetime',
          column: { width: 170 },
          form: { show: false },
        },
        last_health_message: {
          title: '检查摘要', type: 'text',
          column: { minWidth: 150 },
          form: { show: false },
        },
        verification_status: {
          title: '验证状态', type: 'dict-select',
          search: { show: true },
          dict: dict({
            data: [
              { label: '未验证', value: 'unverified' },
              { label: '联调中', value: 'testing' },
              { label: '已验证', value: 'verified', color: '#67C23A' },
              { label: '已失效', value: 'expired', color: '#F56C6C' },
            ],
          }),
          column: { width: 90 },
          form: { show: false },
        },
        last_verified_at: {
          title: '最近验证时间', type: 'datetime',
          column: { width: 170 },
          form: { show: false },
        },
        last_verified_by: {
          title: '最近验证人', type: 'input',
          column: { show: false },
          form: { value: '', component: { placeholder: '验证人姓名或账号' } },
        },
        icon: {
          title: '图标', type: 'dict-select',
          dict: dict({ data: ICON_OPTIONS.map(n => ({ label: n, value: n })) }),
          column: { width: 130 },
          form: { value: 'Link', component: { placeholder: '选择图标', filterable: true } },
        },
        icon_image: {
          title: '自定义图标', type: 'input',
          column: {
            width: 80,
            align: 'center',
            cellRender: ({ row }: any) => {
              const url = (row?.icon_image || '').trim();
              if (!url) return '-';
              return h('img', {
                src: getMediaURL(url),
                style: 'width:48px;height:48px;border-radius:8px;object-fit:contain;',
                alt: '',
              });
            },
          },
          form: {
            col: { span: 24 },
            value: '',
            component: { placeholder: '上传后自动填入图片路径' },
            helper: '上传图片优先显示；留空则使用上方图标名',
          },
        },
        color: {
          title: '主题色', type: 'input',
          column: { width: 90 },
          form: {
            value: '#409EFF',
            component: {
              name: 'el-color-picker',
              showAlpha: false,
              predefine: ['#409EFF', '#67C23A', '#E6A23C', '#F56C6C', '#8B5CF6', '#909399', '#FF9800', '#00BCD4'],
            },
          },
        },
        sort: {
          title: '排序', type: 'number',
          column: { width: 80 },
          form: { value: 1, component: { min: 0 } },
        },
        is_enabled: {
          title: '启用', type: 'dict-select',
          dict: dict({ data: [{ label: '是', value: true, color: '#67C23A' }, { label: '否', value: false, color: '#F56C6C' }] }),
          search: { show: true },
          column: { width: 80 },
          form: { value: true },
        },
        description: { title: '描述', type: 'input', column: { show: false }, form: { show: false } },
        create_datetime: { title: '创建时间', type: 'datetime', column: { width: 170 }, form: { show: false } },
        update_datetime: { title: '更新时间', type: 'datetime', column: { width: 170 }, form: { show: false } },
        creator_name: { title: '创建人', type: 'text', column: { minWidth: 100 }, form: { show: false } },
      },
    },
  };
};
