"""Exercise form validation in an isolated Flask request context."""

import ast
import json
from pathlib import Path
import re
import sys

import atheris
from flask import Flask, request


ROOT = Path(__file__).resolve().parent
SPEC = json.loads((ROOT / "hedef.json").read_text())
FORM_APP = Flask(__name__)


def load_target():
    source = ROOT / "hedef.py"
    tree = ast.parse(source.read_bytes(), filename=str(source))
    constants = set(SPEC["dependencies"])
    definitions = [
        node for node in tree.body
        if isinstance(node, ast.Assign) and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name) and node.targets[0].id in constants
    ]
    assert len(definitions) == len(constants), "Expected validation constants"
    requested_name = SPEC["function"].split(":", 1)[0]
    hits = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == requested_name]
    assert len(hits) == 1, "Expected one validation function"
    node, = hits
    if SPEC["profile"] == "registration-form":
        # Keep the original POST validation statements and stop at the storage branch.
        outer, *rest = node.body
        assert isinstance(outer, ast.If) and ast.unparse(outer.test) == "request.method == 'POST'"
        boundary, = [i for i, stmt in enumerate(outer.body)
                     if isinstance(stmt, ast.If) and ast.unparse(stmt.test) == "error is None"]
        assert boundary > 0 and rest, "Expected the registration storage boundary"
        node.body = [*outer.body[:boundary], ast.Return(value=ast.Name(id="error", ctx=ast.Load()))]
    node.decorator_list = []
    namespace = {"request": request, "re": re}
    module = ast.fix_missing_locations(ast.Module(body=[*definitions, node], type_ignores=[]))
    exec(compile(module, str(source), "exec"), namespace)
    return atheris.instrument_func(namespace[requested_name]), namespace


target, constants = load_target()


def text_field(record, key, limit, extra=""):
    raw = record.get(key)
    if not isinstance(raw, str):
        return ""
    return "".join(ch for ch in raw if ch.isascii() and (ch.isalnum() or ch in " " + extra))[:limit]


def repeated_field(record, key, limit):
    text = text_field(record, key, limit)
    length = record.get(f"{key}_length")
    if type(length) is int:
        return (text[:1] or "a") * min(max(0, length), limit)
    return text


def check_registration(record):
    form = {
        "username": text_field(record, "username", 42, "_-"),
        "email": text_field(record, "email", 96, "@._-"),
        "password": text_field(record, "password", 42, "!"),
        "confirm_password": text_field(record, "confirm_password", 42, "!"),
    }
    username = form["username"].strip()
    email = form["email"].strip().lower()
    password = form["password"]
    expected = (
        re.fullmatch(r"[A-Za-z0-9_]{3,30}", username) is not None
        and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) is not None
        and len(password) >= 6
        and password == form["confirm_password"]
    )
    with FORM_APP.test_request_context("/register", method="POST", data=form):
        error = target()
    assert (error is None) == expected, "Unexpected registration validation decision"
    if not expected:
        assert isinstance(error, str) and error, "Expected a validation message"


def check_content(record):
    has_title = SPEC["profile"] == "post-form"
    content_max = constants["CONTENT_MAX" if has_title else "COMMENT_MAX"]
    form = {"content": repeated_field(record, "content", content_max + 1)}
    if has_title:
        title_max = constants["TITLE_MAX"]
        form["title"] = repeated_field(record, "title", title_max + 1)
    with FORM_APP.test_request_context("/", method="POST", data=form):
        *values, error = target()
    expected_values = [form["title"].strip(), form["content"].strip()] if has_title else [form["content"].strip()]
    expected = 1 <= len(expected_values[-1]) <= content_max
    if has_title:
        expected = expected and 1 <= len(expected_values[0]) <= title_max
    if expected:
        assert values == expected_values and error is None, "Unexpected accepted form result"
    else:
        assert values == [None] * len(expected_values) and isinstance(error, str) and error, "Expected form rejection"


@atheris.instrument_func
def check_input(data):
    try:
        record = json.loads(data)
    except (ValueError, UnicodeError):
        record = {}
    if not isinstance(record, dict):
        record = {}
    if SPEC["profile"] == "registration-form":
        check_registration(record)
    else:
        check_content(record)


if __name__ == "__main__":
    atheris.Setup(sys.argv, check_input)
    atheris.Fuzz()
