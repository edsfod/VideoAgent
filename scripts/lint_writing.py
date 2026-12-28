"""检查仓库里的文字是不是写成了过程记录（docs/writing.md）。

扫：docs/（不含 archive、user-notes、releases 和 release-log.md）、.claude/rules/、README.md、ARCHITECTURE.md、PRIVACY.md，以及代码里的注释和文档字符串
（src/、tests/、scripts/、packaging/、gui/src、gui/test、gui/scripts、.github/）。
找：归给用户的引语、「Claude 判断」这类过程标记、带钟点的过程记录、指向已归档旧文档的引用、文档里决定的出处和日期，以及代码注释里「谁哪天说了什么」。

用法：
    python scripts/lint_writing.py [--root 目录]              # 全部查一遍，有问题时退出码 1
    python scripts/lint_writing.py [--root 目录] 文件...       # 只查给定的文件（不在范围内的跳过）
    python scripts/lint_writing.py [--root 目录] --staged     # 查这次要提交的文件（git pre-commit 钩子用）
    python scripts/lint_writing.py --message F                # 查提交信息（git commit-msg 钩子用：只查归给用户的引语）
    python scripts/lint_writing.py [--root 目录] --hook       # Claude Code 钩子：从标准输入读工具调用，查刚写的文件；
                                                              # Bash 调用后查工作区里改过的文件。有问题时退出码 2，说明写到标准错误
"""

from __future__ import annotations

import argparse
import ast
import io
import json
import re
import subprocess
import sys
import tokenize
from pathlib import Path

DEFAULT_ROOT = Path(__file__).resolve().parent.parent

DOC_DIRS = ['docs', '.claude/rules']
DOC_FILES = ['README.md', 'ARCHITECTURE.md', 'PRIVACY.md']
DOC_EXCLUDE = ['docs/archive', 'docs/user-notes', 'docs/releases']
CODE_DIRS = ['src', 'tests', 'scripts', 'packaging', 'gui/src', 'gui/test', 'gui/scripts', '.github']
CODE_SUFFIXES = {'.py', '.js', '.ts', '.sh', '.ps1', '.yml', '.nsh', '.html', '.css'}
SKIP_PARTS = {'.venv', '__pycache__', 'node_modules'}

QUOTE = r'["“「『]'
RULES_ANY = [
  (
    '归给用户的引语',
    re.compile(r'用户[^。；\n]{0,24}[：:]\s*' + QUOTE + r'|\buser\b[^.;\n]{0,40}[：:]\s*' + QUOTE, re.IGNORECASE),
  ),
  ('过程标记', re.compile(r"Claude judgment|Claude 判断|Claude's proposal|等用户定")),
  (
    '已归档的旧文档路径',
    re.compile(r'\bdocs/(?:product-rules\.md|working-rules\.md|decisions/)|(?:\(|\.\./)decisions/'),
  ),
]
RULES_DOC = [
  ('带钟点的过程记录', re.compile(r'20\d\d-\d\d-\d\d \d{1,2}:\d{2}(?!:)')),
  ('文档里写了决定的日期（日期写进提交信息）', re.compile(r'（用户 ?20\d\d-\d\d-\d\d ?定')),
]
RULES_CODE = [
  (
    '代码注释记谁哪天说了什么',
    re.compile(
      r'\buser\s+(?:decision|request|report|correction|question)s?\b|\(\s*user\s*,\s*20\d\d|'
      r'\buser\s+(?:chose|asked|said|wanted|rejected|approved)\b[^.\n]{0,60}20\d\d-\d\d-\d\d|'
      r'用户\s*20\d\d-\d\d-\d\d\s*定',
      re.IGNORECASE,
    ),
  ),
]
LINE_COMMENT = re.compile(r'(#|//)')
# A block comment starts at the start of a line or after a space, so `dist/*.whl` or the regex /\/*$/ opens none.
BLOCK_START = re.compile(r'(?:^|\s)(/\*|<!--)')
BLOCK_SUFFIXES = {'.js', '.ts', '.css', '.nsh', '.html'}  # the languages that have block comments


def _skipped(path: Path) -> bool:
  return bool(SKIP_PARTS & set(path.parts))


def _allow(root: Path) -> set[Path]:
  # 规定这条规则本身的地方，以及只追加的发布检查记录
  return {
    root / 'docs' / 'writing.md',
    root / 'docs' / 'release-log.md',
    Path(__file__).resolve(),
  }


def doc_files(root: Path) -> list[Path]:
  excluded = [root / name for name in DOC_EXCLUDE]
  out = [root / name for name in DOC_FILES if (root / name).exists()]
  for rel in DOC_DIRS:
    out += [p for p in (root / rel).rglob('*.md') if not any(ex in p.parents for ex in excluded)]
  return out


def _script(path: Path) -> bool:
  """没有扩展名、第一行是 #! 的脚本（如 scripts/githooks/ 下的钩子），按 shell 注释查。"""
  if path.suffix or not path.is_file():
    return False
  with path.open('rb') as f:
    return f.read(2) == b'#!'


def code_files(root: Path) -> list[Path]:
  out: list[Path] = []
  for rel in CODE_DIRS:
    out += [p for p in (root / rel).rglob('*') if (p.suffix in CODE_SUFFIXES or _script(p)) and not _skipped(p)]
  return out


def _python_comment_lines(text: str) -> list[tuple[int, str]]:
  """Python 里的 # 注释行和文档字符串行（含多行 docstring 中间行）。"""
  lines = text.splitlines()
  chosen: set[int] = set()
  try:
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
      if tok.type == tokenize.COMMENT:
        chosen.add(tok.start[0])
  except tokenize.TokenError:
    pass
  try:
    tree = ast.parse(text)
    for node in ast.walk(tree):
      if (
        isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
        and isinstance(node.body[0].value.value, str)
      ):
        expr = node.body[0]
        for lineno in range(expr.lineno, (expr.end_lineno or expr.lineno) + 1):
          chosen.add(lineno)
  except SyntaxError:
    return [(no, line) for no, line in enumerate(lines, 1) if '#' in line or '"""' in line or "'''" in line]
  return [(no, lines[no - 1]) for no in sorted(chosen) if 1 <= no <= len(lines)]


def _other_comment_lines(text: str, blocks: bool = True) -> list[tuple[int, str]]:
  """非 Python 代码里的单行注释和 /* ... */、<!-- ... --> 块注释行；`blocks` 为假时（shell、YAML 这类没有块注释的）只认单行注释。"""
  out: list[tuple[int, str]] = []
  in_block: str | None = None
  for no, line in enumerate(text.splitlines(), 1):
    if in_block:
      out.append((no, line))
      if in_block in line:
        in_block = None
      continue
    start = BLOCK_START.search(line) if blocks else None
    if start:
      out.append((no, line))
      end = '*/' if start[1] == '/*' else '-->'
      if end not in line[start.end() :]:
        in_block = end
    elif LINE_COMMENT.search(line):
      out.append((no, line))
  return out


def check(path: Path, is_doc: bool, root: Path) -> list[str]:
  problems = []
  text = path.read_text(encoding='utf-8', errors='replace')
  if is_doc:
    rules = RULES_ANY + RULES_DOC
    targets = list(enumerate(text.splitlines(), 1))
  else:
    rules = RULES_ANY + RULES_CODE
    if path.suffix == '.py':
      targets = _python_comment_lines(text)
    else:
      targets = _other_comment_lines(text, blocks=path.suffix in BLOCK_SUFFIXES)
  for no, line in targets:
    for name, pattern in rules:
      if pattern.search(line):
        problems.append(f'{path.relative_to(root).as_posix()}:{no}: {name}: {line.strip()[:100]}')
  return problems


def in_scope(path: Path, root: Path) -> bool | None:
  """在检查范围内：文档返回 True，代码返回 False；不在范围内返回 None。"""
  path = path.resolve()
  root = root.resolve()
  if path in _allow(root) or _skipped(path):
    return None
  doc_roots = [root / name for name in DOC_FILES]
  doc_dirs = [root / name for name in DOC_DIRS]
  doc_excluded = [root / name for name in DOC_EXCLUDE]
  if (
    path.suffix == '.md'
    and (path in doc_roots or any(d in path.parents for d in doc_dirs))
    and not any(ex in path.parents for ex in doc_excluded)
  ):
    return True
  code_dirs = [root / name for name in CODE_DIRS]
  if (path.suffix in CODE_SUFFIXES or _script(path)) and any(d in path.parents for d in code_dirs):
    return False
  return None


def git_paths(root: Path, *args: str) -> list[Path]:
  out = subprocess.run(
    ['git', *args], check=False, cwd=root, capture_output=True, text=True, encoding='utf-8'
  ).stdout
  return [root / line.strip() for line in out.splitlines() if line.strip()]


def changed_paths(root: Path) -> list[Path]:
  """工作区里改过和新加的文件（含暂存的）。"""
  return git_paths(root, 'diff', '--name-only', '--diff-filter=ACMR', 'HEAD') + git_paths(
    root, 'ls-files', '--others', '--exclude-standard'
  )


def lint(paths: list[Path], root: Path) -> list[str]:
  problems: list[str] = []
  root = root.resolve()
  for path in dict.fromkeys(p.resolve() for p in paths):
    kind = in_scope(path, root) if path.exists() else None
    if kind is not None:
      problems += check(path, kind, root)
  return problems


def check_message(text: str) -> list[str]:
  name, pattern = RULES_ANY[0]
  return [
    f'提交信息第 {no} 行: {name}: {line.strip()[:100]}'
    for no, line in enumerate(text.splitlines(), 1)
    if not line.startswith('#') and pattern.search(line)
  ]


def hook(root: Path) -> int:
  try:
    event = json.load(sys.stdin)
  except ValueError:
    return 0
  tool = event.get('tool_name', '')
  tool_input = event.get('tool_input') or {}
  if tool in ('Write', 'Edit', 'MultiEdit') and tool_input.get('file_path'):
    raw = re.sub(r'^/([a-zA-Z])/', r'\1:/', tool_input['file_path'])  # Git Bash 风格的 /c/... 也认
    problems = lint([Path(raw)], root)
  elif tool == 'Bash':
    problems = lint(changed_paths(root), root)
  else:
    return 0
  if not problems:
    return 0
  print(
    '写法检查（docs/writing.md）没通过：写规整后的说法，不抄用户原话、不记讨论经过。改掉下面这些：', file=sys.stderr
  )
  for msg in problems:
    print(msg, file=sys.stderr)
  return 2


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description='检查仓库里的文字是不是写成了过程记录（docs/writing.md）。')
  parser.add_argument('--root', type=Path, default=DEFAULT_ROOT, help='要检查的仓库根目录（默认是本脚本所在的仓库）')
  mode = parser.add_mutually_exclusive_group()
  mode.add_argument('--hook', action='store_true', help='从标准输入读 Claude Code 工具调用，查刚写的文件')
  mode.add_argument('--message', metavar='FILE', help='只查提交信息文件')
  mode.add_argument('--staged', action='store_true', help='查这次要提交的文件')
  parser.add_argument('files', nargs='*', help='只查给定的文件')
  args = parser.parse_args(argv)
  root = args.root.resolve()

  if args.hook:
    return hook(root)
  quiet = bool(args.message or args.staged)
  if args.message:
    problems = check_message(Path(args.message).read_text(encoding='utf-8', errors='replace'))
  elif args.staged:
    problems = lint(git_paths(root, 'diff', '--cached', '--name-only', '--diff-filter=ACMR'), root)
  elif args.files:
    problems = lint([Path(a) for a in args.files], root)
  else:
    problems = lint(doc_files(root) + code_files(root), root)
  for msg in problems:
    print(msg, file=sys.stderr if quiet else sys.stdout)
  if quiet:
    if problems:
      print('写法检查没通过（docs/writing.md）：改掉上面这些再提交。', file=sys.stderr)
  else:
    print(f'共 {len(problems)} 处' if problems else '没有发现问题')
  return 1 if problems else 0


if __name__ == '__main__':
  sys.exit(main(sys.argv[1:]))
