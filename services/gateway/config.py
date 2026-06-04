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

    # 对外公开地址
    gateway_public_url: str = "http://localhost:8000"

    # 推理容器宿主机访问地址（Windows/Mac: host.docker.internal；Linux: 172.17.0.1）
    docker_host_addr: str = "host.docker.internal"

    # 微服务地址（容器间通信）
    radar_preprocess_url: str = "http://radar-preprocess:8002"
    annotation_url: str = "http://annotation:8001"
    augmentation_url: str = "http://augmentation:8003"
    dataset_manager_url: str = "http://dataset-manager:8004"
    training_manager_url: str = "http://training-manager:8005"

    # ML Backend
    image_annotator_url: str = "http://image-annotator:9101"
    video_annotator_url: str = "http://video-annotator:9102"
    radar_annotator_url: str = "http://radar-annotator:9103"
    gan_augmentor_url: str = "http://gan-augmentor:9104"

    # Label Studio
    label_studio_url: str = "http://label-studio:8080"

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
