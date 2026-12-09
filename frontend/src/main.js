import { createApp } from 'vue';
import AdditivesEntry from './AdditivesEntry.vue';

// 页面里保留了一个纯链接作为降级；有 JS 时由 Vue 接管这个容器
const mountPoint = document.getElementById('additives-entry');
if (mountPoint) {
  createApp(AdditivesEntry).mount(mountPoint);
}
