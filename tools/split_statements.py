"""Tiny code formatter: puts every statement on its own line (splits `a; b` and one-line `if x: y` bodies).
Safe by construction: each file is rewritten only if the new code parses to the IDENTICAL syntax tree (ast.dump comparison).
    python tools/split_statements.py file1.py file2.py ..."""
import ast, io, sys, tokenize
COMPOUND = {"if", "elif", "else", "for", "while", "try", "except", "finally", "with", "def", "class", "async"}

def reformat(src):
    toks = list(tokenize.generate_tokens(io.StringIO(src).readline)); starts = [0]
    for ln in src.splitlines(keepends=True): starts.append(starts[-1] + len(ln))
    off = lambda pos: starts[pos[0] - 1] + pos[1]; edits = []; logical = []
    def handle(sig):
        if not sig: return
        depth, info = 0, []
        for t in sig:
            if t.type == tokenize.OP and t.string in "([{": depth += 1
            info.append((t, depth))
            if t.type == tokenize.OP and t.string in ")]}": depth -= 1
        d0 = [(i, t) for i, (t, d) in enumerate(info) if d == 0 or (t.type == tokenize.OP and t.string in ")]}" and d == 1)]       # tokens at bracket depth 0
        depth_of = lambda i: info[i][1] - (1 if info[i][0].type == tokenize.OP and info[i][0].string in ")]}" else 0)
        semis = [i for i, (t, _) in enumerate(info) if t.type == tokenize.OP and t.string == ";" and depth_of(i) == 0]
        first = sig[0]; indent = first.start[1]; body_from = 0
        if first.type == tokenize.NAME and first.string in COMPOUND:
            colon = next((i for i, (t, _) in enumerate(info) if t.type == tokenize.OP and t.string == ":" and depth_of(i) == 0), None)
            if colon is None or any(t.string == "lambda" for t, _ in info[:colon]) or colon == len(sig) - 1: return
            edits.append((off(sig[colon].end), off(sig[colon + 1].start), "\n" + " " * (indent + 4))); body_from, ind = colon + 1, indent + 4
        else: ind = indent
        for i in [s for s in semis if s > body_from]:
            if i == len(sig) - 1: edits.append((off(sig[i].start), off(sig[i].end), ""))
            else: edits.append((off(sig[i].start), off(sig[i + 1].start), "\n" + " " * ind))
    for t in toks:
        if t.type == tokenize.ENDMARKER: break
        if t.type == tokenize.NEWLINE: handle([x for x in logical if x.type not in (tokenize.NL, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT)]); logical = []
        else: logical.append(t)
    for a, b, r in sorted(edits, reverse=True): src = src[:a] + r + src[b:]
    return src

if __name__ == "__main__":
    for path in sys.argv[1:]:
        old = open(path, encoding="utf-8").read()
        try: new = reformat(old)
        except Exception as e: print(f"skip {path}: {e}"); continue
        if ast.dump(ast.parse(old)) != ast.dump(ast.parse(new)): print(f"SKIPPED {path}: syntax tree would change"); continue
        open(path, "w", encoding="utf-8").write(new); print(f"{path}: {old.count(chr(10))} -> {new.count(chr(10))} lines")
