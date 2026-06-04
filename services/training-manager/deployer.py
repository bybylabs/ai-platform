"""
推理服务容器部署。
使用 Docker Python SDK 动态启动推理容器，将路由写入 PostgreSQL。
gateway 启动时从 deployment_instances 表读取 status=running 的实例恢复路由。
"""
import logging
from config import settings

logger = logging.getLogger(__name__)


def _get_docker_client():
    import docker
    return docker.from_env()


def get_next_host_port(used_ports: list[int]) -> int:
    """从 inference_port_start 开始分配下一个未使用的端口。"""
    port = settings.inference_port_start
    used = set(used_ports)
    while port in used:
        port += 1
    return port


def start_inference_container(
    model_path: str,           # MinIO 路径（容器内通过环境变量访问）
    instance_name: str,
    host_port: int,
    artifact_type: str,        # pytorch | onnx_*
) -> str:
    """
    启动推理容器，返回 container_id。
    推理容器使用 services/training-manager/infer_server/ 下的镜像。
    演示阶段：容器挂载宿主机 MinIO 访问地址，通过环境变量传入模型路径。
    """
    client = _get_docker_client()
    container = client.containers.run(
        image="ai-platform-infer-server:latest",
        name=f"infer_{instance_name}",
        detach=True,
        ports={"8080/tcp": host_port},
        environment={
            "MODEL_PATH": model_path,
            "ARTIFACT_TYPE": artifact_type,
            "MINIO_ENDPOINT": settings.minio_endpoint,
            "MINIO_ROOT_USER": settings.minio_root_user,
            "MINIO_ROOT_PASSWORD": settings.minio_root_password,
            "INSTANCE_NAME": instance_name,
        },
        network="ai-platform-net",
        restart_policy={"Name": "unless-stopped"},
    )
    return container.id


def stop_inference_container(container_id: str) -> None:
    try:
        client = _get_docker_client()
        container = client.containers.get(container_id)
        container.stop(timeout=10)
        container.remove()
    except Exception as e:
        logger.warning(f"停止容器 {container_id} 失败: {e}")


def check_container_running(container_id: str) -> bool:
    try:
        client = _get_docker_client()
        container = client.containers.get(container_id)
        return container.status == "running"
    except Exception:
        return False
