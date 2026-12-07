# coding: utf-8
"""Blueprint 등록."""
from flask import Flask

from hongsu.routes import events, grade, ocr, problems, results, system


def register(app: Flask) -> None:
    for module in (ocr, grade, problems, results, system, events):
        app.register_blueprint(module.bp)
