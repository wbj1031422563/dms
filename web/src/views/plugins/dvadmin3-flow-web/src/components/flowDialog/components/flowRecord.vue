<script setup lang="ts">

import {computed} from "vue";

const props = defineProps({
  status: Number,
  modelValue: Object
})

const objData = computed(() => {
  const v = props.modelValue
  return Array.isArray(v) ? v : []
})

const setTaskModeType = (type: string) => {
  const typeDict = {
    OR:'或签'
  }
  return typeDict[type]
}

const setIcon = (status:Number)=>{
  return status==1?'Check':'More'
}
const setType = (status:Number) => {
  return status==1?'success':'warning'
}

const auditStatusLabel = (status: number) => {
  const map: Record<number, string> = {
    0: '进行中',
    1: '通过',
    2: '驳回',
    3: '撤销',
  }
  return map[status] ?? '—'
}

const auditTagType = (status: number) => {
  if (status === 1) return 'success'
  if (status === 2) return 'danger'
  if (status === 3) return 'warning'
  return 'info'
}

</script>

<template>
  <div style="padding-left:10px ; ">
  <el-timeline>
    <el-timeline-item :timestamp="item.create_datetime" placement="top"  size="large" :icon="setIcon(item.nodeStatus)"  :type="setType(item.nodeStatus)"  v-for="item in objData">
      <el-card>
        <template #header>
          <div class="header-title">
            <span>{{item.nodeData.name}}</span>
          </div>
          <div style="margin-top: 5px" v-if="item.nodeData.node_type=='Approval'">
            <span>审批模式</span>
            <el-tag>{{setTaskModeType(item.nodeData.props.taskMode.type)}}</el-tag>
          </div>
        </template>
        <div v-if="item.nodeData.node_type=='Start'">
          <div>{{item.startUserName}}(发起流程)</div>
          <div v-if="item.auditUsers && item.auditUsers.length" class="flex flex-col gap-2 mt-2.5">
            <div v-for="(user, idx) in item.auditUsers" :key="idx" class="audit-line">
              <el-tag :type="auditTagType(user.status)">{{ user.name || '—' }}</el-tag>
              <span class="audit-meta">{{ auditStatusLabel(user.status) }}</span>
              <span v-if="user.create_datetime" class="audit-time">{{ user.create_datetime }}</span>
              <div class="audit-desc">
                意见：{{ (user.description && String(user.description).trim()) || '—' }}
              </div>
            </div>
          </div>
        </div>
        <div v-if="item.nodeData.node_type=='Approval'">
          <div class="flex justify-start gap-3">
            <div>审核人员({{item.preInfo.pre_user.length}}人):</div>
            <div v-for="user in item.preInfo.pre_user">
              <span>{{user.name}}</span>
            </div>
          </div>
          <div class="flex flex-col gap-2 mt-2.5">
            <div class="flex justify-start gap-3 flex-wrap items-start">
              <span>审核完成({{item.auditUsers.length}}人):</span>
            </div>
            <div v-for="(user, idx) in item.auditUsers" :key="idx" class="audit-line">
              <el-tag :type="auditTagType(user.status)">{{ user.name || '—' }}</el-tag>
              <span class="audit-meta">{{ auditStatusLabel(user.status) }}</span>
              <span v-if="user.create_datetime" class="audit-time">{{ user.create_datetime }}</span>
              <div class="audit-desc">
                意见：{{ (user.description && String(user.description).trim()) || '—' }}
              </div>
            </div>
          </div>
        </div>
        <div v-if="item.nodeData.node_type=='Cc'">
          <div class="flex justify-start gap-3 mt-2.5">
            <div>抄送({{item.nodeData.props.assignUser.length}}人):</div>
            <div v-for="user in item.nodeData.props.assignUser">
              <el-tag type="success">{{user.name}}</el-tag>
            </div>
          </div>
        </div>
      </el-card>
    </el-timeline-item>
<!--    <el-timeline-item timestamp="2024/12/12" placement="top"  size="large" icon="More" type="warning">-->
<!--      <el-card>-->
<!--        <template #header>-->
<!--          <div class="header-title">-->
<!--            <span>审核人</span>-->
<!--          </div>-->
<!--          <div>2人审批(会签)</div>-->
<!--        </template>-->
<!--        <div>-->
<!--          <div class="flex justify-start gap-3">-->
<!--            <div>-->
<!--              <el-tag type="success">猿小天(完成)</el-tag>-->
<!--            </div>-->
<!--          </div>-->
<!--        </div>-->
<!--      </el-card>-->
<!--    </el-timeline-item>-->
    <el-timeline-item v-if="props.status==0" timestamp="" placement="top"  size="large" icon="loading" type="warning">
      <div>
        进行中
      </div>
    </el-timeline-item>
    <el-timeline-item v-if="props.status==1" timestamp="" placement="top"  size="large" icon="check" type="success">
      <div>
        审批通过
      </div>
    </el-timeline-item>
  </el-timeline>
  </div>
</template>

<style scoped lang="less">
.header-title{
  font-size: 1.2em;
  color: #686868;
}
.audit-line {
  padding: 8px 0;
  border-bottom: 1px solid #f0f0f0;
  &:last-child {
    border-bottom: none;
  }
}
.audit-meta {
  margin-left: 8px;
  font-size: 13px;
  color: #909399;
}
.audit-time {
  margin-left: 8px;
  font-size: 12px;
  color: #c0c4cc;
}
.audit-desc {
  margin-top: 6px;
  font-size: 13px;
  color: #606266;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-word;
}
</style>