"""hongsu 서버 진입점 (gunicorn hongsu_server:app).

  /ocr     풀이 사진을 Mathpix와 Gemini로 읽어 줄별 평문으로
  /refine  학생이 인식 결과를 고칠 때 Claude Haiku로 다시 정리
  /grade   확인된 풀이를 줄별로 채점 (ok, wrong, depends, R코드, J수준)

채점 규칙은 엑셀(materials/)에서 읽는다. 코드 구조는 hongsu/__init__.py, DB 표는 sql/schema_hongsu_field.sql.
"""
import os

from hongsu.app import create_app

app = create_app()


# 로컬 실행
if __name__ == "__main__":
    import socket
    hostname = socket.gethostname()
    local_ip = socket.gethostbyname(hostname)

    print("=" * 60)
    print("  hongsu v2 서버 (vision + tool_use)")
    print("  로컬: http://localhost:5000")
    print(f"  네트워크: http://{local_ip}:5000")
    print(f"  학생 앱: http://{local_ip}:5000/student")
    print("=" * 60)

    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
