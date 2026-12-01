#!/usr/bin/env python3
"""Check the Korean launcher catalogue against the current launcher sources.

Run after merging a new upstream release:

    python3 tools/ko_audit.py

It lists shared-catalogue strings that still lack Korean, Korean entries whose
English text no longer exists in the launcher, printf-specifier mismatches, and
other English-looking launcher literals worth a look.
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "launcher" / "source"
SPEC = re.compile(r"%(?:%|[-+ #0]*\d*(?:\.\d+)?(?:hh|h|ll|l|z|j|t)?[diouxXeEfgGcsp])")
TOKEN = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[{}]|[^\s"\'{}/]+|/',
                   re.S)


ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v"}


def unescape(body):
    out, index = [], 0
    while index < len(body):
        char = body[index]
        if char != "\\":
            out.append(char)
            index += 1
            continue
        follow = body[index + 1]
        if follow == "x":
            end = index + 2
            while end < len(body) and body[end] in "0123456789abcdefABCDEF":
                end += 1
            out.append(chr(int(body[index + 2:end], 16)))
            index = end
        elif follow in "01234567":
            end = index + 1
            while end < len(body) and end < index + 4 and body[end] in "01234567":
                end += 1
            out.append(chr(int(body[index + 1:end], 8)))
            index = end
        else:
            out.append(ESCAPES.get(follow, follow))
            index += 2
    return "".join(out)


def tokens(text):
    """String literals (adjacent ones joined) and braces, comments dropped."""
    pending = None
    for match in TOKEN.finditer(text):
        token = match.group(0)
        if token.startswith("//") or token.startswith("/*"):
            continue
        if token.startswith('"'):
            value = unescape(token[1:-1])
            pending = value if pending is None else pending + value
            continue
        if pending is not None:
            yield ("str", pending)
            pending = None
        yield ("tok", token)
    if pending is not None:
        yield ("str", pending)


def first_strings(text, marker):
    """First string of every innermost {...} entry of the array after marker."""
    body = text[text.index(marker):]
    depth, result, current = 0, [], None
    for kind, value in tokens(body):
        if value == "{":
            depth += 1
            if depth == 2:
                current = []
        elif value == "}":
            if depth == 2 and current:
                result.append(current)
            depth -= 1
            if depth == 0:
                break
        elif kind == "str" and depth == 2:
            current.append(value)
    return result


def main():
    shared = [entry[0] for entry in first_strings(
        (SOURCE / "localization.cpp").read_text(encoding="utf-8"), "constexpr Translation s_text[]")]
    korean = dict((entry[0], entry[1]) for entry in first_strings(
        (SOURCE / "localization_ko.inc").read_text(encoding="utf-8"), "s_koreanText[]"))
    literals = set()
    code = [path for path in SOURCE.glob("*.cpp") if path.name != "localization.cpp"]
    for path in code + list((ROOT / "source" / "switch").glob("*.cpp")):
        literals.update(value for kind, value in tokens(path.read_text(encoding="utf-8")) if kind == "str")

    problems = 0
    missing = [text for text in dict.fromkeys(shared) if text not in korean]
    print(f"Shared catalogue strings without Korean: {len(missing)}")
    for text in missing:
        print(f"  {text!r}")
    problems += len(missing)

    footer_labels = {"Help"}
    stale = [text for text in korean if text not in literals and text not in footer_labels]
    print(f"Korean entries not found as code literals (informational): {len(stale)}")
    for text in stale:
        print(f"  {text!r}")

    for english, text in korean.items():
        if SPEC.findall(english) != SPEC.findall(text):
            print(f"Format mismatch: {english!r} -> {text!r}")
            problems += 1

    candidates = sorted(text for text in literals
                        if text not in korean and re.search(r"[A-Za-z]{3,} [a-z]{2,}", text)
                        and "sdmc:" not in text and not text.startswith("/"))
    print(f"Other English-looking literals without Korean (review only): {len(candidates)}")
    for text in candidates:
        print(f"  {text!r}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
