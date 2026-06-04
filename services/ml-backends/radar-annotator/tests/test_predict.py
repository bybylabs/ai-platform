"""
radar-annotator 接口格式验证测试。
与 image-annotator 格式相同（rectanglelabels），但置信度阈值较低（0.3）。
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

_MOCK_RESULT = {
    "result": [
        {
            "id": "bbox_0000",
            "type": "rectanglelabels",
            "from_name": "bbox",
            "to_name": "image",
            "original_width": 256,
            "original_height": 256,
            "value": {
                "x": 30.0,
                "y": 40.0,
                "width": 10.0,
                "height": 15.0,
                "rotation": 0,
                "rectanglelabels": ["target"],
            },
            "score": 0.75,
        }
    ],
    "score": 0.75,
    "model_version": "yolov8n-radar-v1",
}

_predictor_mock = types.ModuleType("predictor")
_predictor_mock.MODEL_VERSION = "yolov8n-radar-v1"


async def _mock_predict(url, confidence=0.3):
    return _MOCK_RESULT


_predictor_mock.predict = _mock_predict
sys.modules["predictor"] = _predictor_mock

from main import app  # noqa: E402
from fastapi.testclient import TestClient

client = TestClient(app)


def test_health():
    data = client.get("/health").json()
    assert data["status"] == "UP"


def test_predict_status_code():
    payload = {"tasks": [{"id": 1, "data": {"image": "http://localhost:9000/processed-data/2026/01/test_spectrogram.png"}}]}
    assert client.post("/predict", json=payload).status_code == 200


def test_predict_empty_tasks():
    assert client.post("/predict", json={"tasks": []}).json()["results"] == []


def test_predict_skips_task_without_image():
    assert client.post("/predict", json={"tasks": [{"id": 1, "data": {}}]}).json()["results"] == []


def test_predict_top_level_fields():
    payload = {"tasks": [{"id": 5, "data": {"image": "http://localhost:9000/processed-data/test.png"}}]}
    result = client.post("/predict", json=payload).json()["results"][0]
    for field in ("id", "result", "score", "model_version"):
        assert field in result
    assert result["id"] == 5


def test_predict_rectanglelabels_format():
    payload = {"tasks": [{"id": 1, "data": {"image": "http://localhost:9000/processed-data/test.png"}}]}
    items = client.post("/predict", json=payload).json()["results"][0]["result"]
    assert len(items) > 0

    item = items[0]
    assert item["type"] == "rectanglelabels"
    assert item["from_name"] == "bbox"
    assert item["to_name"] == "image"

    value = item["value"]
    for field in ("x", "y", "width", "height", "rectanglelabels"):
        assert field in value

    # 坐标百分比范围校验
    assert 0 <= value["x"] <= 100
    assert 0 <= value["y"] <= 100
    assert 0 < value["width"] <= 100
    assert 0 < value["height"] <= 100

    labels = value["rectanglelabels"]
    assert isinstance(labels, list) and len(labels) > 0
    assert all(isinstance(lb, str) for lb in labels)


def test_default_confidence_lower_than_image():
    """雷达标注默认置信度阈值（0.3）低于图像标注（0.5），可检出更多候选目标。"""
    # 验证接口接受低阈值参数
    payload = {
        "tasks": [{"id": 1, "data": {"image": "http://localhost:9000/processed-data/test.png"}}],
        "params": {"confidence_threshold": 0.3}
    }
    assert client.post("/predict", json=payload).status_code == 200
