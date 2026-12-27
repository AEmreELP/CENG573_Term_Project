"""Exercise a reviewed pure Python application function with synthetic records."""

import ast
from decimal import Decimal, InvalidOperation
import json
import math
from pathlib import Path
import re
import sys

import atheris


HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE / "hedef.json").read_text())
FIELD_ARGUMENTS = {
    "passwords": ("password", "confirm"),
    "title": ("title",),
    "registration": ("username", "email", "password"),
    "registration-role": ("username", "email", "password", "role"),
    "post": ("title", "content"),
    "checkout": ("customer_name", "customer_email", "shipping_address"),
}


def load_target():
    source = HERE / "hedef.py"
    tree = ast.parse(source.read_bytes(), filename=str(source))
    definitions = {}
    for scope in [tree, *(node for node in tree.body if isinstance(node, ast.FunctionDef)
                           and node.name == "create_app")]:
        for node in scope.body:
            if isinstance(node, ast.FunctionDef):
                definitions[node.name] = node
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                definitions[node.targets[0].id] = node

    names = [*SPEC["dependencies"], SPEC["function"]]
    selected = [definitions[name] for name in names]
    for node in selected:
        if isinstance(node, ast.FunctionDef) and node.decorator_list:
            raise ValueError("Target or dependency has an unexpected decorator.")
    namespace = {"re": re, "math": math, "Decimal": Decimal, "InvalidOperation": InvalidOperation}
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(source), "exec"), namespace)
    for name, node in zip(names, selected):
        if isinstance(node, ast.FunctionDef):
            atheris.instrument_func(namespace[name])
    return namespace[SPEC["function"]]


target = load_target()


def argument_sets(record, profile):
    form = {key: value for key, value in record.items() if isinstance(value, str)}
    if profile == "record":
        return [(record, True), (record, False)]
    if profile == "payload":
        return [(record, False, None), (record, True, SPEC["sample"])]
    if profile == "form":
        return [(form,)]
    if profile == "size":
        number = record.get("size")
        return [(min(abs(number), 10**12) if type(number) is int else 0,)]
    if profile == "search":
        text = form.get("title", "")
        return [("".join(ch for ch in text if ch.isalnum() or ch == " "),)]
    if profile.startswith("raw-"):
        return [(record.get(profile.removeprefix("raw-")),)]
    return [tuple(form.get(key, "") for key in FIELD_ARGUMENTS[profile])]


def check_result(value, contract):
    if contract == "text":
        assert isinstance(value, str)
    elif contract == "optional-text":
        assert value is None or isinstance(value, str)
    elif contract == "errors":
        assert isinstance(value, dict)
    else:
        size = {"pair": 2, "triple": 3}[contract]
        assert isinstance(value, tuple) and len(value) == size


@atheris.instrument_func
def check_record(data):
    try:
        record = json.loads(data)
    except (ValueError, UnicodeError):
        record = {}
    if not isinstance(record, dict):
        record = {}
    before = json.dumps(record, sort_keys=True)
    for args in argument_sets(record, SPEC["profile"]):
        snapshot = json.dumps(args, sort_keys=True)
        result = target(*args)
        check_result(result, SPEC["contract"])
        assert json.dumps(args, sort_keys=True) == snapshot, "Input argument changed"
    assert json.dumps(record, sort_keys=True) == before, "Input record changed"


if __name__ == "__main__":
    atheris.Setup(sys.argv, check_record)
    atheris.Fuzz()
