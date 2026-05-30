<template>
	<div class="office-supply-hub layout-padding">
		<div class="layout-padding-auto layout-padding-view">
			<el-page-header class="mb16" @back="goBack" content="办公耗材 — 选择业务入口" />
			<el-row :gutter="20">
				<el-col :xs="24" :sm="12">
					<el-card shadow="hover" class="entry-card" @click="goCatalog">
						<div class="entry-card__icon">
							<el-icon :size="40" color="var(--el-color-primary)"><Box /></el-icon>
						</div>
						<h3>耗材台账（管理）</h3>
						<p class="text-muted">维护类别、名称、库存等主数据，支持检索与批量操作。</p>
						<el-button type="primary" class="mt12">进入台账</el-button>
					</el-card>
				</el-col>
				<el-col :xs="24" :sm="12">
					<el-card shadow="hover" class="entry-card" @click="goRequisition">
						<div class="entry-card__icon">
							<el-icon :size="40" color="var(--el-color-success)"><Document /></el-icon>
						</div>
						<h3>领用申请（业务）</h3>
						<p class="text-muted">新建草稿、维护明细、提交审批；通过后由流程扣减库存。</p>
						<el-button type="success" class="mt12">进入领用</el-button>
					</el-card>
				</el-col>
			</el-row>
			<p class="tip mt20 text-muted">
				审批待办请使用系统「流程待办」菜单（dvadmin3-flow）。菜单与按钮权限请在后台按实际角色配置。
			</p>
		</div>
	</div>
</template>

<script lang="ts" setup name="officeSupplyHub">
import { useRouter } from 'vue-router';
import { Box, Document } from '@element-plus/icons-vue';
import { OFFICE_SUPPLY_CATALOG_PATH, OFFICE_SUPPLY_REQUISITION_PATH } from './routes';

const router = useRouter();

function goBack() {
	router.back();
}

function goCatalog() {
	router.push(OFFICE_SUPPLY_CATALOG_PATH);
}

function goRequisition() {
	router.push(OFFICE_SUPPLY_REQUISITION_PATH);
}
</script>

<style scoped>
.mb16 {
	margin-bottom: 16px;
}
.mt12 {
	margin-top: 12px;
}
.mt20 {
	margin-top: 20px;
}
.text-muted {
	color: var(--el-text-color-secondary);
	font-size: 14px;
	line-height: 1.6;
}
.tip {
	font-size: 13px;
}
.entry-card {
	cursor: pointer;
	transition: transform 0.15s ease;
	min-height: 200px;
}
.entry-card:hover {
	transform: translateY(-2px);
}
.entry-card h3 {
	margin: 12px 0 8px;
	font-size: 18px;
}
.entry-card__icon {
	margin-bottom: 8px;
}
</style>
