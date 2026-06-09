					icon_image: {
						title: "自定义图标",
						type: "input",
						column: {
							width: 80,
							component: {
								name: "fs-image",
								style: { width: "48px", height: "48px", borderRadius: "8px", objectFit: "contain" },
							},
						},
						form: {
							col: { span: 24 },
							value: "",
							component: { show: false },
							helper: "点击上传图片（80×80 裁剪），优先于上方图标名显示",
						},
					},
import * as api from './api';
import { dict, PageQuery, AddReq, DelReq, EditReq, CreateCrudOptionsProps, CreateCrudOptionsRet } from '@fast-crud/fast-crud';
import { auth } from '/@/utils/authFunction';
import { ElMessage } from 'element-plus';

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
						show: auth('biReportManage:Create'),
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
						show: auth('biReportManage:Retrieve'),
					},
					authManage: {
						text: '授权管理',
						type: 'text',
						order: 2,
						show: auth('biReportManage:Update'),
						click: ({ row }: any) => context?.openAuthManage?.(row),
					},
					edit: {
						type: 'text',
						order: 3,
						show: auth('biReportManage:Update'),
					},
					remove: {
						iconRight: 'Delete',
						type: 'text',
						order: 4,
						show: auth('biReportManage:Delete'),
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
					title: "图标",
					type: "dict-select",
					dict: dict({ data: ICON_OPTIONS.map(n => ({ label: n, value: n })) }),
					column: { width: 130 },
					form: { value: "DataAnalysis", component: { placeholder: "选择图标", filterable: true } },
				},
				icon_image: {
					title: "自定义图标",
					type: "input",
					column: { width: 120 },
					form: {
						col: { span: 24 },
						value: "",
						component: { placeholder: "上传后自动填入图片路径" },
						helper: "上传图片优先显示；留空则使用上方图标名",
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
