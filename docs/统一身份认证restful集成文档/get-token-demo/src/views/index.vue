<template>
  <div class="container">
    <div class="content">
      <h1>欢迎来到获取凭据页面</h1>
      <p>正常返回数据下方json格式化展示</p>
      <pre>{{ formattedJson }}</pre>
    </div>
  </div>
</template>

<script setup lang="ts">
import {computed, onMounted, ref} from "vue";
import json from 'json5';
import { jsonpPromise } from "../utils/jsonp.ts";
import { getIDPUserAttributes } from "../api";

const data = ref<any>('{"data":{"isValid":true,"tokenid":"MTI3LjAuMC4x|MDE4ZTI1ODM3ZjRjNmQxNzk3NzExNzA4MGVmMjIzZDgzZTU3NzU3NjAxMDEwMGU1NTM1ZTljYWUxNjE0OGQyNw==|mnY4Qafcdz9hc2gdGv2DSq1tYEo="}}');

/**
 * 使用 json5 解析并格式化 JSON
 */
const formattedJson = computed(() => {
  try {
    const parsed = json.parse(data.value);
    return JSON.stringify(parsed, null, 2);
  } catch (e) {
    return '无效的 JSON 格式';
  }
});

/**
 * 全局定义 GetToken 回调函数
 * @param data
 * @constructor
 */
// @ts-ignore
(window as any).GetToken = async (data: any) => {
  console.log('GetToken 回调函数接收到的数据: ', data);
  const tokenData: any = data;
  if (String(tokenData).length > 2) {
    const result: any = tokenData.data;
    const isValid: boolean = result.isValid
    if (!isValid) {
      alert('身份凭证无效.')
      return;
    }
    const attributes = await getIDPUserAttributes(result.tokenid);
    // 成功获取用户信息后就可以做登录逻辑了
    // if (attributes) {
    //   const idpData = attributes.data;
    //   await allLogin({
    //     username: idpData.attributes.spRoleList[0],
    //     nickName: idpData.attributes.displayName,
    //     token: idpData.tokenId,
    //   })
    // }
  }
}

/**
 * idp 登录
 */
// @ts-ignore
async function login() {
  // 这里可以是从服务端获取客户端真实IP地址；本地联调通过 URL 传参：
  //   http://localhost:5173/?appId=LovolDMS&remoteIp=10.x.x.x（remoteIp 填本机 IP，须与登录种 Cookie 时一致）
  const query = new URLSearchParams(window.location.search)
  const ip = query.get('remoteIp') || '127.0.0.1'
  console.log("准备调用获取token凭证")
  // 这里换成真实的appid（默认已换成 LovolDMS，可用 URL 参数覆盖）
  const appId = query.get('appId') || "LovolDMS";
  await jsonpPromise<any>(`https://iam.weichai.com/idp/restful/getIDPToken?appId=${appId}&jsonpCallback=GetToken&remoteIp=${ip}`);
}

onMounted(() => {
  login()
})
</script>

<style scoped>
/* Reset some default styles */
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

/* Body样式 */
body {
  font-family: 'Arial', sans-serif;
  background: #f0f0f0;
  color: #333;
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 100vh;
  overflow: hidden;
  margin: 0;
}

/* 主容器样式 */
.container {
  display: flex;
  justify-content: center;
  align-items: center;
  background: linear-gradient(135deg, #00b4d8, #00f5d4);
  width: 100%;
  height: 100%;
  padding: 20px;
}

/* 内容部分 */
.content {
  text-align: center;
  background: #ffffff;
  padding: 40px;
  border-radius: 15px;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.1);
  max-width: 600px;
  width: 100%;
  animation: fadeIn 1.5s ease-out;
}

/* 标题样式 */
h1 {
  font-size: 2.5rem;
  color: #333;
  margin-bottom: 20px;
  font-weight: bold;
  text-transform: uppercase;
}

/* 段落样式 */
p {
  font-size: 1.125rem;
  color: #666;
  margin-bottom: 30px;
  line-height: 1.6;
}

/* pre 标签样式 */
pre {
  text-align: left; /* 确保文本靠左 */
  white-space: pre-wrap; /* 确保文本在超出容器宽度时换行 */
  word-wrap: break-word; /* 确保长单词可以换行 */
  margin: 20px 0;
  padding: 15px;
  background-color: #f4f4f4;
  border-radius: 10px;
  box-shadow: 0 0 10px rgba(0, 0, 0, 0.1);
  font-size: 1rem;
  line-height: 1.5;
}

/* 页面加载时淡入效果 */
@keyframes fadeIn {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}
</style>
