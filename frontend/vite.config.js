import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import vue from '@vitejs/plugin-vue';

// 只打包「助剂速查」入口按钮。
// 组件与样式都用 element-plus 的深度路径显式引入，避免桶文件把整包拖进来：
//   自动导入版 1.07 MB → 深度导入版约 207 KB（gzip 76 KB）
export default defineConfig({
  plugins: [vue()],
  build: {
    outDir: fileURLToPath(new URL('../static/vendor', import.meta.url)),
    emptyOutDir: true,
    cssCodeSplit: false,
    lib: {
      entry: fileURLToPath(new URL('./src/main.js', import.meta.url)),
      name: 'SuliaoAdditivesEntry',
      formats: ['iife'],
      fileName: () => 'additives-entry.js'
    },
    rollupOptions: {
      output: { assetFileNames: 'additives-entry.[ext]' }
    }
  }
});
