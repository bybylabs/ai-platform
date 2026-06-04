"""
video-annotator 接口格式验证测试。
验证 /predict 返回的 videorectangle sequence 格式符合 Label Studio 协议。
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

_MOCK_RESULT = {
    "result": [
        {
            "id": "track_0001",
            "type": "videorectangle",
            "from_name": "bbox",
            "to_name": "video",
            "value": {
                "framesCount": 150,
                "duration": 5.0,
                "sequence": [
                    {
                        "frame": 0, "time": 0.0,
                        "x": 45.2, "y": 32.1, "width": 4.5, "height": 6.2,
                        "rotation": 0, "enabled": True,
                    },
                    {
                        "frame": 5, "time": 0.2,
                        "x": 46.1, "y": 31.8, "width": 4.5, "height": 6.2,
                        "rotation": 0, "enabled": True,
                    },
                ],
                "labels": ["person"],
            },
            "score": 0.88,
        }
    ],
    "score": 0.88,
    "model_version": "yolov8n-bytetrack-v1",
}

_predictor_mock = types.ModuleType("predictor")
_predictor_mock.MODEL_VERSION = "yolov8n-bytetrack-v1"


async def _mock_predict(url, confidence=0.5):
    return _MOCK_RESULT


_predictor_mock.predict = _mock_predict
sys.modules["predictor"] = _predictor_mock

from main import app  # noqa: E402
from fastapi.testclient import TestClient

client = TestClient(app)


def test_health():
    data = client.get("/health").json()
    assert data["status"] == "UP"
    assert "model_loaded" in data


def test_predict_status_code():
    payload = {"tasks": [{"id": 1, "data": {"video": "http://localhost:9000/raw-data/test.mp4"}}]}
    assert client.post("/predict", json=payload).status_code == 200


def test_predict_empty_tasks():
    data = client.post("/predict", json={"tasks": []}).json()
    assert data["results"] == []


def test_predict_skips_task_without_video():
    data = client.post("/predict", json={"tasks": [{"id": 1, "data": {}}]}).json()
    assert data["results"] == []


def test_predict_top_level_format():
    payload = {"tasks": [{"id": 7, "data": {"video": "http://localhost:9000/raw-data/test.mp4"}}]}
    result = client.post("/predict", json=payload).json()["results"][0]
    for field in ("id", "result", "score", "model_version"):
        assert field in result, f"缺少字段: {field}"
    assert result["id"] == 7


def test_predict_videorectangle_item_format():
    """验证 videorectangle 类型的 result item 格式。"""
    payload = {"tasks": [{"id": 1, "data": {"video": "http://localhost:9000/raw-data/test.mp4"}}]}
    items = client.post("/predict", json=payload).json()["results"][0]["result"]
    assert len(items) > 0

    item = items[0]
    assert item["type"] == "videorectangle", "type 必须为 videorectangle"
    assert item["from_name"] == "bbox"
    assert item["to_name"] == "video"

    value = item["value"]
    for field in ("framesCount", "duration", "sequence", "labels"):
        assert field in value, f"value 缺少字段: {field}"

    assert isinstance(value["framesCount"], int) and value["framesCount"] > 0
    assert isinstance(value["duration"], (int, float)) and value["duration"] > 0
    assert isinstance(value["labels"], list) and len(value["labels"]) > 0


def test_predict_sequence_keyframe_format():
    """验证 sequence 中每个关键帧的格式。"""
    payload = {"tasks": [{"id": 1, "data": {"video": "http://localhost:9000/raw-data/test.mp4"}}]}
    sequence = client.post("/predict", json=payload).json()["results"][0]["result"][0]["value"]["sequence"]
    assert len(sequence) >= 1

    kf = sequence[0]
    for field in ("frame", "time", "x", "y", "width", "height", "enabled"):
        assert field in kf, f"关键帧缺少字段: {field}"

    assert isinstance(kf["frame"], int) and kf["frame"] >= 0
    assert isinstance(kf["time"], (int, float)) and kf["time"] >= 0
    assert 0 <= kf["x"] <= 100
    assert 0 <= kf["y"] <= 100
    assert 0 < kf["width"] <= 100
    assert 0 < kf["height"] <= 100
    assert isinstance(kf["enabled"], bool)


def test_predict_multi_task():
    payload = {
        "tasks": [
            {"id": 1, "data": {"video": "http://localhost:9000/raw-data/a.mp4"}},
            {"id": 2, "data": {"video": "http://localhost:9000/raw-data/b.mp4"}},
        ]
    }
    assert len(client.post("/predict", json=payload).json()["results"]) == 2
