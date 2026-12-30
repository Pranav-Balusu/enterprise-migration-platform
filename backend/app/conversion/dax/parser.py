"""Tokenizer and recursive-descent parser for a subset of QlikView expressions.

Anything outside the subset raises Unsupported, so it is reported instead of guessed.
Nodes are tuples: (kind, ...).
"""

import re


class Unsupported(ValueError):
    """The expression uses something the converter does not handle."""


_TOKEN = re.compile(
    r"\s*(?:(?P<number>\d+(?:\.\d+)?)|(?P<string>'[^']*')|(?P<field>\[[^\]]+\])"
    r"|(?P<name>[A-Za-z_][A-Za-z0-9_.]*)|(?P<op><>|<=|>=|[-+*/=<>&(),{}]))"
)

_LEVELS = (("or",), ("and",), ("=", "<>", "<", ">", "<=", ">="), ("&",), ("+", "-"), ("*", "/"))


def tokenize(text: str) -> list[tuple[str, str]]:
    tokens, position, text = [], 0, text.strip()
    while position < len(text):
        match = _TOKEN.match(text, position)
        if not match:
            raise Unsupported(f"unrecognised syntax at: {text[position:position + 15]!r}")
        kind = match.lastgroup
        tokens.append((kind, match.group(kind)))
        position = match.end()
    return tokens


class _Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.index = 0

    def peek(self) -> str:
        return self.tokens[self.index][1].lower() if self.index < len(self.tokens) else ""

    def take(self, expected: str | None = None) -> tuple[str, str]:
        if self.index >= len(self.tokens):
            raise Unsupported("expression ends unexpectedly")
        token = self.tokens[self.index]
        if expected and token[1].lower() != expected:
            raise Unsupported(f"expected {expected!r} but found {token[1]!r}")
        self.index += 1
        return token

    def expression(self, level: int = 0):
        if level == len(_LEVELS):
            return self.unary()
        node = self.expression(level + 1)
        while self.peek() in _LEVELS[level]:
            operator = self.take()[1].lower()
            node = ("binary", operator, node, self.expression(level + 1))
        return node

    def unary(self):
        if self.peek() in ("-", "not"):
            return ("unary", self.take()[1].lower(), self.unary())
        kind, value = self.take()
        if kind == "number":
            return ("number", value)
        if kind == "string":
            return ("string", value[1:-1])
        if kind == "field":
            return ("field", value[1:-1])
        if value == "(":
            node = self.expression()
            self.take(")")
            return ("group", node)
        if kind != "name":
            raise Unsupported(f"unexpected {value!r}")
        if self.peek() != "(":
            return ("field", value)
        return self.call(value.lower())

    def call(self, name: str):
        self.take("(")
        filters = self.set_analysis() if self.peek() == "{" else []
        distinct = self.peek() == "distinct"
        if distinct:
            self.take()
        if self.peek() == "total":
            raise Unsupported("TOTAL qualifier")
        arguments = []
        while self.peek() != ")":
            arguments.append(self.expression())
            if self.peek() != ")":
                self.take(",")
        self.take(")")
        return ("call", name, arguments, distinct, filters)

    def set_analysis(self):
        """Only {<Field={v1,v2}, ...>} with literal values is understood."""
        self.take("{")
        self.take("<")
        filters = []
        while True:
            kind, field = self.take()
            if kind not in ("name", "field"):
                raise Unsupported("set analysis form")
            self.take("=")
            self.take("{")
            values = []
            while True:
                kind, value = self.take()
                if kind not in ("number", "string"):
                    raise Unsupported("set analysis values other than literals")
                values.append((kind, value.strip("'")))
                separator = self.take()[1]
                if separator == "}":
                    break
                if separator != ",":
                    raise Unsupported("set analysis value list")
            filters.append((field.strip("[]"), values))
            if self.peek() != ",":
                break
            self.take()
        self.take(">")
        self.take("}")
        return filters


def parse(text: str):
    if "$(" in text:
        raise Unsupported("variable expansion $( )")
    parser = _Parser(tokenize(text))
    node = parser.expression()
    if parser.index != len(parser.tokens):
        raise Unsupported(f"unexpected {parser.peek()!r}")
    return node
