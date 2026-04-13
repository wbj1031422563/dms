import * as api from './api';
import { ElMessage } from 'element-plus';
import { nextTick, ref } from 'vue';
import XEUtils from 'xe-utils';
import {
	AddReq,
	DelReq,
	EditReq,
	CreateCrudOptionsProps,
	CreateCrudOptionsRet,
	dict,
	compute,
} from '@fast-crud/fast-crud';
import ZipUpload from './ZipUpload.vue';
import { auth } from '/@/utils/authFunction';

export const createCrudOptions = function ({
	crudExpose,
}: CreateCrudOptionsProps): CreateCrudOptionsRet {
	const pageRequest = async (query: any) => {
		return await api.GetList(query);
	};
	const editRequest = async ({ form, row }: EditReq) => {
		form.id = row.id;
		const b = form.zip_bundle;
		const newFiles = b?.newFiles ?? [];
		const removed = b?.removedIds ?? [];
		if (newFiles.length || removed.length) {
			return await api.UpdateObjWithZip(form, newFiles, removed);
		}
		return await api.UpdateObjMeta(form);
	};
	const delRequest = async ({ row }: DelReq) => {
		return await api.DelObj(row.id);
	};
	const addRequest = async ({ form }: AddReq) => {
		const files = form.zip_bundle?.newFiles ?? [];
		if (!files.length) {
			ElMessage.error('请至少上传一个 ZIP 文件');
			return Promise.reject(new Error('请至少上传一个 ZIP 文件'));
		}
		return await api.AddObj(form, files);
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
						show: auth('toolSoftwareManage:Create'),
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
				width: 300,
				buttons: {
					view: {
						type: 'text',
						order: 1,
						show: auth('toolSoftwareManage:Retrieve'),
					},
					edit: {
						type: 'text',
						order: 2,
						show: auth('toolSoftwareManage:Update'),
					},
					remove: {
						type: 'text',
						order: 3,
						show: auth('toolSoftwareManage:Delete'),
					},
					download: {
						text: '下载全部',
						type: 'primary',
						order: 0,
						show: compute(
							(ctx) =>
								!!(ctx.row?.download_url || (ctx.row?.files && ctx.row.files.length))
						) as any,
						click: async ({ row }: any) => {
							const files = row.files || [];
							if (files.length <= 1) {
								const u =
									row.download_url ||
									files[0]?.file_url ||
									files[0]?.download_url;
								if (u) window.open(u, '_blank');
								return;
							}
							try {
								const res = await api.DownloadToolAllBundle(row.id);
								const ct = (res.headers['content-type'] || '').toLowerCase();
								if (ct.includes('application/json')) {
									const text = await (res.data as Blob).text();
									let msg = '下载失败';
									try {
										const j = JSON.parse(text);
										msg = j.msg || msg;
									} catch {
										// ignore
									}
									ElMessage.error(msg);
									return;
								}
								let fileName = `${row.name || 'tool'}_${row.version || ''}_all.zip`.replace(
									/\s+/g,
									'_'
								);
								const cd = res.headers['content-disposition'];
								if (cd) {
									const m = cd.match(/filename\*=UTF-8''([^;\s]+)|filename="?([^";]+)"?/i);
									if (m) {
										try {
											fileName = decodeURIComponent(
												(m[1] || m[2] || fileName).replace(/['"]/g, '')
											);
										} catch {
											fileName = (m[2] || fileName).replace(/['"]/g, '');
										}
									}
								}
								const blob = new Blob([res.data]);
								const elink = document.createElement('a');
								elink.download = fileName;
								elink.style.display = 'none';
								elink.href = URL.createObjectURL(blob);
								document.body.appendChild(elink);
								elink.click();
								URL.revokeObjectURL(elink.href);
								document.body.removeChild(elink);
							} catch (e: any) {
								const resp = e?.response;
								if (resp?.data instanceof Blob) {
									try {
										const text = await resp.data.text();
										const j = JSON.parse(text);
										ElMessage.error(j.msg || '下载失败');
										return;
									} catch {
										// ignore
									}
								}
								ElMessage.error(e?.message || '下载失败');
							}
						},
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
					title: 'ID',
					column: { width: 80, show: false },
					form: { show: false },
				},
				name: {
					title: '工具名称',
					type: 'input',
					search: { show: true },
					column: { minWidth: 140 },
					form: {
						rules: [{ required: true, message: '必填' }],
						component: { placeholder: '请输入工具名称' },
					},
				},
				code: {
					title: '业务编码',
					type: 'input',
					search: { show: true },
					column: { minWidth: 120 },
					form: {
						component: { placeholder: '可选，唯一' },
					},
				},
				version: {
					title: '版本号',
					type: 'input',
					search: { show: true },
					column: { width: 110 },
					form: {
						rules: [{ required: true, message: '必填' }],
						component: { placeholder: '如 1.0.0' },
					},
				},
				status: {
					title: '状态',
					type: 'dict-select',
					dict: dict({
						data: [
							{ label: '下架', value: 0, color: 'info' },
							{ label: '上架', value: 1, color: 'success' },
						],
					}),
					search: { show: true },
					column: { width: 100 },
					form: {
						component: { optionName: 'label' },
					},
				},
				sort: {
					title: '排序',
					type: 'number',
					column: { width: 80 },
					form: {
						value: 0,
						component: { min: 0 },
					},
				},
				memo: {
					title: '说明',
					type: 'textarea',
					column: { minWidth: 160 },
					form: {
						col: { span: 24 },
						component: {
							rows: 3,
							placeholder: '工具说明',
						},
					},
				},
				description: {
					title: '描述',
					type: 'input',
					column: { show: false },
					form: {
						show: false,
					},
				},
				zip_bundle: {
					title: 'ZIP 包',
					column: { show: false },
					form: {
						show: true,
						col: { span: 24 },
						helper: '可多选上传；编辑时可移除已有附件或继续追加',
						valueBuilder({ row }: any) {
							return {
								newFiles: [] as File[],
								removedIds: [] as number[],
								existingFiles: row?.files ? [...row.files] : [],
							};
						},
						component: {
							name: ZipUpload,
							vModel: 'modelValue',
						},
					},
				},
				files: {
					title: '附件',
					type: 'text',
					column: {
						minWidth: 200,
						formatter: (ctx: any) => {
							const fs = ctx.row?.files;
							if (!fs?.length) return '-';
							return fs.map((f: any) => f.file_name || `附件#${f.id}`).join('、');
						},
					},
					form: { show: false },
				},
				download_url: {
					title: '下载链接',
					type: 'text',
					column: {
						minWidth: 200,
						show: false,
					},
					form: { show: false },
				},
				create_datetime: {
					title: '创建时间',
					type: 'datetime',
					column: { width: 170 },
					form: { show: false },
				},
				update_datetime: {
					title: '更新时间',
					type: 'datetime',
					column: { width: 170 },
					form: { show: false },
				},
				creator_name: {
					title: '创建人',
					type: 'text',
					column: { minWidth: 100 },
					form: { show: false },
				},
			},
		},
	};
};
