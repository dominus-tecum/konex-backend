from pydantic_settings import BaseSettings
import os

class Settings(BaseSettings):
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./konex.db")
    SECRET_KEY: str = os.getenv("SECRET_KEY", "konex-super-secret-key-2024-must-be-32-chars-long")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 10080  # 7 days
    
    class Config:
        env_file = ".env"
        env_file_encoding = 'utf-8'

settings = Settings()