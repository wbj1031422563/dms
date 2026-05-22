<script setup lang="ts">
import {computed} from "vue";

const props =  defineProps({
  modelValue: Object
})

const objData = computed(()=>{
  return props.modelValue
})

const filterStatus = (type: string) => {
  if(type==='create'){
    return '新增'
  }else if(type==='update'){
    return '修改'
  }else if(type==='delete'){
    return '删除'
  }
}

</script>

<template>
<div>
  <div class="operation-title">操作类型: <el-text class="operation-title" type="primary">{{filterStatus(objData.type)}} </el-text></div>
  <el-descriptions title="数据信息"  border  :column="2">
    <el-descriptions-item v-for="(value,key) in objData.form_data" :label="key">{{value?value:'-'}}</el-descriptions-item>
  </el-descriptions>
</div>
</template>

<style scoped lang="scss">
.operation-title{
  font-size: 1.2em;
  font-weight: bold;
  margin-bottom: 20px;
}
</style>