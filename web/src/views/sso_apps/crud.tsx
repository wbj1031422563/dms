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
          title: 'IAM目标系统ID', type: 'input',
          column: {
            minWidth: 110,
            cellRender: ({ row }: any) => (row?.iam_target_system_id ? '已启用' : '-'),
          },
          form: {
            value: '',
            component: { placeholder: '填写任意非空值即启用（如目标系统名）' },
            helper: '非空 = 点卡片先走 SSO 中转页（刷新 IAM 票据后跳转）；留空 = 直接打开跳转地址',
          },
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
