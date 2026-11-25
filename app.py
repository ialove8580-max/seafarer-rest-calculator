# app.py - 웹 화면(라우트)을 담당하는 파일
from flask import Flask, render_template

from db import init_db_if_needed

app = Flask(__name__)

# flash 메시지를 쓰려면 비밀키가 필요하다. (학습용 값이므로 실제 서비스에서는 바꿔야 함)
app.secret_key = "dev-only-secret-key"


@app.route("/")
def index():
    """첫 화면"""
    return render_template("index.html")


if __name__ == "__main__":
    # 실행할 때 DB 파일이 없으면 자동으로 만든다
    init_db_if_needed()
    # debug=True: 코드를 고치면 서버가 자동으로 다시 시작된다
    app.run(debug=True)
