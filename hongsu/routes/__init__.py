# coding: utf-8
"""엔드포인트 묶음(Blueprint). 기존 URL은 분리 전과 같다. /lesson_events는 2026-12 추가."""
from flask import Flask

from hongsu.routes import events, grade, ocr, problems, results, system


def register(app: Flask) -> None:
    for module in (ocr, grade, problems, results, system, events):
        app.register_blueprint(module.bp)
