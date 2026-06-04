"""
image-annotator 接口格式验证测试。
目标：验证 /health 和 /predict 的响应符合 Label Studio ML Backend 协议规范。
不依赖真实模型权重或 MinIO，全部 mock。
运行：pytest tests/ -v
"""
import sys
import types
from pathlib import Path

# 将服务根目录加入 path
sys.path.insert(0, str(Path(__file__).parent.parent))

# ── Mock predictor（避免加载真实权重）─────────────────────────────────────
_MOCK_RESULT = {
    "result": [
        {
            "id": "bbox_0000",
            "type": "rectanglelabels",
            "from_name": "bbox",
            "to_name": "image",
            "original_width": 640,
            "original_height": 480,
            "value": {
                "x": 10.5,
                "y": 20.3,
                "width": 5.2,
                "height": 8.1,
                "rotation": 0,
                "rectanglelabels": ["person"],
            },
            "score": 0.92,
        }
    ],
    "score": 0.92,
    "model_version": "yolov8n-sahi-v1",
}

_predictor_mock = types.ModuleType("predictor")
_predictor_mock.MODEL_VERSION = "yolov8n-sahi-v1"
_predictor_mock.is_loaded = lambda: True
_predictor_mock.load = lambda: None


async def _mock_predict(url, confidence=0.5):
    return _MOCK_RESULT


_predictor_mock.predict = _mock_predict
sys.modules["predictor"] = _predictor_mock

from main import app  # noqa: E402 — 必须在 mock 之后导入
from fastapi.testclient import TestClient

client = TestClient(app)

# ── 测试 /health ──────────────────────────────────────────────────────────


def test_health_status_code():
    resp = client.get("/health")
    assert resp.status_code == 200


def test_health_response_format():
    data = client.get("/health").json()
    assert "status" in data
    assert data["status"] == "UP"
    assert "model_loaded" in data
    assert isinstance(data["model_loaded"], bool)


# ── 测试 /predict 基础行为 ────────────────────────────────────────────────


def test_predict_status_code():
    payload = {"tasks": [{"id": 1, "data": {"image": "http://localhost:9000/raw-data/test.jpg"}}]}
    assert client.post("/predict", json=payload).status_code == 200


def test_predict_returns_results_list():
    payload = {"tasks": [{"id": 1, "data": {"image": "http://localhost:9000/raw-data/test.jpg"}}]}
    data = client.post("/predict", json=payload).json()
    assert "results" in data
    assert isinstance(data["results"], list)
    assert len(data["results"]) == 1


def test_predict_empty_tasks():
    data = client.post("/predict", json={"tasks": []}).json()
    assert data["results"] == []


def test_predict_skips_task_without_image():
    """缺少 image 字段的 task 应静默跳过，不报错。"""
    payload = {"tasks": [{"id": 99, "data": {}}]}
    data = client.post("/predict", json=payload).json()
    assert data["results"] == []


# ── 验证 LS ML Backend 协议格式（核心）───────────────────────────────────


def test_predict_result_top_level_fields():
    """每条结果必须包含 id、result、score、model_version。"""
    payload = {"tasks": [{"id": 42, "data": {"image": "http://localhost:9000/raw-data/test.jpg"}}]}
    result = client.post("/predict", json=payload).json()["results"][0]
    for field in ("id", "result", "score", "model_version"):
        assert field in result, f"结果缺少必要字段: {field}"


def test_predict_result_id_matches_task():
    payload = {"tasks": [{"id": 42, "data": {"image": "http://localhost:9000/raw-data/test.jpg"}}]}
    result = client.post("/predict", json=payload).json()["results"][0]
    assert result["id"] == 42


def test_predict_score_is_float_in_range():
    payload = {"tasks": [{"id": 1, "data": {"image": "http://localhost:9000/raw-data/test.jpg"}}]}
    result = client.post("/predict", json=payload).json()["results"][0]
    assert isinstance(result["score"], (int, float))
    assert 0.0 <= result["score"] <= 1.0


def test_predict_model_version_is_string():
    payload = {"tasks": [{"id": 1, "data": {"image": "http://localhost:9000/raw-data/test.jpg"}}]}
    result = client.post("/predict", json=payload).json()["results"][0]
    assert isinstance(result["model_version"], str)
    assert len(result["model_version"]) > 0


def test_predict_bbox_item_format():
    """验证 rectanglelabels 格式的 bbox item。"""
    payload = {"tasks": [{"id": 1, "data": {"image": "http://localhost:9000/raw-data/test.jpg"}}]}
    items = client.post("/predict", json=payload).json()["results"][0]["result"]
    assert len(items) > 0, "预期至少一个检测框"

    item = items[0]
    assert item["type"] == "rectanglelabels", "type 必须为 rectanglelabels"
    assert item["from_name"] == "bbox"
    assert item["to_name"] == "image"
    assert "value" in item

    value = item["value"]
    for field in ("x", "y", "width", "height", "rectanglelabels"):
        assert field in value, f"value 缺少字段: {field}"

    # 坐标必须为百分比（0–100）
    assert 0 <= value["x"] <= 100, "x 坐标必须在 0~100 范围内"
    assert 0 <= value["y"] <= 100, "y 坐标必须在 0~100 范围内"
    assert 0 < value["width"] <= 100, "width 必须在 0~100 范围内"
    assert 0 < value["height"] <= 100, "height 必须在 0~100 范围内"

    # 标签必须是非空字符串列表
    labels = value["rectanglelabels"]
    assert isinstance(labels, list), "rectanglelabels 必须是列表"
    assert len(labels) > 0, "rectanglelabels 不能为空"
    assert all(isinstance(lb, str) for lb in labels), "标签必须是字符串"


def test_predict_multi_task():
    """多个 task 时，results 顺序和数量与 tasks 对应（有 image 的才有结果）。"""
    payload = {
        "tasks": [
            {"id": 1, "data": {"image": "http://localhost:9000/raw-data/a.jpg"}},
            {"id": 2, "data": {"image": "http://localhost:9000/raw-data/b.jpg"}},
        ]
    }
    data = client.post("/predict", json=payload).json()
    assert len(data["results"]) == 2
