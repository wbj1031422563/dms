import { createRouter, createWebHistory } from 'vue-router';
import IndexPage from '../views/index.vue'; // 导入你创建的 index.vue 页面

const routes = [
    {
        path: '/',
        name: 'home',
        component: IndexPage // 设置默认加载的组件
    },
    // 你可以在这里添加其他路由
];

const router = createRouter({
    history: createWebHistory('/'),
    routes
});

export default router;
