import * as api from './api';
import { dict, PageQuery, AddReq, DelReq, EditReq, CreateCrudOptionsProps, CreateCrudOptionsRet } from '@fast-crud/fast-crud';
import { auth } from '/@/utils/authFunction';

export const createCrudOptions = function ({
	context,
}: CreateCrudOptionsProps): CreateCrudOptionsRet {
	const activeType = () => (context?.activeType?.value ?? 'bi_report') as 'bi_report' | 'ai_assistant';

	const isAi = () => activeType() === 'ai_assistant';

	const pageRequest = async (query: PageQuery) => {
		// 请求时带上当前类型过滤
		(query as any).type = activeType();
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
		// 新建时自动写入类型
		form.type = activeType();
		return await api.AddObj(form);
	};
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
					add: {
						show: auth('biReportManage:Create') || auth('aiAssistantManage:Create'),
					},
				},
			},
			rowHandle: {
				fixed: 'right',
				width: 300,
				buttons: {
					view: {
						text: '查看',
						type: 'text',
						iconRight: 'View',
						order: 1,
						show: auth('biReportManage:Retrieve') || auth('aiAssistantManage:Retrieve'),
					},
					authManage: {
						text: '授权管理',
						type: 'text',
						order: 2,
						show: auth('biReportManage:Update') || auth('aiAssistantManage:AuthScope'),
						click: ({ row }: any) => context?.openAuthManage?.(row),
					},
					edit: {
						type: 'text',
						order: 3,
						show: auth('biReportManage:Update') || auth('aiAssistantManage:Update'),
					},
					remove: {
						iconRight: 'Delete',
						type: 'text',
						order: 4,
						show: auth('biReportManage:Delete') || auth('aiAssistantManage:Delete'),
					},
				},
			},
			columns: {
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
				type: {
					title: '类型',
					column: { show: false },
					form: { show: false, value: activeType() },
				},
				name: {
					title: isAi() ? '助手名称' : '报表名称',
					search: { show: true },
					type: ['text', 'colspan'],
					column: { minWidth: 140 },
					form: {
						rules: [{ required: true, message: '必填项' }],
						component: { span: 24, placeholder: isAi() ? '请输入助手名称' : '请输入报表名称' },
					},
				},
				iframe_url: {
					title: isAi() ? '第三方助手地址' : '第三方报表地址',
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
							placeholder: isAi() ? 'https:// 开头的助手页面地址' : 'https:// 开头的嵌入报表地址',
							rows: 4,
						},
					},
				},
				icon: {
					title: '图标',
					type: 'dict-select',
					column: { width: 120, show: isAi() },
					dict: dict({
						data: ['Link', 'ChatDotRound', 'Key', 'Download', 'Reading', 'Flag', 'Bell', 'Sunny',
							'DataAnalysis', 'Document', 'Setting', 'Monitor', 'Connection', 'OfficeBuilding',
							'Platform', 'Files', 'Postcard', 'Tickets', 'Notebook', 'Grid', 'Histogram',
							'TrendCharts', 'Management', 'User', 'List', 'Promotion', 'Van', 'Collection',
							'TakeawayBox', 'TopRight'].map(n => ({ label: n, value: n })),
					}),
					form: {
						show: isAi(),
						value: 'ChatDotRound',
						component: { placeholder: '选择图标', filterable: true },
						helper: '可选 Element Plus 图标名',
					},
				},
				icon_image: {
					title: '自定义图标',
					type: 'input',
					column: { width: 80, show: false },
					form: {
						show: isAi(),
						col: { span: 24 },
						component: { name: 'div', render() { return null; } },
						helper: '上传图片优先显示；留空则使用上方图标名',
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
						component: { name: 'fs-dict-switch' },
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
					form: { show: false },
				},
				target_role: {
					title: '目标角色',
					column: { show: false },
					form: { show: false },
				},
				target_dept: {
					title: '目标部门',
					column: { show: false },
					form: { show: false },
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
