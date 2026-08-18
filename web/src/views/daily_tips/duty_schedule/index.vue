<template>
  <div class="duty-schedule-page">
    <header class="page-header">
      <h2 class="page-title">领导值班排班管理</h2>
      <div class="header-actions">
        <el-button type="primary" @click="openAddDialog()">新增排班</el-button>
        <el-button @click="openBulkDialog()">批量导入</el-button>
        <el-radio-group v-model="viewMode" size="small" style="margin-left:12px">
          <el-radio-button value="calendar">日历视图</el-radio-button>
          <el-radio-button value="list">列表视图</el-radio-button>
        </el-radio-group>
      </div>
    </header>

    <!-- 值班要求 -->
    <el-collapse v-model="requirementOpen" class="requirement-collapse" v-if="viewMode === 'calendar'">
      <el-collapse-item title="值班要求" name="req">
        <template #title>
          <div class="requirement-title-bar">
            <el-icon><InfoFilled /></el-icon>
            <span>值班要求</span>
            <el-tag v-if="requirementContent" size="small" type="success" style="margin-left:8px">已配置</el-tag>
            <el-tag v-else size="small" type="info" style="margin-left:8px">暂无</el-tag>
          </div>
        </template>
        <div v-if="!editingRequirement" class="requirement-content">
          <div v-if="requirementContent" style="white-space:pre-wrap;">{{ requirementContent }}</div>
          <el-text v-else type="info">暂无值班要求，点击编辑按钮添加</el-text>
          <el-button text type="primary" size="small" @click.stop="startEditRequirement" style="margin-top:8px">
            <el-icon><Edit /></el-icon> 编辑
          </el-button>
        </div>
        <div v-else class="requirement-edit">
          <el-input v-model="requirementDraft" type="textarea" :rows="4" placeholder="请输入值班要求，如：&#10;1. 值班期间保持电话畅通&#10;2. 值班时间 8:00-17:00&#10;3. 遇紧急情况及时上报" />
          <div style="margin-top:8px;display:flex;gap:8px">
            <el-button type="primary" size="small" :loading="savingRequirement" @click.stop="saveRequirement">保存</el-button>
            <el-button size="small" @click.stop="cancelEditRequirement">取消</el-button>
          </div>
        </div>
      </el-collapse-item>
    </el-collapse>

    <!-- 日历视图 -->
    <div v-if="viewMode === 'calendar'" class="calendar-wrap">
      <div class="calendar-toolbar">
        <el-button-group>
          <el-button @click="prevMonth"><el-icon><ArrowLeft /></el-icon></el-button>
          <el-button @click="nextMonth"><el-icon><ArrowRight /></el-icon></el-button>
        </el-button-group>
        <el-date-picker
          v-model="pickerMonth"
          type="month"
          value-format="YYYY-MM"
          format="YYYY年 M月"
          :clearable="false"
          @change="onPickerChange"
          style="width:160px"
        />
        <el-button text @click="goToday">今天</el-button>
      </div>
      <el-calendar v-model="selectedDate" :key="currentYear + '-' + currentMonth">
        <template #date-cell="{ data }">
          <div
            class="cal-day"
            :class="{
              'is-today': isToday(data.date),
              'has-duty': getDaySchedules(data.date).length > 0,
              'is-weekend': lunarCache[dateKey(data.date)]?.isWeekend && !lunarCache[dateKey(data.date)]?.holiday,
              'is-holiday': lunarCache[dateKey(data.date)]?.isOff,
              'is-workday': lunarCache[dateKey(data.date)]?.isWorkday,
            }"
            @click="onDateClick(data.date)"
          >
            <div class="cal-day-top">
              <span class="cal-day-num">{{ data.date.getDate() }}</span>
              <span v-if="lunarCache[dateKey(data.date)]?.isOff" class="cal-holiday-tag">
                {{ lunarCache[dateKey(data.date)].holiday }}
              </span>
              <span v-else-if="lunarCache[dateKey(data.date)]?.isWorkday" class="cal-workday-tag">
                {{ lunarCache[dateKey(data.date)].holiday }}<span style="font-size:9px">补班</span>
              </span>
              <span v-else class="cal-lunar">{{ lunarCache[dateKey(data.date)]?.lunarDay }}</span>
            </div>
            <template v-if="getDaySchedules(data.date).length">
              <span
                v-for="s in getDaySchedules(data.date)"
                :key="s.id"
                class="cal-duty-tag"
                :class="'tag-' + (s.duty_type || 'leader')"
              >
                {{ s.leader_name }}
              </span>
            </template>
            <span v-if="lunarCache[dateKey(data.date)]?.jieQi" class="cal-jieqi">
              {{ lunarCache[dateKey(data.date)].jieQi }}
            </span>
          </div>
        </template>
      </el-calendar>

      <!-- 选中日期的详情 -->
      <div v-if="selectedDaySchedules.length" class="day-detail-panel">
        <div class="day-detail-header">
          <h4>{{ selectedDateStr }} 值班安排</h4>
          <el-button type="primary" size="small" @click="openAddDialog(selectedDate)">新增排班</el-button>
        </div>
        <div v-for="s in selectedDaySchedules" :key="s.id" class="duty-item">
          <div class="duty-info">
            <strong>{{ s.leader_name }}</strong>
            <span v-if="s.leader_title" class="duty-title">{{ s.leader_title }}</span>
            <el-tag size="small" :type="s.duty_type === 'holiday' ? 'warning' : 'primary'">
              {{ s.duty_type_label || s.duty_type }}
            </el-tag>
            <el-tag size="small" type="info">{{ s.time_slot_label || s.time_slot }}</el-tag>
            <span v-if="s.remark" class="duty-remark">{{ s.remark }}</span>
          </div>
          <div class="duty-actions">
            <el-button text size="small" @click="openEditDialog(s)">编辑</el-button>
            <el-button text size="small" type="danger" @click="handleDelete(s)">删除</el-button>
          </div>
        </div>
      </div>
      <div v-else class="day-detail-panel day-empty" @click="openAddDialog(selectedDate)">
        <el-text type="info">{{ selectedDateStr }} 暂无排班</el-text>
        <el-button type="primary" size="small" style="margin-top:8px">新增排班</el-button>
      </div>
    </div>

    <!-- 列表视图 -->
    <div v-else class="list-wrap">
      <el-form :inline="true" class="query-bar">
        <el-form-item label="月份">
          <el-date-picker v-model="listMonth" type="month" value-format="YYYY-MM" @change="fetchList" />
        </el-form-item>
        <el-form-item label="关键词">
          <el-input v-model="listKeyword" placeholder="姓名/职务" clearable @keyup.enter="fetchList" style="width:200px" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="fetchList">查询</el-button>
          <el-button type="success" plain @click="handleBatchPush">批量推送提醒</el-button>
        </el-form-item>
      </el-form>
      <el-table :data="listData" stripe v-loading="listLoading">
        <el-table-column prop="duty_date" label="日期" width="120" />
        <el-table-column prop="leader_name" label="值班人员" width="120" />
        <el-table-column prop="leader_title" label="职务" width="140" />
        <el-table-column label="类型" width="100">
          <template #default="{ row }"><el-tag size="small">{{ row.duty_type_label }}</el-tag></template>
        </el-table-column>
        <el-table-column label="时段" width="80">
          <template #default="{ row }"><el-tag size="small" type="info">{{ row.time_slot_label }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="remark" label="备注" min-width="160" show-overflow-tooltip />
        <el-table-column label="关联用户" width="100">
          <template #default="{ row }">{{ row.user ? '#' + row.user : '-' }}</template>
        </el-table-column>
        <el-table-column label="推送状态" width="100">
          <template #default="{ row }">
            <el-tag v-if="row.push_status === 'pushed'" size="small" type="success">已推送</el-tag>
            <el-tag v-else-if="!row.user" size="small" type="info">未关联</el-tag>
            <el-tag v-else size="small" type="warning">待推送</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button text size="small" @click="openEditDialog(row)">编辑</el-button>
            <el-button
              v-if="row.user && row.push_status !== 'pushed'"
              text
              size="small"
              type="primary"
              @click="handlePush(row)"
            >
              推送
            </el-button>
            <el-button text size="small" type="danger" @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <!-- 新增/编辑弹窗 -->
    <el-dialog v-model="dialogVisible" :title="editingId ? '编辑排班' : '新增排班'" width="520px">
      <el-form :model="form" label-width="100px">
        <el-form-item label="值班日期" required>
          <el-date-picker v-model="form.duty_date" type="date" value-format="YYYY-MM-DD" style="width:100%" />
        </el-form-item>
        <el-form-item label="值班人员" required>
          <el-select
            v-model="selectedUser"
            filterable
            remote
            allow-create
            reserve-keyword
            default-first-option
            placeholder="搜索系统用户或直接输入姓名"
            :remote-method="searchUsers"
            :loading="userSearchLoading"
            style="width:100%"
            @change="onUserSelect"
          >
            <el-option
              v-for="u in userOptions"
              :key="u.id"
              :label="u.name + ' (' + u.username + ')'"
              :value="u.id"
            />
          </el-select>
          <div v-if="form.user" style="margin-top:4px;font-size:12px;color:#67c23a">
            已关联用户 #{{ form.user }}，首页将推送个人值班提醒
          </div>
        </el-form-item>
        <el-form-item label="职务">
          <el-input v-model="form.leader_title" placeholder="自动填充，可手动修改" />
        </el-form-item>
        <el-form-item label="联系电话">
          <el-input v-model="form.leader_phone" placeholder="自动填充，可手动修改" />
        </el-form-item>
        <el-form-item label="值班类型">
          <el-select v-model="form.duty_type" style="width:100%" filterable allow-create default-first-option>
            <el-option
              v-for="opt in dutyTypeOptions"
              :key="opt.value"
              :label="opt.label"
              :value="opt.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.remark" type="textarea" :rows="2" placeholder="值班注意事项" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>

    <!-- 批量导入弹窗 -->
    <el-dialog v-model="bulkVisible" title="批量导入排班" width="640px">
      <el-alert type="info" show-icon :closable="false" style="margin-bottom:12px"
        title="每行一条：日期,姓名,职务,类型,时段,备注  示例：2026-08-01,张三,主任,leader,all_day" />
      <el-input v-model="bulkText" type="textarea" :rows="10"
        placeholder="2026-08-01,张三,主任,leader,all_day&#10;2026-08-02,李四,副主任,leader,all_day" />
      <template #footer>
        <el-button @click="bulkVisible = false">取消</el-button>
        <el-button type="primary" :loading="bulkSaving" @click="handleBulkSave">导入</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script lang="ts" setup>
import { ref, computed, onMounted } from 'vue';
import { ArrowLeft, ArrowRight, InfoFilled, Edit } from '@element-plus/icons-vue';
import { ElMessage, ElMessageBox } from 'element-plus';
import * as api from './api';
import { Lunar, HolidayUtil } from 'lunar-javascript';
import { request } from '/@/utils/service';

const dayMap: Record<number, string> = { 0: '日', 1: '一', 2: '二', 3: '三', 4: '四', 5: '五', 6: '六' };

const viewMode = ref('calendar');
const selectedDate = ref(new Date());
const currentYear = ref(new Date().getFullYear());
const currentMonth = ref(new Date().getMonth() + 1);
const pickerMonth = ref(`${currentYear.value}-${String(currentMonth.value).padStart(2, '0')}`);

function onPickerChange(val: string) {
  if (!val) return;
  const [y, m] = val.split('-').map(Number);
  currentYear.value = y;
  currentMonth.value = m;
  selectedDate.value = new Date(y, m - 1, 1);
  fetchCalendar();
}
const calendarSchedules = ref<Record<string, any[]>>({});
const editingId = ref<number | null>(null);
const dialogVisible = ref(false);
const saving = ref(false);
const bulkVisible = ref(false);
const bulkText = ref('');
const bulkSaving = ref(false);
const listData = ref<any[]>([]);
const listLoading = ref(false);
const listMonth = ref('');
const listKeyword = ref('');
const userOptions = ref<any[]>([]);
const userSearchLoading = ref(false);

// 值班要求
const requirementOpen = ref<string[]>([]);
const requirementContent = ref('');
const editingRequirement = ref(false);
const requirementDraft = ref('');
const savingRequirement = ref(false);

const selectedUser = ref<string | number | null>(null);
const allUsers = ref<any[]>([]);
const existingDutyTypes = ref<string[]>([]); // 数据库中已有的值班类型

const form = ref<Record<string, any>>({
  duty_date: '', leader_name: '', leader_title: '', leader_phone: '',
  duty_type: 'leader', time_slot: 'all_day', user: null, remark: '',
});

function onUserSelect(val: string | number | null) {
  if (!val) {
    form.value.user = null;
    return;
  }
  // 数字 = 从用户列表中选择
  if (typeof val === 'number' || /^\d+$/.test(String(val))) {
    const uid = typeof val === 'number' ? val : parseInt(String(val));
    const u = allUsers.value.find((x: any) => x.id === uid);
    if (u) {
      form.value.leader_name = u.name || '';
      form.value.leader_title = u.dept_name || u.dept?.name || form.value.leader_title;
      form.value.leader_phone = u.mobile || form.value.leader_phone;
      form.value.user = uid;
      return;
    }
  }
  // 字符串 = 自定义输入
  form.value.leader_name = String(val);
  form.value.user = null;
}

const selectedDateStr = computed(() => {
  const d = selectedDate.value;
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
});

const selectedDaySchedules = computed(() => {
  return calendarSchedules.value[selectedDateStr.value] || [];
});

function isToday(date: Date) {
  const t = new Date();
  return date.toDateString() === t.toDateString();
}

function dateKey(date: Date) {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function getDaySchedules(date: Date) {
  return calendarSchedules.value[dateKey(date)] || [];
}

function prevMonth() {
  if (currentMonth.value === 1) { currentYear.value--; currentMonth.value = 12; }
  else currentMonth.value--;
  selectedDate.value = new Date(currentYear.value, currentMonth.value - 1, 1);
  pickerMonth.value = `${currentYear.value}-${String(currentMonth.value).padStart(2, '0')}`;
  fetchCalendar();
}

function nextMonth() {
  if (currentMonth.value === 12) { currentYear.value++; currentMonth.value = 1; }
  else currentMonth.value++;
  selectedDate.value = new Date(currentYear.value, currentMonth.value - 1, 1);
  pickerMonth.value = `${currentYear.value}-${String(currentMonth.value).padStart(2, '0')}`;
  fetchCalendar();
}

function goToday() {
  const t = new Date();
  currentYear.value = t.getFullYear();
  currentMonth.value = t.getMonth() + 1;
  selectedDate.value = t;
  pickerMonth.value = `${currentYear.value}-${String(currentMonth.value).padStart(2, '0')}`;
  fetchCalendar();
}

// 节假日/阴历/节气缓存
const lunarCache = ref<Record<string, { lunarDay: string; holiday: string; isOff: boolean; isWeekend: boolean; jieQi: string }>>({});

function buildLunarCache(year: number, month: number) {
  const map: Record<string, any> = {};
  const daysInMonth = new Date(year, month, 0).getDate();
  let prevLunarMonth = '';
  for (let d = 1; d <= daysInMonth; d++) {
    const dt = new Date(year, month - 1, d);
    const key = dateKey(dt);
    const dow = dt.getDay();
    const isWeekend = dow === 0 || dow === 6;
    let holiday = '';
    let isOff = false;
    let isWorkday = false;
    try {
      const h = HolidayUtil.getHoliday(year, month, d);
      if (h) {
        holiday = h.getName();
        isOff = !h.isWork();
        isWorkday = h.isWork();
      }
    } catch { /* ignore */ }
    let lunarDay = '';
    let jieQi = '';
    let lunarMonth = '';
    try {
      const lunar = Lunar.fromDate(dt);
      lunarDay = lunar.getDayInChinese();
      jieQi = lunar.getJieQi() || '';
      lunarMonth = lunar.getMonthInChinese();
    } catch { /* ignore */ }
    // 月初第一天或阴历月份变更时显示月份
    if (d === 1 || (lunarMonth && lunarMonth !== prevLunarMonth)) {
      lunarDay = lunarMonth + '月' + lunarDay;
    }
    prevLunarMonth = lunarMonth;
    map[key] = { lunarDay, holiday, isOff, isWeekend, jieQi, isWorkday };
  }
  lunarCache.value = map;
}

async function fetchCalendar() {
  try {
    const res: any = await api.getCalendar(currentYear.value, currentMonth.value);
    const data = res?.data || res;
    const map: Record<string, any[]> = {};
    (data.days || []).forEach((d: any) => {
      if (d.schedules?.length) map[d.date] = d.schedules;
    });
    calendarSchedules.value = map;
  } catch (e) { console.error('fetchCalendar', e); }
  buildLunarCache(currentYear.value, currentMonth.value);
}

function onDateClick(date: Date) {
  selectedDate.value = date;
}

async function fetchList() {
  listLoading.value = true;
  try {
    const params: any = { limit: 200 };
    if (listMonth.value) {
      const [y, m] = listMonth.value.split('-').map(Number);
      const lastDay = new Date(y, m, 0).getDate();
      params.duty_date__gte = `${listMonth.value}-01`;
      params.duty_date__lte = `${listMonth.value}-${String(lastDay).padStart(2, '0')}`;
    }
    if (listKeyword.value) params.leader_name = listKeyword.value;
    const res: any = await api.getList(params);
    listData.value = res?.data?.data ?? res?.data ?? [];
  } catch (e) { console.error('fetchList', e); }
  finally { listLoading.value = false; }
}

function openAddDialog(date?: Date) {
  editingId.value = null;
  selectedUser.value = null;
  const dateStr = date ? dateKey(date) : '';
  form.value = {
    duty_date: dateStr, leader_name: '', leader_title: '', leader_phone: '',
    duty_type: 'leader', time_slot: 'all_day', user: null, remark: '',
  };
  dialogVisible.value = true;
}

function openEditDialog(row: any) {
  editingId.value = row.id;
  // 回显：有 user FK 则显示用户ID，否则显示 leader_name
  selectedUser.value = row.user || row.leader_name || null;
  form.value = {
    duty_date: row.duty_date, leader_name: row.leader_name,
    leader_title: row.leader_title || '', leader_phone: row.leader_phone || '',
    duty_type: row.duty_type || 'leader', time_slot: row.time_slot || 'all_day',
    user: row.user || null, remark: row.remark || '',
  };
  dialogVisible.value = true;
}

async function handleSave() {
  // 如果值班人员选择框有值但 leader_name 没填（el-select allow-create 场景）
  if (!form.value.leader_name && selectedUser.value) {
    form.value.leader_name = String(selectedUser.value);
  }
  if (!form.value.duty_date || !form.value.leader_name) {
    ElMessage.warning('请填写值班日期和值班人员');
    return;
  }
  saving.value = true;
  try {
    const payload = { ...form.value };
    if (!payload.user) payload.user = null;
    if (editingId.value) {
      await api.update(editingId.value, payload);
      ElMessage.success('更新成功');
    } else {
      await api.create(payload);
      ElMessage.success('新增成功');
    }
    dialogVisible.value = false;
    fetchCalendar();
    fetchList();
  } catch (e: any) {
    ElMessage.error(e?.msg || '保存失败');
  }
  finally { saving.value = false; }
}

async function handleDelete(row: any) {
  try {
    await ElMessageBox.confirm(
      `确定删除 ${row.duty_date} ${row.leader_name} 的排班吗？`, '提示', { type: 'warning' }
    );
    await api.remove(row.id);
    ElMessage.success('删除成功');
    fetchCalendar();
    fetchList();
  } catch { /* cancel */ }
}

async function handlePush(row: any) {
  try {
    await api.pushReminder(row.id);
    ElMessage.success('值班提醒已推送');
    fetchCalendar();
    fetchList();
  } catch (e: any) { ElMessage.warning(e?.msg || '推送失败'); }
}

async function handleBatchPush() {
  const ids = listData.value
    .filter((r: any) => r.user && r.push_status !== 'pushed')
    .map((r: any) => r.id);
  if (!ids.length) {
    ElMessage.warning('当前列表没有待推送的排班（需关联用户且未推送）');
    return;
  }
  try {
    const res: any = await api.batchPushReminder(ids);
    const data = res?.data ?? res;
    ElMessage.success(data?.msg || `已推送 ${data?.pushed ?? ids.length} 条`);
    fetchCalendar();
    fetchList();
  } catch (e: any) { ElMessage.error(e?.msg || '批量推送失败'); }
}

function openBulkDialog() {
  bulkText.value = '';
  bulkVisible.value = true;
}

async function handleBulkSave() {
  const lines = bulkText.value.trim().split('\n').filter(Boolean);
  if (!lines.length) { ElMessage.warning('请粘贴排班数据'); return; }
  const items: any[] = [];
  for (const line of lines) {
    const parts = line.split(',').map((s: string) => s.trim());
    if (parts.length < 2) continue;
    items.push({
      duty_date: parts[0], leader_name: parts[1], leader_title: parts[2] || '',
      duty_type: parts[3] || 'leader', time_slot: parts[4] || 'all_day', remark: parts[5] || '',
    });
  }
  if (!items.length) { ElMessage.warning('未解析到有效数据'); return; }
  bulkSaving.value = true;
  try {
    const res: any = await api.bulkCreate(items);
    ElMessage.success((res?.data ?? res)?.msg || '导入成功');
    bulkVisible.value = false;
    fetchCalendar();
  } catch (e: any) { ElMessage.error(e?.msg || '导入失败'); }
  finally { bulkSaving.value = false; }
}

async function searchUsers(query: string) {
  if (!query) { userOptions.value = []; return; }
  userSearchLoading.value = true;
  try {
    const res: any = await request({
      url: '/api/system/user/', method: 'get', params: { search: query, limit: 20 }
    });
    const list = res?.data?.data ?? res?.data ?? [];
    userOptions.value = Array.isArray(list) ? list : [];
    // 缓存到 allUsers 供 onUserSelect 查找
    (Array.isArray(list) ? list : []).forEach((u: any) => {
      if (!allUsers.value.find((x: any) => x.id === u.id)) {
        allUsers.value.push(u);
      }
    });
  } catch { userOptions.value = []; }
  finally { userSearchLoading.value = false; }
}

const dutyTypeOptions = computed(() => {
  const preset = [
    { label: '领导值班', value: 'leader' },
    { label: '节假日值班', value: 'holiday' },
    { label: '夜班值班', value: 'night' },
    { label: '周末值班', value: 'weekend' },
    { label: '其他', value: 'other' },
  ];
  const presetValues = new Set(preset.map(p => p.value));
  const custom = existingDutyTypes.value
    .filter(t => !presetValues.has(t))
    .map(t => ({ label: t, value: t }));
  return [...preset, ...custom];
});

async function loadDutyTypes() {
  try {
    const res: any = await api.getList({ limit: 500 });
    const list = res?.data?.data ?? res?.data ?? [];
    const types = new Set<string>();
    (Array.isArray(list) ? list : []).forEach((s: any) => {
      if (s.duty_type) types.add(s.duty_type);
    });
    existingDutyTypes.value = Array.from(types);
  } catch { /* ignore */ }
}

async function loadRequirement() {
  try {
    const res: any = await api.getRequirement();
    requirementContent.value = (res?.data ?? res)?.content || '';
  } catch { requirementContent.value = ''; }
}

function startEditRequirement() {
  requirementDraft.value = requirementContent.value;
  editingRequirement.value = true;
}

function cancelEditRequirement() {
  editingRequirement.value = false;
}

async function saveRequirement() {
  savingRequirement.value = true;
  try {
    await api.updateRequirement(requirementDraft.value);
    requirementContent.value = requirementDraft.value;
    editingRequirement.value = false;
    ElMessage.success('值班要求已保存');
  } catch (e: any) { ElMessage.error(e?.msg || '保存失败'); }
  finally { savingRequirement.value = false; }
}

onMounted(() => {
  const t = new Date();
  currentYear.value = t.getFullYear();
  currentMonth.value = t.getMonth() + 1;
  fetchCalendar();
  loadDutyTypes();
  loadRequirement();
});
</script>

<style scoped lang="scss">
.duty-schedule-page { padding: 20px 24px; background: #f8fafc; min-height: 100vh; }
.page-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
.page-title { font-size: 18px; font-weight: 600; color: #1e293b; margin: 0; }
.header-actions { display: flex; align-items: center; gap: 8px; }
.requirement-collapse {
  margin-bottom: 12px; background: #fff; border-radius: 12px; overflow: hidden;
  box-shadow: 0 1px 3px rgba(0,0,0,.06);
  .requirement-title-bar { display: flex; align-items: center; gap: 6px; }
  .requirement-content { padding: 0 4px; line-height: 1.8; }
  .requirement-edit { padding: 0 4px; }
}
.calendar-wrap { background: #fff; border-radius: 12px; padding: 16px; box-shadow: 0 1px 3px rgba(0,0,0,.06); }
.calendar-toolbar { display: flex; align-items: center; gap: 8px; margin-bottom: 12px; }
.calendar-month { font-size: 16px; font-weight: 600; min-width: 120px; text-align: center; }
.cal-day {
  min-height: 70px; padding: 4px; cursor: pointer; border-radius: 6px;
  &:hover { background: #f1f5f9; }
  &.is-today { background: rgba(13,148,136,.10); }
  &.has-duty { background: rgba(64,158,255,.08); }
  &.is-weekend { background: #f9fafb; }
  &.is-holiday { background: rgba(239,68,68,.06); }
  &.is-workday { background: rgba(245,158,11,.08); }
  .cal-day-top { display: flex; align-items: baseline; gap: 3px; flex-wrap: wrap; margin-bottom: 2px; }
  .cal-day-num { font-size: 14px; font-weight: 600; color: #334155; }
  .is-weekend & .cal-day-num { color: #94a3b8; }
  .is-holiday & .cal-day-num { color: #ef4444; }
  .is-workday & .cal-day-num { color: #f59e0b; }
  .cal-holiday-tag {
    font-size: 10px; color: #ef4444; font-weight: 600; white-space: nowrap;
    overflow: hidden; text-overflow: ellipsis; max-width: 48px;
  }
  .cal-workday-tag {
    font-size: 10px; color: #f59e0b; font-weight: 600;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 48px;
  }
  .cal-lunar { font-size: 10px; color: #c0c4cc; }
  .cal-jieqi {
    display: block; font-size: 10px; color: #67c23a; margin-top: 1px;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  .cal-duty-tag {
    display: block; font-size: 11px; padding: 1px 5px; border-radius: 3px; margin-top: 2px;
    color: #fff; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    &.tag-leader { background: #409eff; }
    &.tag-holiday-duty { background: #e6a23c; }
    &.tag-night { background: #6366f1; }
    &.tag-weekend { background: #8b5cf6; }
    &.tag-other { background: #909399; }
  }
}
.day-detail-panel {
  margin-top: 16px; padding: 16px; background: #f8fafc; border-radius: 8px;
  h4 { margin: 0 0 8px; font-size: 15px; }
  &.day-empty { text-align: center; padding: 24px; cursor: pointer; &:hover { background: #f1f5f9; } }
}
.day-detail-header {
  display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;
  h4 { margin: 0; font-size: 15px; }
}
.duty-item {
  display: flex; justify-content: space-between; align-items: center;
  padding: 8px 0; border-bottom: 1px solid #e2e8f0;
  &:last-child { border-bottom: none; }
  .duty-info { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .duty-title { color: #64748b; font-size: 13px; }
  .duty-remark { color: #94a3b8; font-size: 12px; max-width: 200px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
}
.list-wrap { background: #fff; border-radius: 12px; padding: 16px; box-shadow: 0 1px 3px rgba(0,0,0,.06); }
.query-bar { margin-bottom: 12px; }
</style>
