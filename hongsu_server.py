"""gunicorn hongsu_server:app

/ocr -> (/refine) -> /grade 순서. 채점 자료는 materials/ 엑셀, DB 표는 sql/schema_hongsu_field.sql
"""
import os

from hongsu.app import create_app

app = create_app()


if __name__ == "__main__":
    import socket
    hostname = socket.gethostname()
    local_ip = socket.gethostbyname(hostname)

    print(f"학생 앱: http://{local_ip}:5000/student")

    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
