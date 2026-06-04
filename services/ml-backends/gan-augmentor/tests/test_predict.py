"""
gan-augmentor 接口格式验证测试。
注意：此服务使用自定义协议，不是 LS ML Backend 协议。
验证 /health 和 /generate 的响应格式。
"""
import sys
import types
from pathlib import Path
from unittest.mock import patch, AsyncMock

sys.path.insert(0, str(Path(__file__).parent.parent))

# Mock inferencer 和 storage，避免真实 MinIO/模型依赖
_inferencer_mock = types.ModuleType("inferencer")
_inferencer_mock.AVAILABLE_STYLES = ["day2night", "clear2rain", "clear2fog"]
_inferencer_mock.get_generator = lambda style: None  # 模拟无权重（PIL 降级模式）


def _mock_generate_one(img_arr, style):
    return img_arr  # 直接返回输入（no-op）


def _mock_image_to_bytes(arr):
    return b"FAKEJPEG"


_inferencer_mock.generate_one = _mock_generate_one
_inferencer_mock.image_to_bytes = _mock_image_to_bytes
sys.modules["inferencer"] = _inferencer_mock

_storage_mock = types.ModuleType("storage")


async def _mock_download(path):
    # 返回一个合法的最小 JPEG bytes（1×1 白色像素）
    import base64
    tiny_jpg = base64.b64decode(
        "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8U"
        "HRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgN"
        "DRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIy"
        "MjL/wAARCAABAAEDASIAAhEBAxEB/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAA"
        "AAAAAAAAAAAAA//EABQBAQAAAAAAAAAAAAAAAAAAAAD/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oA"
        "DAMBAAIRAxEAPwCwABmX/9k="
    )
    return tiny_jpg


async def _mock_upload(obj_name, data):
    return f"augmented-data/2026/01/{obj_name}"


_storage_mock.download_image_bytes = _mock_download
_storage_mock.upload_bytes = _mock_upload
_storage_mock.BUCKET_AUGMENTED = "augmented-data"
sys.modules["storage"] = _storage_mock

from main import app  # noqa: E402
from fastapi.testclient import TestClient

client = TestClient(app)


# ── /health ───────────────────────────────────────────────────────────────

def test_health_status_code():
    assert client.get("/health").status_code == 200


def test_health_response_format():
    data = client.get("/health").json()
    assert data["status"] == "UP"
    assert "available_styles" in data
    assert isinstance(data["available_styles"], list)
    assert len(data["available_styles"]) > 0
    assert "weights_mode" in data


def test_health_available_styles_are_strings():
    styles = client.get("/health").json()["available_styles"]
    assert all(isinstance(s, str) for s in styles)


# ── /generate ─────────────────────────────────────────────────────────────

def test_generate_status_code():
    payload = {
        "image_paths": ["raw-data/2026/01/test.jpg"],
        "style": "day2night",
        "generate_count": 1,
    }
    assert client.post("/generate", json=payload).status_code == 200


def test_generate_response_format():
    payload = {
        "image_paths": ["raw-data/2026/01/test.jpg"],
        "style": "clear2rain",
        "generate_count": 2,
    }
    data = client.post("/generate", json=payload).json()
    assert data["code"] == 0
    assert "data" in data
    result = data["data"]
    for field in ("generated_paths", "count", "style"):
        assert field in result, f"data 缺少字段: {field}"


def test_generate_paths_are_strings():
    payload = {"image_paths": ["raw-data/2026/01/a.jpg"], "style": "day2night", "generate_count": 1}
    paths = client.post("/generate", json=payload).json()["data"]["generated_paths"]
    assert isinstance(paths, list)
    assert all(isinstance(p, str) for p in paths)


def test_generate_count_matches():
    payload = {"image_paths": ["raw-data/2026/01/a.jpg"], "style": "day2night", "generate_count": 3}
    data = client.post("/generate", json=payload).json()["data"]
    assert data["count"] == len(data["generated_paths"])


def test_generate_invalid_style():
    payload = {"image_paths": ["raw-data/2026/01/a.jpg"], "style": "invalid_style", "generate_count": 1}
    data = client.post("/generate", json=payload).json()
    assert data["code"] != 0, "无效风格应返回错误 code"


def test_generate_note_field_present():
    """GAN 生成样本需重新标注的说明必须出现在响应中。"""
    payload = {"image_paths": ["raw-data/2026/01/a.jpg"], "style": "day2night", "generate_count": 1}
    result = client.post("/generate", json=payload).json()["data"]
    assert "note" in result, "响应应包含 note 字段，提示 GAN 样本需重新标注"


def test_generate_empty_image_paths():
    payload = {"image_paths": [], "style": "day2night", "generate_count": 1}
    data = client.post("/generate", json=payload).json()
    assert data["code"] == 0
    assert data["data"]["count"] == 0
