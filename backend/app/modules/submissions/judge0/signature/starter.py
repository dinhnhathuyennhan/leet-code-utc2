"""Sinh starter code theo chữ ký, giữ đúng dạng LeetCode cho từng ngôn ngữ."""
from app.modules.submissions.judge0.signature.types import Signature, TypeSpec, supported_languages

_PY_SCALAR = {
    "int": "int", "long": "int", "double": "float", "bool": "bool",
    "char": "str", "string": "str", "any": "Any",
}
_JS_SCALAR = {
    "int": "number", "long": "number", "double": "number", "bool": "boolean",
    "char": "character", "string": "string", "any": "*",
}
_CPP_SCALAR = {
    "int": "int", "long": "long long", "double": "double", "bool": "bool",
    "char": "char", "string": "string",
}
_JAVA_SCALAR = {
    "int": "int", "long": "long", "double": "double", "bool": "boolean",
    "char": "char", "string": "String",
}
_C_SCALAR = {
    "int": "int", "long": "long long", "double": "double", "bool": "bool",
    "char": "char", "string": "char*",
}

_INDENT = " " * 4


def python_type(type_spec: TypeSpec | None) -> str:
    if type_spec is None:
        return "None"
    text = _PY_SCALAR[type_spec.base]
    for _ in range(type_spec.dims):
        text = f"List[{text}]"
    return text


def javascript_type(type_spec: TypeSpec | None) -> str:
    if type_spec is None:
        return "void"
    return _JS_SCALAR[type_spec.base] + "[]" * type_spec.dims


def cpp_type(type_spec: TypeSpec | None) -> str:
    if type_spec is None:
        return "void"
    text = _CPP_SCALAR[type_spec.base]
    for _ in range(type_spec.dims):
        text = f"vector<{text}>"
    return text


def java_type(type_spec: TypeSpec | None) -> str:
    if type_spec is None:
        return "void"
    return _JAVA_SCALAR[type_spec.base] + "[]" * type_spec.dims


def c_type(type_spec: TypeSpec | None) -> str:
    """Kiểu C của một giá trị: mảng n chiều thêm n dấu ``*``."""
    if type_spec is None:
        return "void"
    return _C_SCALAR[type_spec.base] + "*" * type_spec.dims


def c_parameters(name: str, type_spec: TypeSpec) -> list[str]:
    """Một tham số chữ ký ⇒ các tham số C (mảng kèm độ dài, như LeetCode)."""
    declarations = [f"{c_type(type_spec)} {name}"]
    if type_spec.dims >= 1:
        declarations.append(f"int {name}Size")
    if type_spec.dims == 2:
        declarations.append(f"int* {name}ColSize")
    return declarations


def c_return_parameters(return_type: TypeSpec | None) -> list[str]:
    if return_type is None or return_type.dims == 0:
        return []
    if return_type.dims == 1:
        return ["int* returnSize"]
    return ["int* returnSize", "int** returnColumnSizes"]


def _in_place_note(signature: Signature) -> str | None:
    """Ghi chú LeetCode cho hàm void sửa tại chỗ tham số đầu tiên."""
    if signature.return_type is None and signature.params:
        return f"Do not return anything, modify {signature.params[0].name} in-place instead."
    return None


def _python_starter(signature: Signature) -> str:
    params = ", ".join(["self"] + [f"{p.name}: {python_type(p.type)}" for p in signature.params])
    note = _in_place_note(signature)
    indent = _INDENT * 2
    body = f'{indent}"""\n{indent}{note}\n{indent}"""\n' if note else f"{indent}\n"
    return (
        "class Solution:\n"
        f"    def {signature.function_name}({params}) -> {python_type(signature.return_type)}:\n"
        f"{body}"
    )


def _javascript_starter(signature: Signature) -> str:
    lines = ["/**"]
    lines += [f" * @param {{{javascript_type(p.type)}}} {p.name}" for p in signature.params]
    if signature.return_type is None:
        note = _in_place_note(signature)
        lines.append(" * @return {void}" + (f" {note}" if note else ""))
    else:
        lines.append(f" * @return {{{javascript_type(signature.return_type)}}}")
    lines.append(" */")
    params = ", ".join(p.name for p in signature.params)
    lines.append(f"var {signature.function_name} = function({params}) {{")
    lines.append(_INDENT)
    lines.append("};")
    return "\n".join(lines) + "\n"


def _cpp_parameter(name: str, type_spec: TypeSpec) -> str:
    text = cpp_type(type_spec)
    # Giống LeetCode: vector truyền tham chiếu, các kiểu khác truyền giá trị.
    return f"{text}& {name}" if type_spec.dims else f"{text} {name}"


def _cpp_starter(signature: Signature) -> str:
    params = ", ".join(_cpp_parameter(p.name, p.type) for p in signature.params)
    return (
        "class Solution {\n"
        "public:\n"
        f"    {cpp_type(signature.return_type)} {signature.function_name}({params}) {{\n"
        f"{_INDENT * 2}\n"
        "    }\n"
        "};\n"
    )


def _java_starter(signature: Signature) -> str:
    params = ", ".join(f"{java_type(p.type)} {p.name}" for p in signature.params)
    return (
        "class Solution {\n"
        f"    public {java_type(signature.return_type)} {signature.function_name}({params}) {{\n"
        f"{_INDENT * 2}\n"
        "    }\n"
        "}\n"
    )


def _c_starter(signature: Signature) -> str:
    params: list[str] = []
    for param in signature.params:
        params += c_parameters(param.name, param.type)
    params += c_return_parameters(signature.return_type)
    header = ""
    return_type = signature.return_type
    if return_type is not None and return_type.dims == 1:
        header = (
            "/**\n"
            " * Note: The returned array must be malloced, assume caller calls free().\n"
            " */\n"
        )
    elif return_type is not None and return_type.dims == 2:
        header = (
            "/**\n"
            " * Return an array of arrays of size *returnSize.\n"
            " * The sizes of the arrays are returned as *returnColumnSizes array.\n"
            " * Note: Both returned array and *columnSizes array must be malloced, "
            "assume caller calls free().\n"
            " */\n"
        )
    return (
        f"{header}{c_type(return_type)} {signature.function_name}({', '.join(params)}) {{\n"
        f"{_INDENT}\n"
        "}\n"
    )


_GENERATORS = {
    "python": _python_starter,
    "javascript": _javascript_starter,
    "c": _c_starter,
    "cpp": _cpp_starter,
    "java": _java_starter,
}


def generate_starter(signature: Signature, language: str) -> str:
    return _GENERATORS[language](signature)


def generate_starters(signature: Signature) -> dict[str, str]:
    """Starter code cho mọi ngôn ngữ chữ ký hỗ trợ."""
    return {
        language: generate_starter(signature, language)
        for language in supported_languages(signature)
    }
