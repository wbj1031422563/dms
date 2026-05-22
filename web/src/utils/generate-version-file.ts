import fs from 'fs';

/** 构建/启动时写入 public/version-build（供 vite.config 调用，勿引用 element-plus） */
export function generateVersionFile() {
	const version = `${process.env.npm_package_version ?? '0.0.0'}.${Date.now()}`;
	fs.writeFileSync(`public/version-build`, version);
}
