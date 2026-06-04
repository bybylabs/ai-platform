#!/usr/bin/env bash
# 下载 YOLOv8n COCO 预训练权重（与 ultralytics==8.2.0 对应）
# 执行方式：bash download_weights.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WEIGHTS_DIR="$SCRIPT_DIR/weights"
WEIGHTS_FILE="$WEIGHTS_DIR/yolov8n.pt"

if [ -f "$WEIGHTS_FILE" ]; then
    echo "权重已存在，跳过下载: $WEIGHTS_FILE"
    exit 0
fi

mkdir -p "$WEIGHTS_DIR"
URL="https://github.com/ultralytics/assets/releases/download/v8.2.0/yolov8n.pt"

echo "下载 YOLOv8n COCO 预训练权重 (~6MB)..."
if command -v curl &>/dev/null; then
    curl -L --retry 3 -o "$WEIGHTS_FILE" "$URL"
elif command -v wget &>/dev/null; then
    wget -q --tries=3 -O "$WEIGHTS_FILE" "$URL"
else
    echo "错误：需要 curl 或 wget"
    exit 1
fi

echo "✓ 完成: $WEIGHTS_FILE"
echo "说明：当前使用 COCO 预训练权重（80类通用检测）。"
echo "      生产环境请替换为在实际业务数据集上微调的权重。"
