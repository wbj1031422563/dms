import { h } from 'vue';
import * as api from './api';
import { AddReq, DelReq, EditReq, CreateCrudOptionsProps, CreateCrudOptionsRet, dict } from '@fast-crud/fast-crud';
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
        width: 220,
        buttons: {
          view: { type: 'text', show: auth('ssoAppLink:Retrieve') },
          edit: { type: 'text', show: auth('ssoAppLink:Update') },
          remove: { type: 'text', show: auth('ssoAppLink:Delete') },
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
        url: {
          title: '跳转地址', type: 'input',
          column: { minWidth: 220 },
          form: { rules: [{ required: true, message: '请输入跳转地址' }], component: { placeholder: 'https://...' } },
        },
        iam_target_system_id: {
          title: '竹云应用编号', type: 'input',
          column: {
            minWidth: 120,
            cellRender: ({ row }: any) => row?.iam_target_system_id || '-',
          },
          form: {
            value: '',
            component: { placeholder: '目标系统在竹云注册的 appId，暂无可留空' },
            helper: '只作登记。首页是否走免密，由下方「接入方式」和「发布状态」决定',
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
          dict: dict({
            data: [
              { label: '普通链接', value: 'link' },
              { label: '竹云免密', value: 'iam' },
              { label: '经 OA', value: 'oa' },
            ],
          }),
          column: { width: 100 },
          form: {
            value: 'link',
            helper: '经 OA 的免密尚未对用户开放，首页仍直接打开跳转地址',
          },
        },
        release_state: {
          title: '发布状态', type: 'dict-select',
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
            helper: '可免密仅在接入方式为「竹云免密」时走中转页；建设中的卡片可见但不能点',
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
