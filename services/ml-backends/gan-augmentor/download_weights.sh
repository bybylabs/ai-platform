#!/usr/bin/env bash
# 下载 CycleGAN 预训练权重（来自 junyanz/pytorch-CycleGAN-and-pix2pix 官方）
#
# 重要说明：
#   官方预训练权重针对通用场景（horse↔zebra, summer↔winter等），
#   与平台风格名（day2night / clear2rain / clear2fog）仅在演示流程时作替代使用。
#   生产环境需在业务数据集上自行训练对应风格的 CycleGAN 模型，
#   将权重放在 weights/{style_name}/G_AB.pth 路径下。
#
# 若本脚本下载失败，服务启动后自动降级为 PIL 色彩变换模式（演示流程仍可跑通）。
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WEIGHTS_DIR="$SCRIPT_DIR/weights"
BASE_URL="http://efrosgans.eecs.berkeley.edu/cyclegan/pretrained_models"

download_style() {
    local STYLE_NAME=$1        # 平台风格名，如 day2night
    local MODEL_NAME=$2        # junyanz 模型名，如 horse2zebra
    local DIRECTION=$3         # A2B 或 B2A

    local OUT_DIR="$WEIGHTS_DIR/$STYLE_NAME"
    local OUT_FILE="$OUT_DIR/G_AB.pth"
    local ZIP_FILE="/tmp/${MODEL_NAME}.zip"

    if [ -f "$OUT_FILE" ]; then
        echo "[$STYLE_NAME] 权重已存在，跳过"
        return 0
    fi

    mkdir -p "$OUT_DIR"
    echo "[$STYLE_NAME] 下载 $MODEL_NAME 权重..."

    if command -v curl &>/dev/null; then
        curl -L --retry 3 --fail -o "$ZIP_FILE" "$BASE_URL/${MODEL_NAME}.zip" 2>/dev/null || {
            echo "[$STYLE_NAME] 下载失败，将使用 PIL 降级模式"
            return 1
        }
    elif command -v wget &>/dev/null; then
        wget -q --tries=3 -O "$ZIP_FILE" "$BASE_URL/${MODEL_NAME}.zip" || {
            echo "[$STYLE_NAME] 下载失败，将使用 PIL 降级模式"
            return 1
        }
    else
        echo "错误：需要 curl 或 wget"
        return 1
    fi

    # 解压并重命名为平台约定格式
    if command -v unzip &>/dev/null; then
        local NET_G="latest_net_G_A.pth"
        [ "$DIRECTION" = "B2A" ] && NET_G="latest_net_G_B.pth"
        unzip -p "$ZIP_FILE" "${MODEL_NAME}/${NET_G}" > "$OUT_FILE" 2>/dev/null || {
            echo "[$STYLE_NAME] 解压失败，将使用 PIL 降级模式"
            rm -f "$ZIP_FILE"
            return 1
        }
        rm -f "$ZIP_FILE"
        echo "[$STYLE_NAME] ✓ 保存至 $OUT_FILE"
    else
        echo "错误：需要 unzip"
        rm -f "$ZIP_FILE"
        return 1
    fi
}

# 演示用权重映射（域迁移方向仅用于跑通流程，语义上与风格名不完全对应）
download_style "day2night"   "horse2zebra"              "A2B" || true
download_style "clear2rain"  "apple2orange"             "A2B" || true
download_style "clear2fog"   "summer2winter_yosemite"   "A2B" || true

echo ""
echo "完成。如部分下载失败，对应风格将在运行时自动降级为 PIL 色彩变换模式。"
echo "生产环境请在业务数据集上训练专用 CycleGAN 权重并替换到对应目录。"
