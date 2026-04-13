import * as api from './api';
import { dict, useCompute, PageQuery, AddReq, DelReq, EditReq, CreateCrudOptionsProps, CreateCrudOptionsRet } from '@fast-crud/fast-crud';
import tableSelector from '/@/components/tableSelector/index.vue';
import { shallowRef } from 'vue';
import manyToMany from '/@/components/manyToMany/index.vue';
import { auth } from '/@/utils/authFunction';

const { compute } = useCompute();

/** 查看/编辑弹窗里 form 与 row 可能不同步，统一取目标类型（兼容字符串） */
function targetTypeOf(ctx: { form?: any; row?: any }): number {
	const v = ctx.form?.target_type ?? ctx.row?.target_type;
	if (v === undefined || v === null || v === '') return -1;
	return Number(v);
}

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
						show: auth('aiAssistantManage:Create'),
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
						show: auth('aiAssistantManage:Retrieve'),
					},
					authManage: {
						text: '授权详情',
						type: 'text',
						order: 2,
						show: auth('aiAssistantManage:Update'),
						click: ({ row }: any) => context?.openAuthManage?.(row),
					},
					edit: {
						type: 'text',
						order: 3,
						show: auth('aiAssistantManage:Update'),
					},
					remove: {
						iconRight: 'Delete',
						type: 'text',
						order: 4,
						show: auth('aiAssistantManage:Delete'),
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
					title: '助手名称',
					search: { show: true },
					type: ['text', 'colspan'],
					column: { minWidth: 140 },
					form: {
						rules: [{ required: true, message: '必填项' }],
						component: { span: 24, placeholder: '请输入助手名称' },
					},
				},
				iframe_url: {
					title: '第三方地址',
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
							placeholder: 'https:// 开头的助手页面地址',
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
					// 表单用开关；FsDictSwitch 约定字典第一项为「开」、第二项为「关」，故 启用(1) 须排在首位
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
						itemProps: { class: 'ai-asst-form-control ai-asst-form-switch' },
						component: {
							span: 24,
							style: '--el-switch-on-color: var(--el-color-primary); --el-switch-off-color: var(--el-fill-color-dark)',
						},
					},
				},
				target_type: {
					title: '目标类型',
					type: ['dict-radio', 'colspan'],
					column: {
						minWidth: 120,
						formatter: (ctx: any) => {
							const labels: Record<number, string> = {
								0: '按用户',
								1: '按角色',
								2: '按部门',
								3: '全员（历史）',
							};
							const v = ctx.row?.target_type;
							return labels[v] ?? (v != null ? String(v) : '');
						},
					},
					// 与消息中心不同：助手授权不包含「通知公告」全员，避免误选；历史 target_type=3 仍可由后端解析
					dict: dict({
						data: [
							{ value: 0, label: '按用户' },
							{ value: 1, label: '按角色' },
							{ value: 2, label: '按部门' },
						],
					}),
					form: {
						itemProps: { class: 'ai-asst-form-control ai-asst-form-radio-group' },
						component: {
							span: 24,
							optionName: 'el-radio',
							optionProps: { border: true },
						},
						rules: [{ required: true, message: '必选项', trigger: ['blur', 'change'] }],
					},
				},
				auth_scope_summary: {
					title: '授权范围（只读）',
					type: 'textarea',
					column: {
						show: true,
						minWidth: 280,
						ellipsis: true,
					},
					form: {
						show: compute((ctx: any) => !!(ctx.form?.id ?? ctx.row?.id)),
						order: 1,
						component: { disabled: true, rows: 4, span: 24 },
					},
				},
				target_user: {
					title: '目标用户',
					search: { disabled: true },
					form: {
						show: compute((ctx: any) => targetTypeOf(ctx) === 0),
						component: {
							name: shallowRef(tableSelector),
							vModel: 'modelValue',
							displayLabel: compute((ctx: any) => ctx.form?.user_info ?? ctx.row?.user_info),
							tableConfig: {
								url: '/api/system/user/',
								label: 'name',
								value: 'id',
								isMultiple: true,
								columns: [
									{ prop: 'name', label: '用户名称', width: 120 },
									{ prop: 'phone', label: '用户电话', width: 120 },
								],
							},
						},
						rules: [{ required: true, message: '必填项' }],
					},
					column: {
						show: false,
						component: {
							name: shallowRef(manyToMany),
							vModel: 'modelValue',
							bindValue: compute((ctx: any) => ctx.row?.user_info ?? ctx.form?.user_info),
							displayLabel: 'name',
						},
					},
				},
				target_role: {
					title: '目标角色',
					search: { disabled: true },
					form: {
						show: compute((ctx: any) => targetTypeOf(ctx) === 1),
						component: {
							name: shallowRef(tableSelector),
							vModel: 'modelValue',
							displayLabel: compute((ctx: any) => ctx.form?.role_info ?? ctx.row?.role_info),
							tableConfig: {
								url: '/api/system/role/',
								label: 'name',
								value: 'id',
								isMultiple: true,
								columns: [
									{ prop: 'name', label: '角色名称' },
									{ prop: 'key', label: '权限标识' },
								],
							},
						},
						rules: [{ required: true, message: '必填项' }],
					},
					column: {
						show: false,
						component: {
							name: shallowRef(manyToMany),
							vModel: 'modelValue',
							bindValue: compute((ctx: any) => ctx.row?.role_info ?? ctx.form?.role_info),
							displayLabel: 'name',
						},
					},
				},
				target_dept: {
					title: '目标部门',
					search: { disabled: true },
					type: 'table-selector',
					form: {
						show: compute((ctx: any) => targetTypeOf(ctx) === 2),
						component: {
							name: shallowRef(tableSelector),
							vModel: 'modelValue',
							displayLabel: compute((ctx: any) => ctx.form?.dept_info ?? ctx.row?.dept_info),
							tableConfig: {
								url: '/api/system/dept/all_dept/',
								label: 'name',
								value: 'id',
								isTree: true,
								isMultiple: true,
								columns: [
									{ prop: 'name', label: '部门名称', width: 150 },
									{ prop: 'status_label', label: '状态' },
									{ prop: 'parent_name', label: '父级部门' },
								],
							},
						},
						rules: [{ required: true, message: '必填项' }],
					},
					column: {
						show: false,
						component: {
							name: shallowRef(manyToMany),
							vModel: 'modelValue',
							bindValue: compute((ctx: any) => ctx.row?.dept_info ?? ctx.form?.dept_info),
							displayLabel: 'name',
						},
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
