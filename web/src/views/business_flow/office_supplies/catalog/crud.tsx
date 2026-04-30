import {
	AddReq,
	DelReq,
	EditReq,
	CreateCrudOptionsProps,
	CreateCrudOptionsRet,
	dict,
} from '@fast-crud/fast-crud';
import { nextTick, ref } from 'vue';
import XEUtils from 'xe-utils';
import * as api from './api';
import { auth } from '/@/utils/authFunction';

const CATEGORY_DICT = [
	{ value: 10, label: '笔类' },
	{ value: 20, label: '本类' },
	{ value: 30, label: '桌面用品' },
	{ value: 40, label: '辅助用品' },
	{ value: 50, label: '财务用品' },
	{ value: 60, label: '文件档案管理类' },
	{ value: 70, label: '办公低耗品类' },
];

export const createCrudOptions = function ({
	crudExpose,
}: CreateCrudOptionsProps): CreateCrudOptionsRet {
	const pageRequest = async (query: any) => {
		return await api.GetList(query);
	};
	const editRequest = async ({ form, row }: EditReq) => {
		if (row.id) form.id = row.id;
		return await api.UpdateObj(form);
	};
	const delRequest = async ({ row }: DelReq) => {
		return await api.DelObj(row.id);
	};
	const addRequest = async ({ form }: AddReq) => {
		return await api.AddObj(form);
	};

	const selectedRows = ref<any[]>([]);
	const onSelectionChange = (changed: any) => {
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
			XEUtils.arrayEach(selected, (item) => {
				tableRef.toggleRowSelection(item, true);
			});
		});
	};

	return {
		selectedRows,
		crudOptions: {
			request: {
				pageRequest,
				addRequest,
				editRequest,
				delRequest,
			},
			actionbar: {
				buttons: {
					add: {
						show: auth('OfficeSupplyCatalog:Create'),
					},
				},
			},
			rowHandle: {
				fixed: 'right',
				width: 220,
				buttons: {
					view: {
						type: 'text',
						order: 1,
						show: auth('OfficeSupplyCatalog:Retrieve'),
					},
					edit: {
						type: 'text',
						order: 2,
						show: auth('OfficeSupplyCatalog:Update'),
					},
					remove: {
						type: 'text',
						order: 3,
						show: auth('OfficeSupplyCatalog:Delete'),
					},
				},
			},
			table: {
				onSelectionChange,
				onSortChange: toggleRowSelection,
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
				category: {
					title: '类别',
					type: 'dict-select',
					dict: dict({ data: CATEGORY_DICT }),
					search: { show: true },
					column: { minWidth: 120 },
					form: {
						rules: [{ required: true, message: '请选择类别' }],
					},
				},
				name: {
					title: '名称',
					type: 'input',
					search: {
						show: true,
						component: {
							props: { clearable: true },
							placeholder: '请输入名称',
						},
					},
					column: { minWidth: 140 },
					form: {
						rules: [{ required: true, message: '请输入名称' }],
					},
				},
				brand: {
					title: '品牌',
					type: 'input',
					search: {
						show: true,
						component: {
							props: { clearable: true },
							placeholder: '请输入品牌',
						},
					},
					column: { minWidth: 100 },
				},
				spec: {
					title: '规格型号',
					type: 'input',
					search: { show: false },
					column: { minWidth: 120 },
				},
				quantity: {
					title: '当前库存',
					type: 'number',
					search: { show: false },
					column: { minWidth: 100, sortable: 'custom' },
					form: {
						rules: [{ required: true, message: '请输入库存' }],
						value: 0,
					},
				},
				unit: {
					title: '单位',
					type: 'input',
					search: { show: false },
					column: { minWidth: 80 },
					form: {
						rules: [{ required: true, message: '请输入单位' }],
					},
				},
				safety_stock: {
					title: '安全库存下限',
					type: 'number',
					search: { show: false },
					column: { minWidth: 120 },
				},
				remark: {
					title: '备注',
					type: 'textarea',
					search: { show: false },
					column: { minWidth: 140, show: false },
					form: {
						component: { rows: 2 },
					},
				},
			},
		},
	};
};
