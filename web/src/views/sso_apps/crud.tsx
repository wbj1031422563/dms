import * as api from './api';
import { AddReq, DelReq, EditReq, CreateCrudOptionsProps, CreateCrudOptionsRet, dict } from '@fast-crud/fast-crud';
import { auth } from '/@/utils/authFunction';
import { ref, nextTick, h } from 'vue';
import XEUtils from 'xe-utils';

/** 可选图标列表（Element Plus 图标名） */
const ICON_OPTIONS = [
  'Link', 'ChatDotRound', 'Key', 'Download', 'Reading', 'Flag', 'Bell',
  'Sunny', 'DataAnalysis', 'Document', 'Setting', 'Monitor', 'Connection',
  'OfficeBuilding', 'Platform', 'Files', 'Postcard', 'Tickets', 'Notebook',
  'Grid', 'Histogram', 'TrendCharts', 'Management', 'User', 'List',
  'Promotion', 'Van', 'Collection', 'TakeawayBox', 'TopRight',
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

  // Drag-sort 拖拽排序
  const onDragSort = async ({ newRows }: { newRows: any[] }) => {
    const updates = newRows.map((row: any, idx: number) => ({ id: row.id, sort: idx + 1 }));
    try {
      await api.BatchUpdateSort(updates);
      crudExpose.doRefresh();
    } catch { /* ignore */ }
  };

  /** 磁贴预览——在表格中渲染一个迷你磁贴 */
  const tilePreviewRender = (scope: any) => {
    const row = scope.row;
    return h('a', {
      class: 'sso-preview-tile',
      style: {
        '--tile-accent': row.color || '#409EFF',
      },
      href: 'javascript:void(0)',
      title: row.name,
    }, [
      h('span', { class: 'sso-preview-tile-icon' }, [
        h('i', { class: 'el-icon', style: 'font-size:16px;color:' + (row.color || '#409EFF') }, ''),
      ]),
      h('span', { class: 'sso-preview-tile-name' }, row.name),
    ]);
  };

  return {
    selectedRows,
    crudOptions: {
      request: { pageRequest, addRequest, editRequest, delRequest },
      actionbar: {
        buttons: {
          add: { show: auth('ssoAppLink:Create') },
          // 拖拽排序说明
          // dragSortHint: { show: true },
        },
      },
      table: {
        rowKey: 'id',
        onSelectionChange,
        onRefreshed: () => toggleRowSelection(),
        // 拖拽排序
        dragSort: {
          handle: '.drag-handle',
          order: 'sort',
          onDragSort,
        },
      },
      rowHandle: {
        fixed: 'right',
        width: 220,
        buttons: {
          view: { type: 'text', show: auth('ssoAppLink:Retrieve') },
          edit: { type: 'text', show: auth('ssoAppLink:Update') },
          remove: { type: 'text', show: auth('ssoAppLink:Delete') },
          // 添加一个拖拽手柄列
        },
      },
      columns: {
        _selection: { title: '选择', form: { show: false }, column: { type: 'selection', align: 'center', width: '55px', columnSetDisabled: true } },
        _drag: {
          title: '', form: { show: false },
          column: { width: '35px', align: 'center', columnSetDisabled: true,
            // Render drag handle icon
            component: {
              name: 'span',
              render() { return h('i', { class: 'el-icon drag-handle', style: 'cursor:grab;color:#999' }, '⋮⋮' ) },
            },
          },
        },
        _index: { title: '序号', form: { show: false }, column: { type: 'index', align: 'center', width: '60px', columnSetDisabled: true } },
        _preview: {
          title: '磁贴预览', form: { show: false },
          column: {
            width: '160px',
            align: 'center',
            component: { name: 'div', render: tilePreviewRender },
          },
        },
        name: {
          title: '系统名称', type: 'input', search: { show: true },
          column: { minWidth: 130 },
          form: { rules: [{ required: true, message: '请输入系统名称' }], component: { placeholder: '系统名称' } },
        },
        url: {
          title: '跳转地址', type: 'input', search: { show: false },
          column: { minWidth: 200 },
          form: { rules: [{ required: true, message: '请输入跳转地址' }], component: { placeholder: 'https://...' } },
        },
        icon: {
          title: '图标', type: 'dict-select',
          dict: dict({ data: ICON_OPTIONS.map(n => ({ label: n, value: n })) }),
          column: { width: 120 },
          form: { value: 'Link', component: { placeholder: '选择图标', filterable: true }, helper: '可选 30 种 Element Plus 图标' },
        },
        color: {
          title: '主题色', type: 'input',
          column: { width: 90, show: false },
          form: {
            value: '#409EFF',
            component: {
              name: 'el-color-picker',
              showAlpha: false,
              predefine: ['#409EFF', '#67C23A', '#E6A23C', '#F56C6C', '#8B5CF6', '#909399', '#FF9800', '#00BCD4'],
            },
          },
        },
        
      icon_image: {
        title: '自定义图标', type: 'input',
        column: { width: 80, show: false },
        form: {
          col: { span: 24 },
          component: {
            name: 'div',
            render() { return null; },
          },
          helper: '上传图片优先显示；留空则使用上方图标名',
        },
      },
      sort: {
          title: '排序', type: 'number',
          column: { width: 70 },
          form: { value: 1, component: { min: 0 } },
        },
        is_enabled: {
          title: '启用', type: 'dict-select',
          dict: dict({ data: [{ label: '是', value: true, color: '#67C23A' }, { label: '否', value: false, color: '#F56C6C' }] }),
          search: { show: true },
          column: { width: 70 },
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
