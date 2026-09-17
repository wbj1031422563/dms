<template>
  <div class="duty-calendar-page">
    <header class="duty-header">
      <div class="duty-title-row">
        <el-button circle @click="prevMonth"><el-icon><ArrowLeft /></el-icon></el-button>
        <h1 class="duty-title">{{ year }}年 {{ month }}月 · 领导值班</h1>
        <el-button circle @click="nextMonth"><el-icon><ArrowRight /></el-icon></el-button>
        <el-button type="primary" size="small" @click="goToday" style="margin-left: 12px">今天</el-button>
      </div>
      <div class="duty-legend">
        <el-tag v-for="c in categories" :key="c" size="small" :type="c === '领导排班' ? 'danger' : 'warning'" style="margin-right: 8px">
          {{ c }}
        </el-tag>
      </div>
    </header>

    <el-skeleton v-if="loading" :rows="6" animated />
    <div v-else class="duty-grid">
      <div v-for="dow in weekDays" :key="dow" class="duty-dow-header">{{ dow }}</div>
      <div
        v-for="cell in calendarCells"
        :key="cell.key"
        class="duty-cell"
        :class="{ weekend: cell.isWeekend, today: cell.isToday, outside: !cell.inMonth }"
        @click="cell.inMonth && openDay(cell.date)"
      >
        <span class="duty-day-num">{{ cell.day }}</span>
        <div v-if="cell.duties.length" class="duty-tags">
          <div v-for="d in cell.duties" :key="d.id" class="duty-tag-item" :title="d.title">
            <span class="duty-dot"></span>{{ d.title.replace(cell.date, '').trim().slice(0, 6) || '值班' }}
          </div>
        </div>
        <div v-if="!cell.duties.length && cell.inMonth" class="duty-empty"></div>
      </div>
    </div>

    <el-dialog v-model="dialogVisible" :title="selectedDate" width="420px">
      <div v-if="selectedDateDuties.length">
        <el-tag v-for="d in selectedDateDuties" :key="d.id" type="danger" style="margin: 4px">
          {{ d.title }}
          <span v-if="d.summary" style="font-size:11px;color:#666"> — {{ d.summary }}</span>
        </el-tag>
      </div>
      <el-empty v-else description="当天无排班" />
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue';
import { ArrowLeft, ArrowRight } from '@element-plus/icons-vue';
import { request } from '/@/utils/service';

const now = new Date();
const year = ref(now.getFullYear());
const month = ref(now.getMonth() + 1);
const loading = ref(false);
const schedules = ref<any[]>([]);
const dialogVisible = ref(false);
const selectedDate = ref('');
const categories = ref<string[]>([]);

const weekDays = ['日', '一', '二', '三', '四', '五', '六'];

function prevMonth() {
  if (month.value === 1) { year.value--; month.value = 12; }
  else month.value--;
  fetchData();
}
function nextMonth() {
  if (month.value === 12) { year.value++; month.value = 1; }
  else month.value++;
  fetchData();
}
function goToday() {
  year.value = now.getFullYear();
  month.value = now.getMonth() + 1;
  fetchData();
}

async function fetchData() {
  loading.value = true;
  try {
    const res: any = await request({
      url: '/api/daily_tips/duty_calendar/',
      method: 'get',
      params: { year: year.value, month: month.value },
    });
    schedules.value = res?.data?.schedules ?? res?.schedules ?? [];
    categories.value = [...new Set(schedules.value.map((s: any) => s.category))] as string[];
  } catch { schedules.value = []; }
  finally { loading.value = false; }
}

const calendarCells = computed(() => {
  const y = year.value, m = month.value;
  const firstDay = new Date(y, m - 1, 1).getDay();
  const daysInMonth = new Date(y, m, 0).getDate();
  const daysInPrev = new Date(y, m - 1, 0).getDate();
  const today = new Date();
  const todayStr = `${today.getFullYear()}-${String(today.getMonth()+1).padStart(2,'0')}-${String(today.getDate()).padStart(2,'0')}`;

  const cells: any[] = [];
  // 上月补白
  for (let i = firstDay - 1; i >= 0; i--) {
    const day = daysInPrev - i;
    cells.push({ key: `prev-${day}`, day, date: '', inMonth: false, isWeekend: false, isToday: false, duties: [] });
  }
  // 当月
  for (let d = 1; d <= daysInMonth; d++) {
    const ds = `${y}-${String(m).padStart(2,'0')}-${String(d).padStart(2,'0')}`;
    const dow = new Date(y, m - 1, d).getDay();
    cells.push({
      key: ds,
      day: d,
      date: ds,
      inMonth: true,
      isWeekend: dow === 0 || dow === 6,
      isToday: ds === todayStr,
      duties: schedules.value.filter((s: any) => s.date === ds),
    });
  }
  // 下月补白
  const remaining = 42 - cells.length;
  for (let d = 1; d <= remaining; d++) {
    cells.push({ key: `next-${d}`, day: d, date: '', inMonth: false, isWeekend: false, isToday: false, duties: [] });
  }
  return cells;
});

const selectedDateDuties = computed(() =>
  schedules.value.filter((s: any) => s.date === selectedDate.value)
);

function openDay(date: string) {
  selectedDate.value = date;
  dialogVisible.value = true;
}

onMounted(fetchData);
</script>

<style scoped>
.duty-calendar-page { padding: 16px 24px; min-height: 100vh; background: #f8fafc; }
.duty-header { margin-bottom: 16px; }
.duty-title-row { display: flex; align-items: center; gap: 8px; }
.duty-title { font-size: 20px; font-weight: 700; color: #1e293b; margin: 0; }
.duty-legend { margin-top: 8px; }
.duty-grid {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 4px;
  background: #fff;
  border-radius: 12px;
  padding: 8px;
  box-shadow: 0 1px 3px rgba(0,0,0,.06);
}
.duty-dow-header {
  text-align: center;
  font-size: 13px;
  font-weight: 600;
  color: #64748b;
  padding: 8px 0;
}
.duty-cell {
  min-height: 80px;
  border-radius: 8px;
  padding: 4px 6px;
  background: #fff;
  border: 1px solid #e2e8f0;
  cursor: default;
  transition: background .2s;
}
.duty-cell:not(.outside):hover { background: #f1f5f9; }
.duty-cell.weekend { background: #f8fafc; }
.duty-cell.outside { opacity: .25; pointer-events: none; }
.duty-cell.today { border: 2px solid #0d9488; }
.duty-day-num { font-size: 13px; font-weight: 600; color: #334155; }
.duty-tags { margin-top: 4px; display: flex; flex-direction: column; gap: 2px; }
.duty-tag-item {
  font-size: 11px;
  color: #dc2626;
  display: flex;
  align-items: center;
  gap: 3px;
}
.duty-dot { width: 6px; height: 6px; border-radius: 50%; background: #dc2626; flex-shrink: 0; }
.duty-empty { height: 20px; }
</style>
