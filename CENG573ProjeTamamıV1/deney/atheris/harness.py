"""Exercise the pure validation function from the Claude REST API pilot."""

import ast
import json
from pathlib import Path
import re
import sys

import atheris


def load_validator(source):
    tree = ast.parse(source.read_bytes(), filename=str(source))
    patterns = {"EMAIL_RE", "USERNAME_RE"}
    definitions = [
        node for node in tree.body
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id in patterns
    ]
    functions = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "validate"
    ]
    if len(definitions) != len(patterns) or len(functions) != 1:
        raise ValueError("Expected the reviewed validate function and its two patterns.")
    namespace = {"re": re}
    selected = ast.Module(body=[*definitions, *functions], type_ignores=[])
    exec(compile(selected, str(source), "exec"), namespace)
    return atheris.instrument_func(namespace["validate"])


validate = load_validator(Path(__file__).with_name("hedef.py"))


@atheris.instrument_func
def check_record(data):
    try:
        record = json.loads(data)
    except (UnicodeError, ValueError):
        record = {}
    if not isinstance(record, dict):
        record = {}

    for require_all in (True, False):
        before = json.dumps(record, sort_keys=True)
        values, error = validate(record, require_all)
        assert json.dumps(record, sort_keys=True) == before, "Input record changed"
        if error is not None:
            assert isinstance(error, str) and error and values is None
        else:
            assert isinstance(values, dict) and values
            assert values.keys() <= {"username", "email"}
            assert all(isinstance(value, str) for value in values.values())
            if require_all:
                assert values.keys() == {"username", "email"}


if __name__ == "__main__":
    atheris.Setup(sys.argv, check_record)
    atheris.Fuzz()
