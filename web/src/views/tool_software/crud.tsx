import * as api from './api';
import { uploadFileChunked, isUploadCancelled, UploadCancelledError } from './api';
import type { ChunkUploadProgress } from './api';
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

/**
 * 使用分片上传方式批量上传文件并附加到指定工具记录。
 * 每个文件独立走分片流程（断点续传 + 自动重试）。
 */
async function chunkedUploadFiles(
	files: File[],
	toolId: number | string,
	progressList: { value: ChunkUploadProgress[] },
	abortSignal?: AbortSignal
): Promise<number> {
	progressList.value = files.map((f) => ({
		fileName: f.name,
		percent: 0,
		loaded: 0,
		total: f.size,
		status: 'uploading' as const,
	}));

	let completedCount = 0;
	for (let i = 0; i < files.length; i++) {
		if (abortSignal?.aborted) {
			for (let j = i; j < files.length; j++) {
				if (progressList.value[j]?.status === 'uploading') {
					progressList.value[j] = {
						...progressList.value[j],
						status: 'cancelled',
						message: '已取消',
					};
				}
			}
			throw new UploadCancelledError();
		}

		const file = files[i];
		try {
			await uploadFileChunked(
				file,
				toolId,
				(p) => {
					progressList.value[i] = { ...p };
				},
				3,
				abortSignal
			);
			completedCount++;
		} catch (err: any) {
			if (!isUploadCancelled(err)) {
				progressList.value[i] = {
					...progressList.value[i],
					status: 'error',
					message: err?.message || '上传失败',
				};
			}
			throw err;
		}
	}
	return completedCount;
}

export const createCrudOptions = function ({
	crudExpose,
}: CreateCrudOptionsProps): CreateCrudOptionsRet {
	const uploadProgressList = ref<ChunkUploadProgress[]>([]);
	const uploadAbortController = ref<AbortController | null>(null);
	const isChunkUploading = ref(false);

	function beginChunkUpload() {
		uploadAbortController.value?.abort();
		uploadAbortController.value = new AbortController();
		isChunkUploading.value = true;
		return uploadAbortController.value;
	}

	function endChunkUpload() {
		uploadAbortController.value = null;
		isChunkUploading.value = false;
	}

	function cancelChunkedUpload() {
		uploadAbortController.value?.abort();
	}

	async function rollbackEmptyCreate(toolId: number | string, completedCount: number) {
		if (completedCount > 0) return;
		try {
			await api.DelObj(toolId);
		} catch {
			// 回滚失败不阻断取消流程
		}
	}

	const pageRequest = async (query: any) => {
		return await api.GetList(query);
	};

	const editRequest = async ({ form, row }: EditReq) => {
		form.id = row.id;
		const b = form.zip_bundle;
		const newFiles: File[] = b?.newFiles ?? [];
		const removed: number[] = b?.removedIds ?? [];

		if (removed.length) {
			await api.UpdateObjWithZip(form, [], removed);
		} else {
			await api.UpdateObjMeta(form);
		}

		if (newFiles.length) {
			const ac = beginChunkUpload();
			try {
				await chunkedUploadFiles(newFiles, row.id, uploadProgressList, ac.signal);
			} catch (err) {
				if (isUploadCancelled(err)) {
					ElMessage.info('已取消上传');
					return Promise.reject(err);
				}
				throw err;
			} finally {
				endChunkUpload();
				uploadProgressList.value = [];
			}
		}

		return {};
	};

	const delRequest = async ({ row }: DelReq) => {
		return await api.DelObj(row.id);
	};

	const addRequest = async ({ form }: AddReq) => {
		const files: File[] = form.zip_bundle?.newFiles ?? [];
		if (!files.length) {
			ElMessage.error('请至少上传一个 ZIP 文件');
			return Promise.reject(new Error('请至少上传一个 ZIP 文件'));
		}

		const metaData = api.pickMeta(form);
		(metaData as any).chunked_upload = '1';
		const metaRes = await api.CreateMeta(metaData);
		const toolId = metaRes.data?.id;
		if (!toolId) throw new Error('创建记录失败，未获取到 ID');

		const ac = beginChunkUpload();
		let completedCount = 0;
		try {
			completedCount = await chunkedUploadFiles(files, toolId, uploadProgressList, ac.signal);
		} catch (err) {
			if (isUploadCancelled(err)) {
				await rollbackEmptyCreate(toolId, completedCount);
				ElMessage.info('已取消上传');
				return Promise.reject(err);
			}
			await rollbackEmptyCreate(toolId, completedCount);
			throw err;
		} finally {
			endChunkUpload();
			uploadProgressList.value = [];
		}
		return metaRes;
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
		uploadProgressList,
		isChunkUploading,
		cancelChunkedUpload,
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
								auth('toolSoftwareManage:DownloadAll') &&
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
						rules: [{ required: true, message: '必填' }],
						component: { placeholder: '必填，唯一' },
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
					title: '安装包',
					column: { show: false },
					form: {
						show: true,
						col: { span: 24 },
						helper: '支持 zip/iso/7z/rar/tar.gz 等格式；可多选上传；编辑时可移除已有附件或继续追加',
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
