"""Every Python file of the release can be compiled by Python 3.11, the Python of the data environment `eeg_data`
(manifest of the v4.6 build: python 3.11.18). Added in release 4.7.1 after `--v47-build` stopped on an f-string that only
Python 3.12+ accepts (code/build47.py, release 4.7.0).

    python tests/test_py311_syntax.py

1. compile(): every .py file under code/, tests/, tools/ and docs/ (tools/ and docs/ since release 4.9.3) compiles
   with the running Python, with no warning (an invalid escape such as \\P in a docstring warns). Run in `eeg_data`
   (3.11), this is the decisive check.
2. Under Python 3.12+ (Anaconda base) the same files are scanned for the f-string forms of PEP 701 that Python 3.11
   rejects: a string inside a replacement field that contains the quote of an enclosing f-string, a backslash or a
   comment inside a replacement field, and a line break inside a replacement field of a single-quoted f-string.
"""
import os
import sys
import tokenize
import warnings

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DIRS = ("code", "tests", "tools", "docs")      # tools/ and docs/ since release 4.9.3 (D2)


def py_files():
    out = []
    for d in DIRS:
        for name in sorted(os.listdir(os.path.join(ROOT, d))):
            if name.endswith(".py"):
                out.append(os.path.join(ROOT, d, name))
    return out


def _delimiter(token_text):
    """Quote of an f-string start token such as f', rf\"\"\" or F\"."""
    q = token_text.lstrip("rRfFbBuU")
    return q[:3] if q[:3] in ('"""', "'''") else q[:1]


def pep701_findings(path):
    """(line, message) for every f-string form that Python 3.11 cannot parse. Needs Python 3.12+ (FSTRING_* tokens)."""
    found = []
    stack = []  # one entry per open f-string: [delimiter, brace depth inside it]
    with open(path, "rb") as fh:
        tokens = list(tokenize.tokenize(fh.readline))
    for tok in tokens:
        name = tokenize.tok_name[tok.type]
        if name == "FSTRING_START":
            if stack and stack[-1][1] > 0:
                for delim, _ in stack:
                    if delim in _delimiter(tok.string):
                        found.append((tok.start[0], f"nested f-string uses the quote {delim} of an enclosing f-string"))
                        break
            stack.append([_delimiter(tok.string), 0])
            continue
        if not stack:
            continue
        if name == "FSTRING_END":
            stack.pop()
            continue
        if name == "FSTRING_MIDDLE":
            continue
        if name == "OP" and tok.string == "{":
            stack[-1][1] += 1
        elif name == "OP" and tok.string == "}":
            stack[-1][1] = max(0, stack[-1][1] - 1)
        if stack[-1][1] == 0:
            continue
        # inside a replacement field
        if name == "STRING":
            for delim, _ in stack:
                if delim in tok.string:
                    found.append((tok.start[0], f"string {tok.string[:20]} inside a replacement field contains the quote "
                                                f"{delim} of an enclosing f-string"))
                    break
        if "\\" in tok.string:
            found.append((tok.start[0], "backslash inside a replacement field"))
        if name == "COMMENT":
            found.append((tok.start[0], "comment inside a replacement field"))
        if name == "NL" and len(stack[-1][0]) == 1:
            found.append((tok.start[0], "line break inside a replacement field of a single-quoted f-string"))
    return found


def test_compile():
    bad = []
    for p in py_files():
        with open(p, "rb") as fh:
            src = fh.read()
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", SyntaxWarning)
                warnings.simplefilter("error", DeprecationWarning)
                compile(src, p, "exec", dont_inherit=True)
        except SyntaxError as e:
            bad.append(f"{os.path.relpath(p, ROOT)} line {e.lineno}: {e.msg}")
        except (SyntaxWarning, DeprecationWarning) as e:
            bad.append(f"{os.path.relpath(p, ROOT)}: {type(e).__name__}: {e}")
    assert not bad, "\n".join(bad)
    per_dir = {d: sum(1 for p in py_files() if os.path.relpath(p, ROOT).split(os.sep)[0] == d) for d in DIRS}
    assert all(per_dir.values()), f"a folder of DIRS has no .py file (the scan would miss it): {per_dir}"
    print(f" 1. {len(py_files())} files compile with Python {sys.version.split()[0]}, no warning")


def test_pep701():
    if sys.version_info < (3, 12):
        print(" 2. skipped: Python < 3.12 has no f-string tokens (check 1 is the decisive one here)")
        return
    bad = []
    for p in py_files():
        for line, msg in pep701_findings(p):
            bad.append(f"{os.path.relpath(p, ROOT)} line {line}: {msg}")
    assert not bad, "\n".join(bad)
    # the detector itself finds the forms it is meant to find
    import tempfile
    samples = {
        "x = f'{d['a']}'\n": 1,
        "x = f\"{d[\"a\"]}\"\n": 1,
        "x = f'{\"\\n\".join(y)}'\n": 1,
        "x = f'{y # c\n}'\n": 2,
        "x = f\"{d['a']}\"\n": 0,
        "x = f\"\"\"{d[\"a\"]}\"\"\"\n": 0,
        "x = f'{y:>{w}}' + f\"{g(f'{z}')}\"\n": 0,
    }
    for src, n in samples.items():
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as fh:
            fh.write(src)
        try:
            got = pep701_findings(fh.name)
        finally:
            os.remove(fh.name)
        assert (len(got) > 0) == (n > 0), (src, got)
    print(f" 2. no Python 3.12-only f-string in {len(py_files())} files (detector checked on 7 samples)")


if __name__ == "__main__":
    test_compile()
    test_pep701()
    print("OK")
