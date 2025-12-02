# config.py
from datetime import timedelta

class Config:
    SECRET_KEY = "porcinet_super_segura"
    SQLALCHEMY_DATABASE_URI = "mysql+pymysql://root:1234@127.0.0.1:3306/ventas?charset=utf8mb4"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    PERMANENT_SESSION_LIFETIME = timedelta(hours=6)