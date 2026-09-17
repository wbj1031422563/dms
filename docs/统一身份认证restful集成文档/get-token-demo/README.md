# 获取凭据演示项目

demo由 vue3 + TS编写

演示项目所用到插件
```bash
pnpm install jsonp
```
方法逻辑
主要代码在src/views/index.vue页面下

script 里面 (window as any).GetToken是如何定义的

请参考typings/global.d.ts文件

最后再tsconfig.json记得配置上
```
"include": [
"src/**/*.ts",
"src/**/*.d.ts",
"src/**/*.tsx",
"src/**/*.vue"
]
```