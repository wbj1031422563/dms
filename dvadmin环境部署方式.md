

msql部署方式
# 1. 创建所需目录
sudo mkdir -p /opt/dvadmin/mysql/data /opt/dvadmin/mysql/conf

# 2. （可选）创建自定义配置文件，解决 MySQL 8 默认认证插件兼容性问题（推荐）
sudo tee /opt/dvadmin/mysql/conf/my.cnf <<EOF
[mysqld]
default_authentication_plugin=mysql_native_password
character-set-server=utf8mb4
collation-server=utf8mb4_unicode_ci
EOF

# 3. 启动 MySQL 8.0 容器
docker run -d \
  --name dvadmin \
  -e MYSQL_ROOT_PASSWORD=123456 \
  -p 3306:3306 \
  -v /opt/dvadmin/mysql/data:/var/lib/mysql \
  -v /opt/dvadmin/mysql/conf:/etc/mysql/conf.d \
  --restart=always \
  mysql:8.0


redis部署方式
docker run -d \
  --name redis \
  -p 6379:6379 \
  -e REDIS_PASSWORD=123456 \
  bitnami/redis:7.2


配置minio的docker命令：
docker run -d --name lsm-minio --restart=always -p 9000:9000 -p 9001:9001 -e "MINIO_ROOT_USER=minioadmin" -e "MINIO_ROOT_PASSWORD=minioadmin" -v lsm-minio-data:/data minio/minio server /data --console-address ":9001"

window下启动celery（在 Windows 上，官方默认不支持多进程 worker，linux需要修改）
celery -A application worker -l info --pool=solo

启动定时任务
celery -A application beat -l info