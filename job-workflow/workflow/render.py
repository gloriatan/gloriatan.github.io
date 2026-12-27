"""排版：填 LaTeX 模板，编译 PDF，检查页数和缺字。"""
import re
import shutil
import subprocess
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / "templates/resume.tex"
SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
           "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}


def tex(text):
    return "".join(SPECIAL.get(c, c) for c in str(text))


def fill(resume, title, draft):
    group = {f["id"]: f["group"] for f in resume["facts"]}
    order, sections = [], {}
    for b in draft["bullets"]:
        g = group[b["facts"][0]]
        if g not in sections:
            order.append(g)
            sections[g] = []
        sections[g].append(rf"\item {tex(b['text'])}")
    body = "\n".join(f"\\subsection*{{{tex(g)}}}\n\\begin{{itemize}}\n" + "\n".join(sections[g]) + "\n\\end{itemize}"
                     for g in order)
    values = dict(NAME=tex(resume["name"]), CONTACT=tex(resume["contact"]), EDUCATION=tex(resume["education"]),
                  TITLE=tex(title), SUMMARY=tex(draft["summary"]), SKILLS=tex(" · ".join(draft["skills"])), BODY=body)
    return re.sub(r"@@(\w+)@@", lambda m: values[m[1]], TEMPLATE.read_text(encoding="utf-8"))


def compile_pdf(source, folder):
    """返回 (pdf 路径, 页数)。编译失败、缺字或超过一页都报错。"""
    if not shutil.which("xelatex"):
        raise RuntimeError("没有安装 xelatex")
    folder = Path(folder)
    (folder / "resume.tex").write_text(source, encoding="utf-8")
    p = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", "-no-shell-escape", "resume.tex"],
                       cwd=folder, capture_output=True, text=True, errors="replace", timeout=120)
    log = (folder / "resume.log").read_text(encoding="utf-8", errors="replace")
    if p.returncode:
        raise RuntimeError("编译失败：" + " ".join(l for l in log.splitlines() if l.startswith("!"))[:300])
    if "Missing character" in log:
        (folder / "resume.pdf").unlink()
        raise RuntimeError("字体缺字")
    pages = int(re.search(r"Output written on .*?\((\d+) page", log, re.S)[1])
    if pages > 1:
        (folder / "resume.pdf").unlink()
        raise RuntimeError(f"简历有 {pages} 页，应为 1 页")
    return folder / "resume.pdf", pages
