from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    # PostgreSQL
    postgres_user: str = "aiplatform"
    postgres_password: str = "change_me_postgres"
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db: str = "ai_platform"

    # MinIO
    minio_root_user: str = "minioadmin"
    minio_root_password: str = "change_me_minio"
    minio_endpoint: str = "minio:9000"
    minio_public_url: str = "http://localhost:9000"
    gateway_public_url: str = "http://localhost:8000"

    # MLflow
    mlflow_tracking_uri: str = "http://mlflow:5000"

    # Docker（推理容器部署用）
    docker_host_addr: str = "host.docker.internal"
    inference_image: str = "python:3.10-slim"   # 推理容器基础镜像
    inference_port_start: int = 18001            # 宿主机端口起始值

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
