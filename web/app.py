"""Flask 后端：提供打开/字段列表/应用修改/保存/关闭的 HTTP 接口。"""
from __future__ import annotations

import os
from flask import Flask, jsonify, render_template, request

from . import session as sess

app = Flask(__name__, template_folder="templates", static_folder="static")


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/open", methods=["POST"])
def api_open():
    data = request.get_json(silent=True) or {}
    path = data.get("path", "").strip().strip('"')
    if not path:
        return jsonify(ok=False, error="请填写存档文件路径"), 400
    try:
        s = sess.open_file(path)
        return jsonify(ok=True, sid=s.sid, fmt=s.fmt, layers=s.layers,
                       fields=sess.fields(s.sid))
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 400


@app.route("/api/fields/<sid>")
def api_fields(sid):
    try:
        return jsonify(ok=True, fields=sess.fields(sid))
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 404


@app.route("/api/apply/<sid>", methods=["POST"])
def api_apply(sid):
    data = request.get_json(silent=True) or {}
    changes = data.get("changes", {})
    if not isinstance(changes, dict):
        return jsonify(ok=False, error="changes 必须是对象"), 400
    try:
        return jsonify(sess.apply(sid, changes))
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 400


@app.route("/api/save/<sid>", methods=["POST"])
def api_save(sid):
    try:
        return jsonify(sess.save(sid))
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 400


@app.route("/api/close/<sid>", methods=["POST"])
def api_close(sid):
    sess.close(sid)
    return jsonify(ok=True)


@app.route("/api/shutdown", methods=["POST"])
def api_shutdown():
    """供页面按钮调用：优雅关闭服务并解除占用。"""
    from main import request_shutdown
    request_shutdown()
    return jsonify(ok=True)
