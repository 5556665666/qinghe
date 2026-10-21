import os
from datetime import timedelta
from urllib.parse import quote_plus

from dotenv import load_dotenv

# override=True：让 .env 始终覆盖进程内已有的环境变量。
# 否则 Flask debug 重载时会沿用父进程缓存的旧值（例如改了 AI_API_KEY 却不生效）。
load_dotenv(override=True)


class Config:
    """应用配置类"""
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

    # Flask配置
    SECRET_KEY = os.getenv('SECRET_KEY', 'smart-retail-secret-key-2024')

    # 数据库配置 - SQL Server
    sql_server_user = os.getenv("SQL_SERVER_USER", "sa")
    sql_server_password = os.getenv("SQL_SERVER_PASSWORD", "130023")
    sql_server_host = os.getenv("SQL_SERVER_HOST", "WIN-57SSVHNIA06")
    sql_server_db = os.getenv("SQL_SERVER_DB", "smart_retail")
    sql_server_driver = os.getenv("SQL_SERVER_DRIVER", "ODBC Driver 17 for SQL Server")

    default_sql_server_uri = (
        "mssql+pyodbc://"
        f"{quote_plus(sql_server_user)}:{quote_plus(sql_server_password)}@"
        f"{sql_server_host}/{sql_server_db}"
        f"?driver={quote_plus(sql_server_driver)}&TrustServerCertificate=yes"
    )

    # 数据库连接：优先使用 .env / 环境变量里的 DATABASE_URL；
    # 未配置时回退到项目内的 SQLite 文件，方便在 Linux / Cloud Studio 等环境开箱即用。
    SQLALCHEMY_DATABASE_URI = (
        os.getenv("DATABASE_URL")
        or f"sqlite:///{os.path.join(BASE_DIR, 'smart_retail.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ECHO = False

    # SQLite 在 Flask 多线程开发服务器下需要放开线程校验
    SQLALCHEMY_ENGINE_OPTIONS = (
        {"connect_args": {"check_same_thread": False}}
        if SQLALCHEMY_DATABASE_URI.startswith("sqlite")
        else {}
    )

    # JWT配置
    JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY', 'jwt-secret-key-2024')
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=2)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=30)

    # 分页配置
    PAGE_SIZE = 20
    MAX_PAGE_SIZE = 100

    # 支付密码：演示环境所有账号的初始支付密码（可在 .env 中用 PAY_PASSWORD 覆盖）
    DEFAULT_PAY_PASSWORD = os.getenv('PAY_PASSWORD', '123456')

    # 文件上传配置
    UPLOAD_FOLDER = 'uploads'
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB

    # 推荐系统配置
    RECOMMENDATION_COUNT = 10
    SIMILAR_PRODUCTS_COUNT = 5

