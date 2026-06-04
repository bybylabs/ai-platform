from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    minio_endpoint: str = "minio:9000"
    minio_root_user: str = "minioadmin"
    minio_root_password: str = "change_me_minio"
    # 注解服务构建 LS Task URL 时使用的公开地址，ML Backend 用来还原成内部地址
    minio_public_url: str = "http://localhost:9000"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
