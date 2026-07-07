import * as api from './api';
import { EditReq, DelReq, CreateCrudOptionsProps, CreateCrudOptionsRet, dict } from '@fast-crud/fast-crud';
import { auth } from '/@/utils/authFunction';
import { ElMessage, ElMessageBox } from 'element-plus';

const TYPE_DICT = [
	{ label: '功能异常', value: 'bug', color: '#F56C6C' },
	{ label: '功能建议', value: 'feature', color: '#409EFF' },
	{ label: '使用咨询', value: 'question', color: '#E6A23C' },
	{ label: '其他', value: 'other', color: '#909399' },
];

const STATUS_DICT = [
	{ label: '待处理', value: 'pending', color: '#E6A23C' },
	{ label: '处理中', value: 'processing', color: '#409EFF' },
	{ label: '已解决', value: 'resolved', color: '#67C23A' },
	{ label: '已关闭', value: 'closed', color: '#909399' },
];

export const createCrudOptions = function ({ crudExpose }: CreateCrudOptionsProps): CreateCrudOptionsRet {
	const pageRequest = async (query: any) => await api.GetList(query);
	const editRequest = async ({ form, row }: EditReq) => {
		form.id = row.id;
		return await api.UpdateObj(form);
	};
	const delRequest = async ({ row }: DelReq) => await api.DelObj(row.id);

	return {
		crudOptions: {
			request: { pageRequest, editRequest, delRequest },
			actionbar: { buttons: { add: { show: false } } },
			rowHandle: {
				fixed: 'right',
				width: 240,
				buttons: {
					view: { type: 'text', show: auth('feedbackManage:Retrieve') },
					edit: { type: 'text', show: auth('feedbackManage:Update') },
					remove: { type: 'text', show: auth('feedbackManage:Delete') },
					resolve: {
						text: '标记解决',
						type: 'text',
						show: auth('feedbackManage:Resolve'),
						click: async ({ row }: any) => {
							if (row.status === 'resolved' || row.status === 'closed') {
								ElMessage.info('该反馈已处理完毕');
								return;
							}
							const { value } = await ElMessageBox.prompt('可填写处理说明（选填）', '标记为已解决', {
								confirmButtonText: '确定',
								cancelButtonText: '取消',
								inputType: 'textarea',
							}).catch(() => ({ value: null }));
							if (value === null) return;
							await api.ResolveFeedback(row.id, value || undefined);
							ElMessage.success('已标记为已解决');
							crudExpose.doRefresh();
						},
					},
				},
			},
			form: {
				col: { span: 24 },
				labelWidth: '100px',
				wrapper: { is: 'el-drawer', props: { size: '520px' } },
			},
			columns: {
				_index: {
					title: '序号',
					form: { show: false },
					column: { type: 'index', align: 'center', width: '70px', columnSetDisabled: true },
				},
				feedback_type: {
					title: '类型',
					type: 'dict-select',
					dict: dict({ data: TYPE_DICT }),
					search: { show: true },
					column: { width: 100 },
					form: { show: false },
				},
				title: {
					title: '标题',
					type: 'text',
					search: { show: true },
					column: { minWidth: 160 },
					form: { show: false },
				},
				content: {
					title: '问题描述',
					type: 'textarea',
					column: { minWidth: 200, showOverflowTooltip: true },
					form: { show: false },
				},
				attachments: {
					title: '截图附件',
					type: 'text',
					column: {
						width: 90,
						align: 'center',
						formatter: (ctx: any) => {
							const list = ctx.row?.attachments;
							if (!Array.isArray(list) || !list.length) return '-';
							return `${list.length} 张`;
						},
					},
					form: {
						col: { span: 24 },
						component: { name: 'div' },
					},
				},
				status: {
					title: '状态',
					type: 'dict-select',
					dict: dict({ data: STATUS_DICT }),
					search: { show: true },
					column: { width: 100 },
					form: {
						component: { placeholder: '处理状态' },
					},
				},
				creator_name: {
					title: '提交人',
					type: 'input',
					search: {
						show: true,
						component: { placeholder: '请输入提交人姓名/账号', clearable: true },
					},
					column: { width: 100 },
					form: { show: false },
				},
				page_url: {
					title: '页面地址',
					type: 'text',
					column: { minWidth: 180, showOverflowTooltip: true },
					form: { show: false },
				},
				browser_info: {
					title: '浏览器',
					type: 'text',
					column: { show: false },
					form: { show: false },
				},
				reply: {
					title: '处理回复',
					type: 'textarea',
					column: { minWidth: 160, showOverflowTooltip: true },
					form: {
						component: { rows: 4, placeholder: '填写给用户的处理说明' },
					},
				},
				handler_name: {
					title: '处理人',
					type: 'input',
					search: {
						show: true,
						component: { placeholder: '请输入处理人姓名/账号', clearable: true },
					},
					column: { width: 100 },
					form: { show: false },
				},
				create_datetime: {
					title: '提交时间',
					type: 'datetime',
					column: { width: 170 },
					form: { show: false },
				},
				resolved_at: {
					title: '解决时间',
					type: 'datetime',
					column: { width: 170 },
					form: { show: false },
				},
			},
		},
	};
};
