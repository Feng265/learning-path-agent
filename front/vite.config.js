import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

export default defineConfig({
  plugins: [vue()],
  // 中文路径下显式使用相对入口，避免 Rollup 把 HTML 输出名解析成绝对路径。
  build: {
    rollupOptions: {
      input: "index.html",
    },
  },
});
