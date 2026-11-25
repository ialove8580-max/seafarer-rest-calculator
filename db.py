# db.py - DB 연결과 초기화를 담당하는 파일
import os
import sqlite3

# 이 파일이 있는 폴더 위치
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# DB 파일 경로 (프로젝트 폴더의 rest.db)
DB_PATH = os.path.join(BASE_DIR, "rest.db")

# 테이블 정의 파일 경로
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")


def get_connection():
    """DB에 연결해서 연결 객체를 돌려준다."""
    conn = sqlite3.connect(DB_PATH)
    # 결과를 row["name"]처럼 이름으로 꺼낼 수 있게 설정
    conn.row_factory = sqlite3.Row
    # SQLite는 외래키 검사가 기본으로 꺼져 있으므로 연결할 때마다 켠다
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """schema.sql을 읽어서 테이블을 만든다. (이미 있으면 그대로 둔다)"""
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        sql = f.read()
    conn = get_connection()
    conn.executescript(sql)
    conn.commit()
    conn.close()


def init_db_if_needed():
    """DB 파일이 없을 때만 새로 만든다."""
    if not os.path.exists(DB_PATH):
        init_db()
        print("DB 파일을 새로 만들었습니다:", DB_PATH)
