import {

	AddReq,

	CreateCrudOptionsProps,

	CreateCrudOptionsRet,

	DelReq,

	EditReq,

	dict,

} from '@fast-crud/fast-crud';

import * as api from './api';



const actionDictData = [

	{ label: '创建', value: 'create' },

	{ label: '发布', value: 'publish' },

	{ label: '撤回', value: 'revoke' },

	{ label: '归档', value: 'archive' },

	{ label: '删除', value: 'delete' },

];



/** 简易版：仅列表 + 查看；表单字段需参与「查看」展示，不能用 form.show: false */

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

						show: false,

					},

				},

			},

			rowHandle: {

				fixed: 'right',

				width: 80,

				buttons: {

					view: {

						type: 'text',

					},

					edit: {

						show: false,

					},

					remove: {

						show: false,

					},

				},

			},

			columns: {

				_index: {

					title: '序号',

					form: { show: false },

					column: {

						align: 'center',

						width: '70px',

						columnSetDisabled: true,

						formatter: (context) => {

							const index = context.index ?? 1;

							const pagination = crudExpose!.crudBinding.value.pagination;

							return (

								((pagination!.currentPage ?? 1) - 1) * pagination!.pageSize +

								index +

								1

							);

						},

					},

				},

				id: {

					title: 'ID',

					type: 'number',

					search: { show: false },

					column: { width: 90 },

					form: {

						disabled: true,

						component: { controlsPosition: 'right' },

					},

				},

				notice: {

					title: '通知ID',

					type: 'number',

					search: { show: true },

					column: { width: 120 },

					form: {

						disabled: true,

						component: { min: 1, controlsPosition: 'right' },

					},

				},

				notice_title: {

					title: '通知标题',

					type: 'text',

					search: { show: false },

					column: {

						minWidth: 180,

						showOverflowTooltip: true,

					},

					form: {

						disabled: true,

					},

				},

				action: {

					title: '操作类型',

					type: 'dict-select',

					search: { show: true },

					dict: dict({ data: actionDictData }),

					column: { width: 130 },

					form: {

						disabled: true,

						component: { clearable: false },

					},

				},

				operator_name: {

					title: '操作人',

					type: 'text',

					search: { show: false },

					column: { width: 140 },

					form: {

						disabled: true,

					},

				},

				detail: {

					title: '详情',

					type: 'textarea',

					search: { show: false },

					column: {

						minWidth: 220,

						showOverflowTooltip: true,

					},

					form: {

						disabled: true,

						component: {

							rows: 4,

							maxlength: 500,

							showWordLimit: true,

						},

					},

				},

				create_datetime: {

					title: '创建时间',

					type: 'text',

					search: { show: false },

					column: { width: 180 },

					form: {

						disabled: true,

					},

				},

			},

		},

	};

};

