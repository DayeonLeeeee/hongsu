# coding: utf-8
"""Blueprint 등록"""
from flask import Flask

from hongsu.routes import events, grade, ocr, problems, system


def register(app: Flask) -> None:
    for module in (ocr, grade, problems, system, events):
        app.register_blueprint(module.bp)
