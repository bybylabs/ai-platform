"""动态生成 Label Studio XML 标签配置。"""
import hashlib


def build_label_config(modality: str, task_type: str, classes: list[str]) -> str:
    """根据模态和任务类型生成对应的 LS XML label config，并注入类别标签。"""
    if modality == "video":
        return _video_detection(classes)
    if task_type == "classification":
        return _image_classification(classes)
    if task_type == "segmentation":
        return _image_segmentation(classes)
    # detection — 图像或雷达（雷达预处理后是 PNG，复用图像检测配置）
    return _image_detection(classes)


def _label_tags(classes: list[str]) -> str:
    return "\n".join(
        f'    <Label value="{c}" background="#{_color(c)}"/>' for c in classes
    )


def _choice_tags(classes: list[str]) -> str:
    return "\n".join(f'    <Choice value="{c}"/>' for c in classes)


def _image_detection(classes: list[str]) -> str:
    return f"""<View>
  <Image name="image" value="$image"/>
  <RectangleLabels name="bbox" toName="image" strokeWidth="3">
{_label_tags(classes)}
  </RectangleLabels>
</View>"""


def _image_classification(classes: list[str]) -> str:
    return f"""<View>
  <Image name="image" value="$image"/>
  <Choices name="class" toName="image" choice="single">
{_choice_tags(classes)}
  </Choices>
</View>"""


def _image_segmentation(classes: list[str]) -> str:
    return f"""<View>
  <Image name="image" value="$image"/>
  <PolygonLabels name="polygon" toName="image" strokeWidth="3">
{_label_tags(classes)}
  </PolygonLabels>
</View>"""


def _video_detection(classes: list[str]) -> str:
    return f"""<View>
  <Video name="video" value="$video" framerate="25"/>
  <VideoRectangle name="bbox" toName="video"/>
  <Labels name="labels" toName="video">
{_label_tags(classes)}
  </Labels>
</View>"""


def _color(label: str) -> str:
    """为标签生成稳定颜色（MD5 前6位）。"""
    return hashlib.md5(label.encode()).hexdigest()[:6].upper()


def extract_labels_summary(result: list) -> dict:
    """从 LS annotation result 中聚合标签计数：{"cat": 3, "dog": 1}。"""
    counts: dict[str, int] = {}
    for item in result:
        value = item.get("value", {})
        labels = (
            value.get("rectanglelabels")
            or value.get("choices")
            or value.get("polygonlabels")
            or value.get("labels")
            or []
        )
        for label in labels:
            counts[label] = counts.get(label, 0) + 1
    return counts
