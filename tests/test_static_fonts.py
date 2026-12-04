# coding: utf-8
"""글꼴 파일이 Flask 기본 /static/ 경로로 서빙되는지 확인한다."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ANTHROPIC_API_KEY", "test")

FONTS = [
    "Pretendard-Regular.subset.woff2",
    "Pretendard-Medium.subset.woff2",
    "Pretendard-Bold.subset.woff2",
    "Pretendard-ExtraBold.subset.woff2",
    "Tuktakpotato.subset.woff2",
]


@pytest.fixture()
def client():
    import hongsu_server
    return hongsu_server.app.test_client()


@pytest.mark.parametrize("name", FONTS)
def test_font_served_as_woff2(client, name):
    r = client.get("/static/fonts/" + name)
    assert r.status_code == 200
    assert r.data[:4] == b"wOF2"
