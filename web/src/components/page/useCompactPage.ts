import { onBeforeUnmount, onMounted, ref } from 'vue';

/** 与公共页面样式的 768px 断点一致，用于列固定等必须由组件属性控制的布局。 */
export function useCompactPage() {
	const query = window.matchMedia('(max-width: 768px)');
	const compact = ref(query.matches);
	const update = () => { compact.value = query.matches; };
	onMounted(() => { update(); query.addEventListener('change', update); });
	onBeforeUnmount(() => query.removeEventListener('change', update));
	return compact;
}
