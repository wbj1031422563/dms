import * as api from './api';
import { ElMessageBox } from 'element-plus';
import { nextTick, ref } from 'vue';
import XEUtils from 'xe-utils';
import {
  UserPageQuery,
  AddReq,
  DelReq,
  EditReq,
  CrudExpose,
  CrudOptions,
  CreateCrudOptionsProps,
  CreateCrudOptionsRet,
  dict,
  compute
} from '@fast-crud/fast-crud';
import fileSelector from '/@/components/fileSelector/index.vue';
import { getBaseURL } from '/@/utils/baseUrl';
import { successMessage } from '/@/utils/message';
import { auth } from '/@/utils/authFunction';

export const createCrudOptions = function ({ crudExpose, context }: CreateCrudOptionsProps): CreateCrudOptionsRet {
  const pageRequest = async (query: UserPageQuery) => {
    return await api.GetList(query);
  };
  const editRequest = async ({ form, row }: EditReq) => {
    form.id = row.id;
    return await api.UpdateObj(form);
  };
  const delRequest = async ({ row }: DelReq) => {
    return await api.DelObj(row.id);
  };
  const addRequest = async ({ form }: AddReq) => {
    return await api.AddObj(form);
  };
  const selectedRows = ref<any[]>([]);

  const onSelectionChange = (changed: any[]) => {
    const tableData = crudExpose.getTableData();
    const unChanged = tableData.filter((row: any) => !changed.includes(row));
    XEUtils.arrayEach(changed, (item: any) => {
      const ids = XEUtils.pluck(selectedRows.value, 'id');
      if (!ids.includes(item.id)) {
        selectedRows.value = XEUtils.union(selectedRows.value, [item]);
      }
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

    nextTick(() => {
      XEUtils.arrayEach(selected, (item: any) => {
        tableRef.toggleRowSelection(item, true);
      });
    });
  };

  const batchDelete = async () => {
    const keys = XEUtils.pluck(selectedRows.value, 'id');
    if (!keys.length) return;
    await ElMessageBox.confirm(`确定删除选中的 ${keys.length} 条记录吗？`, '批量删除', {
      type: 'warning',
    });
    await api.BatchDelete(keys);
    selectedRows.value = [];
    successMessage('删除成功');
    crudExpose.doRefresh();
  };

  return {
    crudOptions: {
      actionbar: {
        buttons: {
          batchDelete: {
            text: '批量删除',
            type: 'danger',
            icon: 'Delete',
            show: auth('file:BatchDelete'),
            click: batchDelete,
          },
          add: {
            show: true,
            click: () => context.openAddHandle?.()
          },
        },
      },
      request: {
        pageRequest,
        addRequest,
        editRequest,
        delRequest,
      },
      tabs: {
        show: true,
        name: 'file_type',
        type: '',
        options: [
          { value: 0, label: '图片' },
          { value: 1, label: '视频' },
          { value: 2, label: '音频' },
          { value: 3, label: '其他' },
        ]
      },
      table: {
        rowKey: 'id',
        onSelectionChange,
        onRefreshed: () => toggleRowSelection(),
      },
      rowHandle: {
        fixed: 'right',
        width: 100,
        buttons: {
          view: {
            show: false,
          },
          edit: {
            show: false,
          },
          remove: {
            show:auth('file:Delete'),
            iconRight: 'Delete',
            type: 'text',
          },
        },
      },
      columns: {
        _selection: {
          title: '选择',
          form: { show: false },
          column: {
            type: 'selection',
            align: 'center',
            width: '55px',
            columnSetDisabled: true,
          },
        },
        _index: {
          title: '序号',
          form: { show: false },
          column: {
            //type: 'index',
            align: 'center',
            width: '70px',
            columnSetDisabled: true, //禁止在列设置中选择
            formatter: (context) => {
              //计算序号,你可以自定义计算规则，此处为翻页累加
              let index = context.index ?? 1;
              let pagination = crudExpose!.crudBinding.value.pagination;
              return ((pagination!.currentPage ?? 1) - 1) * pagination!.pageSize + index + 1;
            },
          },
        },
        search: {
          title: '关键词',
          column: {
            show: false,
          },
          search: {
            show: true,
            component: {
              props: {
                clearable: true,
              },
              placeholder: '请输入关键词',
            },
          },
          form: {
            show: false,
            component: {
              props: {
                clearable: true,
              },
            },
          },
        },
        name: {
          title: '文件名称',
          search: {
            show: true,
          },
          type: 'input',
          column: {
            minWidth: 200,
          },
          form: {
            component: {
              placeholder: '请输入文件名称',
              clearable: true
            },
          },
        },
        preview: {
          title: '预览',
          column: {
            minWidth: 120,
            align: 'center'
          },
          form: {
            show: false
          }
        },
        url: {
          title: '文件地址',
          type: 'file-uploader',
          search: {
            disabled: true,
          },
          column: {
            minWidth: 360,
            component: {
                async buildUrl(value: any) {
                    return getBaseURL(value);
                    }
                ,
                // 用于表格中展示“内部存储路径”，而不是默认的文件名后缀
                // value 可能是完整可访问URL，也可能是后端返回的相对路径，因此这里做字符串兼容提取
                getFileName(value: any) {
                  const s = String(value ?? '').split('?')[0].split('#')[0];
                  const markers = ['media/attachments/', 'media/files/', 'attachments/', 'files/', 'media/', 'dlct/'];
                  let bestIdx = Infinity;
                  for (const m of markers) {
                    const idx = s.indexOf(m);
                    if (idx >= 0 && idx < bestIdx) bestIdx = idx;
                  }
                  if (bestIdx !== Infinity) return s.substring(bestIdx);
                  const lastSlash = s.lastIndexOf('/');
                  return lastSlash >= 0 ? s.substring(lastSlash + 1) : s;
                }
            }
          },
        },
        md5sum: {
          title: '文件MD5',
          search: {
            disabled: true,
          },
          column: {
            minWidth: 300,
          },
          form: {
            disabled: false
          },
        },
        mime_type: {
          title: '文件类型',
          type: 'input',
          form: {
            show: false,
          },
          column: {
            minWidth: 160
          }
        },
        file_type: {
          title: '文件类型',
          type: 'dict-select',
          dict: dict({
            data: [
              { label: '图片', value: 0, color: 'success' },
              { label: '视频', value: 1, color: 'warning' },
              { label: '音频', value: 2, color: 'danger' },
              { label: '其他', value: 3, color: 'primary' },
            ]
          }),
          column: {
            show: false
          },
          search: {
            show: true
          },
          form: {
            show: false,
            component: {
              placeholder: '请选择文件类型'
            }
          }
        },
        size: {
          title: '文件大小',
          column: {
            minWidth: 120
          },
          form: {
            show: false
          }
        },
        upload_method: {
          title: '上传方式',
          type: 'dict-select',
          dict: dict({
            data: [
              { label: '默认上传', value: 0, color: 'primary' },
              { label: '文件选择器上传', value: 1, color: 'warning' },
            ]
          }),
          column: {
            minWidth: 140
          },
          search: {
            show: true
          }
        },
        creator_name: {
          title: '创建人',
          column: {
            minWidth: 140
          },
          form: {
            show: false
          }
        },
        creator: {
          title: '创建人ID',
          column: {
            show: false
          },
          search: {
            show: false
          },
          form: {
            show: false
          }
        },
        create_datetime: {
          title: '创建时间',
          column: {
            minWidth: 160
          },
          form: {
            show: false
          }
        },
        // fileselectortest: {
        //   title: '文件选择器测试',
        //   type: 'file-selector',
        //   column: {
        //     minWidth: 200
        //   },
        //   form: {
        //     component: {
        //       name: fileSelector,
        //       vModel: 'modelValue',
        //       tabsShow: 0b1111,
        //       itemSize: 100,
        //       multiple: true,
        //       selectable: true,
        //       showInput: true,
        //       inputType: 'image',
        //       valueKey: 'url',
        //     }
        //   }
        // }
      },
    },
  };
};
