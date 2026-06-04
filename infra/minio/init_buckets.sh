#!/usr/bin/env bash
# MinIO Bucket 初始化脚本
# 使用方式：在 MinIO 容器启动后执行，或在宿主机安装 mc 后执行
#
# 容器内执行：
#   docker compose exec minio sh /init_buckets.sh
#
# 宿主机执行（需已安装 mc 客户端）：
#   MINIO_ENDPOINT=localhost:9000 \
#   MINIO_ROOT_USER=minioadmin \
#   MINIO_ROOT_PASSWORD=change_me_minio \
#   bash infra/minio/init_buckets.sh

set -euo pipefail

ENDPOINT="${MINIO_ENDPOINT:-localhost:9000}"
ACCESS_KEY="${MINIO_ROOT_USER:-minioadmin}"
SECRET_KEY="${MINIO_ROOT_PASSWORD:-change_me_minio}"
ALIAS="aip"

# 等待 MinIO 就绪
echo "等待 MinIO 启动..."
until curl -sf "http://${ENDPOINT}/minio/health/live" > /dev/null 2>&1; do
  sleep 2
done
echo "MinIO 已就绪"

# 配置 mc 别名
mc alias set "${ALIAS}" "http://${ENDPOINT}" "${ACCESS_KEY}" "${SECRET_KEY}"

# 创建所有 Bucket（已存在则跳过）
BUCKETS=(
  "raw-data"           # 原始上传文件（图像/视频/雷达）
  "processed-data"     # 雷达预处理生成的时频图/RD图
  "augmented-data"     # 增强生成的样本
  "datasets"           # 导出的数据集包（COCO/YOLO zip）
  "models"             # 模型文件（.pt/.onnx）
  "inference-results"  # 推理/评估可视化结果图
)

for bucket in "${BUCKETS[@]}"; do
  if mc ls "${ALIAS}/${bucket}" > /dev/null 2>&1; then
    echo "Bucket 已存在，跳过：${bucket}"
  else
    mc mb "${ALIAS}/${bucket}"
    echo "创建 Bucket：${bucket}"
  fi
done

# 设置公开读权限（Label Studio 浏览器端需要直接访问原始文件和预处理图像）
for bucket in "raw-data" "processed-data"; do
  mc anonymous set download "${ALIAS}/${bucket}"
  echo "设置公开读：${bucket}"
done

echo "MinIO Bucket 初始化完成"
