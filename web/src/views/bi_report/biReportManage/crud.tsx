import { h, shallowRef, ref } from 'vue';
import XEUtils from 'xe-utils';
import * as api from './api';
import { dict, useCompute, PageQuery, AddReq, DelReq, EditReq, CreateCrudOptionsProps, CreateCrudOptionsRet } from '@fast-crud/fast-crud';
import { auth } from '/@/utils/authFunction';
import { ElMessage, ElMessageBox } from 'element-plus';
import { getMediaURL } from '/@/utils/baseUrl';
import { successNotification, errorNotification } from '/@/utils/message';
import tableSelector from '/@/components/tableSelector/index.vue';

const { compute } = useCompute();

const ICON_OPTIONS = [
  'DataAnalysis', 'Histogram', 'TrendCharts', 'PieChart', 'Grid',
  'Document', 'Files', 'Notebook', 'Setting', 'Monitor', 'Platform',
  'Connection', 'Link', 'Flag', 'Promotion', 'Management',
];

export const createCrudOptions = function ({
	context,
}: CreateCrudOptionsProps): CreateCrudOptionsRet {
	const pageRequest = async (query: PageQuery) => {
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
		const tableData = context?.crudExpose?.getTableData() || [];
		const unChanged = tableData.filter((row: any) => !changed.includes(row));
		XEUtils.arrayEach(changed, (item: any) => {
			const ids = XEUtils.pluck(selectedRows.value, 'id');
			if (!ids.includes(item.id)) {
				selectedRows.value = XEUtils.union(selectedRows.value, [item]);
			}
		});
		XEUtils.arrayEach(unChanged, (unItem: any) => {
			selectedRows.value = XEUtils.remove(
				selectedRows.value,
				(item: any) => item.id !== unItem.id
			);
		});
	};

	const toggleRowSelection = () => {
		const tableRef = context?.crudExpose?.getBaseTableRef?.();
		const tableData = context?.crudExpose?.getTableData() || [];
		const selected = XEUtils.filter(tableData, (item: any) => {
			const ids = XEUtils.pluck(selectedRows.value, 'id');
			return ids.includes(item.id);
		});
		setTimeout(() => {
			XEUtils.arrayEach(selected, (item: any) => {
				tableRef?.toggleRowSelection?.(item, true);
			});
		}, 0);
	};

	const handlePush = async (row: any) => {
		if (!row?.id) return;
		try {
			await ElMessageBox.confirm(`确定推送「${row.name || row.id}」给全部授权用户？`, '推送确认', { type: 'warning' });
		} catch {
			return;
		}
		try {
			const res: any = await api.PushReport(row.id);
			successNotification(res?.msg || '推送成功');
			context?.crudExpose?.doRefresh?.();
		} catch (e: any) {
			errorNotification(e?.msg || e?.message || '推送失败');
		}
	};

	const handleRePush = async (row: any) => {
		if (!row?.id) return;
		if (row.status !== 1) {
			errorNotification('仅启用状态的报表可补推');
			return;
		}
		try {
			await ElMessageBox.confirm(`确定补推「${row.name || row.id}」给新增授权用户？`, '补推确认', { type: 'warning' });
		} catch {
			return;
		}
		try {
			const res: any = await api.RePushReport(row.id);
			successNotification(res?.msg || '补推成功');
			context?.crudExpose?.doRefresh?.();
		} catch (e: any) {
			errorNotification(e?.msg || e?.message || '补推失败');
		}
	};

	const batchPush = async () => {
		const enabledRows = selectedRows.value.filter((r: any) => r.status === 1);
		if (!enabledRows.length) {
			errorNotification('请先勾选至少一条已启用的报表');
			return;
		}
		try {
			await ElMessageBox.confirm(`确定批量推送选中的 ${enabledRows.length} 条已启用报表？`, '批量推送确认', { type: 'warning' });
		} catch {
			return;
		}
		try {
			const ids = XEUtils.pluck(enabledRows, 'id');
			const res: any = await api.BatchPush(ids);
			successNotification(res?.msg || '批量推送完成');
			selectedRows.value = [];
			context?.crudExpose?.doRefresh?.();
		} catch (e: any) {
			errorNotification(e?.msg || e?.message || '批量推送失败');
		}
	};

	const pushAuth = auth('biReportManage:Update') || auth('biReportManage:Push');

	return {
		crudOptions: {
			request: {
				pageRequest,
				addRequest,
				editRequest,
				delRequest,
			},
			actionbar: {
				buttons: {
					batchPush: {
						text: '批量推送',
						type: 'primary',
						icon: 'Promotion',
						show: pushAuth,
						click: batchPush,
					},
					add: {
						show: auth('biReportManage:Create'),
					},
				},
			},
			table: {
				rowKey: 'id',
				onSelectionChange,
				onRefreshed: () => toggleRowSelection(),
			},
			rowHandle: {
				fixed: 'right',
				width: 420,
				buttons: {
					view: {
						text: '查看',
						type: 'text',
						iconRight: 'View',
						order: 1,
						show: auth('biReportManage:Retrieve'),
					},
				authManage: {
					text: '授权管理',
					type: 'text',
					order: 2,
					show: auth('biReportManage:AuthScope') || auth('biReportManage:GrantAuth'),
					click: ({ row }: any) => context?.openAuthManage?.(row),
				},
				push: {
					text: '推送',
					type: 'text',
					iconRight: 'Promotion',
					order: 3,
					show: compute(({ row }: any) => row.status === 1 && pushAuth),
					click: ({ row }: any) => handlePush(row),
				},
				rePush: {
					text: '补推',
					type: 'text',
					iconRight: 'RefreshRight',
					order: 4,
					show: compute(({ row }: any) => row.status === 1 && pushAuth),
					click: ({ row }: any) => handleRePush(row),
				},
				edit: {
					type: 'text',
					order: 5,
					show: auth('biReportManage:Update'),
				},
				remove: {
					iconRight: 'Delete',
					type: 'text',
					order: 6,
					show: auth('biReportManage:Delete'),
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
						type: 'index',
						align: 'center',
						width: '70px',
						columnSetDisabled: true,
					},
				},
				id: {
					column: { show: false },
					form: { show: false },
				},
				name: {
					title: '报表名称',
					search: { show: true },
					type: ['text', 'colspan'],
					column: { minWidth: 140 },
					form: {
						rules: [{ required: true, message: '必填项' }],
						component: { span: 24, placeholder: '请输入报表名称' },
					},
				},
				iframe_url: {
					title: '第三方报表地址',
					column: {
						minWidth: 200,
						formatter: (ctx: any) => {
							const v = ctx.row?.iframe_url;
							if (!v) return '';
							return v.length > 48 ? v.slice(0, 48) + '…' : v;
						},
					},
					type: ['textarea', 'colspan'],
					form: {
						rules: [{ required: true, message: '必填项' }],
						component: {
							span: 24,
							placeholder: 'https:// 开头的嵌入报表地址',
							rows: 4,
						},
					},
				},
				sort: {
					title: '排序',
					type: 'number',
					column: { width: 90 },
					form: {
						value: 0,
						component: { min: 0 },
					},
				},
				status: {
					title: '状态',
					type: 'dict-switch',
					column: { width: 100 },
					dict: dict({
						data: [
							{ value: 1, label: '启用' },
							{ value: 0, label: '停用' },
						],
					}),
					form: {
						value: 1,
						itemProps: { class: 'bi-rpt-form-control bi-rpt-form-switch' },
						component: {
							span: 24,
							style: '--el-switch-on-color: var(--el-color-primary); --el-switch-off-color: var(--el-fill-color-dark)',
						},
					},
				},
				is_all: {
					title: '全员可见',
					type: 'dict-switch',
					column: {
						width: 100,
						component: {
							name: 'fs-dict-switch',
						},
					},
					dict: dict({
						data: [
							{ value: true, label: '是' },
							{ value: false, label: '否' },
						],
					}),
					form: { show: false },
				},
				auth_scope_summary: {
					title: '授权范围',
					type: 'textarea',
					column: {
						show: true,
						minWidth: 280,
						ellipsis: true,
					},
					form: { show: false },
				},
				creator_name: {
					title: '创建人',
					type: 'text',
					column: { minWidth: 100 },
					form: { show: false },
				},
				create_datetime: {
					title: '创建时间',
					type: 'datetime',
					column: { width: 170 },
					form: { show: false },
				},
			target_user: {
				title: '目标用户',
				column: { show: false },
				form: {
					value: [],
					itemProps: { class: 'bi-rpt-form-table-selector' },
					component: {
						span: 24,
						name: shallowRef(tableSelector),
						vModel: 'modelValue',
						displayLabel: compute(({ row }) => {
							return row?.user_info ?? null;
						}),
						tableConfig: {
							url: '/api/biReportManage/auth_options/users/',
							label: 'name',
							value: 'id',
							isMultiple: true,
							columns: [
								{ prop: 'name', label: '姓名', width: 110 },
								{ prop: 'username', label: '账号', minWidth: 120 },
								{ prop: 'dept_name', label: '部门', minWidth: 120 },
							],
						},
					},
				},
			},
			target_role: {
				title: '目标角色',
				column: { show: false },
				form: { show: false },
			},
			target_dept: {
				title: '目标部门',
				column: { show: false },
				form: {
					value: [],
					itemProps: { class: 'bi-rpt-form-table-selector' },
					component: {
						span: 24,
						name: shallowRef(tableSelector),
						vModel: 'modelValue',
						displayLabel: compute(({ row }) => {
							return row?.dept_info ?? null;
						}),
						tableConfig: {
							url: '/api/biReportManage/auth_options/depts/',
							label: 'name',
							value: 'id',
							isMultiple: true,
							columns: [
								{ prop: 'name', label: '部门名称', minWidth: 160 },
								{ prop: 'parent_name', label: '上级部门', minWidth: 120 },
							],
						},
					},
				},
			},
				tags: {
					title: '标签',
					column: { show: true, minWidth: 150 },
					type: ['textarea', 'colspan'],
					form: {
						component: { span: 24, rows: 2, placeholder: '["标签1", "标签2"]' },
						helper: 'JSON 数组格式',
					},
				},
				metadata: {
					title: '自定义属性',
					column: { show: true, minWidth: 180 },
					type: ['textarea', 'colspan'],
					form: {
						component: { span: 24, rows: 3, placeholder: '{"键": "值"}' },
						helper: 'JSON 对象格式',
					},
				},
				icon: {
					title: '图标',
					type: 'dict-select',
					dict: dict({ data: ICON_OPTIONS.map(n => ({ label: n, value: n })) }),
					column: { width: 130 },
					form: { value: 'DataAnalysis', component: { placeholder: '选择图标', filterable: true } },
				},
				icon_image: {
					title: '自定义图标',
					type: 'input',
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
						component: { show: false },
						helper: '点击上传图片（80×80 裁剪），优先于上方图标名显示',
					},
				},
				memo: {
					title: '备注',
					column: { show: true },
					type: ['textarea', 'colspan'],
					form: {
						component: { span: 24, rows: 3, placeholder: '选填' },
					},
				},
			},
		},
	};
};
