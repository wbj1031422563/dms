import { AddReq, CreateCrudOptionsProps, CreateCrudOptionsRet, DelReq, EditReq } from '@fast-crud/fast-crud';
import * as api from './api';

export const createCrudOptions = function ({ context }: CreateCrudOptionsProps): CreateCrudOptionsRet {
	const pageRequest = async (query: any) => {
		return await api.getVehicleList(query);
	};

	const addRequest = async ({ form }: AddReq) => {
		return await api.createVehicle(form);
	};

	const editRequest = async ({ form, row }: EditReq) => {
		form.id = row.id;
		return await api.updateVehicle(row.id, form);
	};

	const delRequest = async ({ row }: DelReq) => {
		return await api.deleteVehicle(row.id);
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
						click: () => context.openCreate(),
					},
				},
			},
			rowHandle: {
				fixed: 'right',
				width: 260,
				buttons: {
					view: {
						type: 'text',
						order: 1,
						click: ({ row }: any) => context.openView(row),
					},
					edit: {
						type: 'text',
						order: 2,
						click: ({ row }: any) => context.openEdit(row),
					},
					modules: {
						type: 'text',
						text: '模块参数',
						order: 3,
						click: ({ row }: any) => context.openModules(row),
					},
					remove: {
						type: 'text',
						order: 4,
					},
				},
			},
			columns: {
				search: {
					title: '关键字',
					type: 'input',
					search: {
						show: true,
						component: {
							placeholder: '产品类别/平台/机型/出场编号',
							clearable: true,
						},
					},
					column: { show: false },
					form: { show: false },
				},
				product_type: {
					title: '产品类别',
					type: 'input',
					column: { minWidth: 120 },
				},
				platform: {
					title: '平台',
					type: 'input',
					column: { minWidth: 120 },
				},
				model_type: {
					title: '机型',
					type: 'input',
					column: { minWidth: 120 },
				},
				dispatch_number: {
					title: '出场编号',
					type: 'input',
					column: { minWidth: 140 },
				},
				dimension: {
					title: '长*宽*高(m)',
					type: 'input',
					column: { minWidth: 140 },
				},
				weight: {
					title: '整机重量',
					type: 'input',
					column: { minWidth: 110 },
				},
				axle_load: {
					title: '前/后轴荷',
					type: 'input',
					column: { show: false },
				},
				wheel_load: {
					title: '前/后轮荷',
					type: 'input',
					column: { show: false },
				},
				center: {
					title: '质心参数',
					type: 'input',
					column: { show: false },
				},
				modules: {
					title: '模块参数',
					column: { show: false },
					form: { show: false },
				},
			},
		},
	};
};
