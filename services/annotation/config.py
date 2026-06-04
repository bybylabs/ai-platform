from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    postgres_user: str = "aiplatform"
    postgres_password: str = "change_me_postgres"
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_db: str = "ai_platform"

    minio_public_url: str = "http://localhost:9000"

    label_studio_url: str = "http://label-studio:8080"
    label_studio_api_token: str = "填入实际Token"
    # 浏览器侧访问 LS 的地址（用于构造 ls_url 返回给前端）
    label_studio_public_url: str = "http://localhost:8080"
    # 本服务在 Docker 网络内的地址（LS Webhook 调用此地址）
    annotation_internal_url: str = "http://annotation:8001"

    image_annotator_url: str = "http://image-annotator:9101"
    video_annotator_url: str = "http://video-annotator:9102"
    radar_annotator_url: str = "http://radar-annotator:9103"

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
