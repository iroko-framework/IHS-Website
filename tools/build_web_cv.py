#!/usr/bin/env python3
"""Build the public selected CV: cv.html -> vault note -> crimson .docx -> PDF.

Run from the repo root:  python tools/build_web_cv.py

Writes assets/Fagbemi-CV-selected.pdf and the vault note it is built from (both
overwritten each run). Needs Microsoft Word, and from the vault: the Word renderer,
the resume template and the list of text that must never be published.
Commit and push the PDF to publish it.
"""
import datetime
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from xml.sax.saxutils import escape

sys.dont_write_bytecode = True  # no __pycache__ in the vault
SCRIPTS = Path(__file__).resolve().parent
REPO = SCRIPTS.parent
VAULT = Path.home() / "Dropbox" / "IHS-Knowledge" / "IHS-Vault" / "Main-Vault"
PANDOC = VAULT / "04_Research_Program" / "Research_Tooling" / "Pandoc"
NEVER_PUBLISH = PANDOC / "Scripts" / "web_cv_never_publish.txt"
NOTE = VAULT / "08_Fellowship" / "CV" / "cv-selected-web.md"
TEMPLATE = PANDOC / "Templates" / "Word" / "application-crimson-nov-2026.docx"
PDF = REPO / "assets" / "Fagbemi-CV-selected.pdf"
NAME = "Délé Fágbèmí Ọ̀."
EMAIL = "senior.curator" + "@" + "irokosociety.org"
VOID = {"br", "hr", "meta", "link", "img", "input"}


class Node:
    def __init__(self, tag, attrs):
        self.tag, self.cls, self.kids = tag, dict(attrs).get("class", ""), []


class Tree(HTMLParser):
    def __init__(self):
        super().__init__()
        self.root = Node("root", [])
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs)
        self.stack[-1].kids.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].kids.append(data)


def find(node, cls):
    for kid in node.kids:
        if isinstance(kid, Node):
            if cls in kid.cls.split():
                return kid
            hit = find(kid, cls)
            if hit:
                return hit


def tidy(s):
    s = re.sub(r"\s+", " ", s).strip()
    s = s.replace("★ ", "").replace(" — ", ": ").replace("—", ", ")
    return s


def text(node, skip=()):
    """Inline text of a node; <em> becomes *italic*, <br> a space."""
    if isinstance(node, str):
        return node
    if node.tag in skip:
        return ""
    if node.tag == "br":
        return " "
    inner = "".join(text(k, skip) for k in node.kids)
    if node.tag == "em" and inner.strip():
        return "*%s*" % inner.strip()
    return inner


def years(raw):
    raw = tidy(raw)
    if raw.endswith("–"):
        return raw.rstrip(" –") + "–present"
    return raw.replace(" – ", "–")


def sentence(s):
    if not s or s.rstrip("*”\"").endswith((".", "?", "!")):
        return s
    return s[:-1] + ".”" if s.endswith("”") else s + "."


def parts(row):
    year = years(text(find(row, "cv-year")))
    item = find(row, "cv-item")
    title, venue, rest = "", "", ""
    for kid in item.kids:
        if isinstance(kid, Node) and kid.tag == "strong":
            title = tidy(text(kid))
        elif isinstance(kid, Node) and "cv-venue" in kid.cls:
            venue = tidy(text(kid))
            if rest.strip().startswith("—"):
                title, rest = "%s, %s" % (title, tidy(rest.strip().lstrip("— "))), ""
        else:
            rest += text(kid)
    return year, title, venue, tidy(rest).replace("· Read the second edition online ", "")


def note_paragraphs(node):
    """The opening note as paragraphs: a <br> (or a run of them) starts a new one."""
    paras, cur = [], []
    for kid in node.kids:
        if isinstance(kid, Node) and kid.tag == "br":
            paras.append(cur)
            cur = []
        else:
            cur.append(kid)
    paras.append(cur)
    return [p for p in (tidy("".join(text(k) for k in chunk)) for chunk in paras) if p]


def build_markdown():
    tree = Tree()
    tree.feed((REPO / "cv.html").read_text(encoding="utf-8"))
    page = find(tree.root, "page-content")
    out = []
    section = ""
    for kid in page.kids:
        if not isinstance(kid, Node):
            continue
        cls = kid.cls.split()
        if "cv-header" in cls:
            contact = tidy(text(find(kid, "cv-contact"))).replace("[protected]", EMAIL)
            contact = re.sub(r"\s*·\s*", " • ", contact)
            out += ["# " + NAME, contact, "", "**%s**" % tidy(text(find(kid, "cv-title")))]
        elif "cv-note" in cls:
            out.append("\n\n".join(note_paragraphs(kid)))
        elif kid.tag == "h2":
            section = tidy(text(kid))
            out += ["", "## " + section.upper()]
        elif kid.tag == "h3":
            out += ["", "### " + tidy(text(kid))]
        elif "cred-row" in cls:
            item = find(kid, "cred-item")
            name = tidy(text(next(k for k in item.kids if isinstance(k, Node) and k.tag == "strong")))
            desc = tidy(text(item, skip=("strong",)).strip().lstrip("— "))
            out += ["*%s* | %s" % (name, years(text(find(kid, "cred-year")))), "- " + desc]
        elif "cv-row" in cls:
            year, title, venue, rest = parts(kid)
            if section == "Education":
                bits = venue.split(" · ")
                out += ["### " + bits[0], "*%s* | %s" % (title, year)]
                extra = bits[1:] + ([rest] if rest else [])
                if extra:
                    out.append("- " + " · ".join(extra))
            elif section == "Institutional Roles":
                bits = venue.split(" · ")
                out += ["### %s | %s" % (bits[0], " · ".join(bits[1:])),
                        "*%s* | %s" % (title, year), "- " + rest]
            elif section in ("Fieldwork", "Professional Practice",
                             "Digital Scholarship & Infrastructure"):
                head, body = title, [sentence(venue)] if venue else []
                if section == "Fieldwork":
                    head = head.replace(" | ", ", ")
                body.append(rest)
                out += ["*%s* | %s" % (head, year), "- " + " ".join(b for b in body if b)]
            else:
                bits = []
                if title:
                    bits.append("**%s**" % sentence(title))
                if venue:
                    bits.append(sentence(venue))
                if rest:
                    bits.append(sentence(rest))
                line = " ".join(bits)
                if year and year.split("–")[0] not in venue + rest:
                    line += " (%s)" % year
                out.append("- " + line)
        elif kid.tag in ("ul", "ol"):
            out += ["- " + tidy(text(li)) for li in kid.kids if isinstance(li, Node) and li.tag == "li"]
        elif kid.tag == "p" and section:
            plain = tidy(text(kid))
            if plain.startswith("Selected CV"):
                out += ["", plain.split(" · Return")[0].rstrip(" ·")]
            else:
                out.append(plain)
    md = "\n".join(out).strip() + "\n"
    check_nothing_dropped(page, md)
    return md


BLOCKS = {"div", "p", "h2", "h3", "ul", "ol", "li", "br", "strong", "span"}
NOT_CHECKED = {"cv-download-bar", "cv-contact", "cv-year", "cred-year"}


def check_nothing_dropped(page, md):
    """Stop if words on the page did not reach the note, so that new markup cannot vanish quietly."""
    def visible(node):
        if isinstance(node, str):
            return node
        if node.tag in ("script", "style") or NOT_CHECKED & set(node.cls.split()):
            return ""
        inner = "".join(visible(k) for k in node.kids)
        return " %s " % inner if node.tag in BLOCKS else inner

    def words(s):
        return Counter(re.findall(r"\w+", unicodedata.normalize("NFC", s).lower()))

    # left out on purpose: the page's own title line and its web-only links
    shown = re.sub(r"·\s*Return\s+to[^\n<]*", "", tidy(visible(page)))
    for web_only in ("Curriculum Vitae · Selected", "Read the second edition online"):
        shown = shown.replace(web_only, "")
    missing = words(shown) - words(md)
    if missing:
        raise SystemExit("build_web_cv: nothing written. These words are on cv.html but would be "
                         "missing from the PDF: " + ", ".join(sorted(missing)))


def link_pairs(md):
    """Text to make clickable in the PDF, longest first so a bare domain claims no part of another."""
    pairs = {EMAIL: "mailto:" + EMAIL}
    for doi in re.findall(r"\b10\.\d{4,9}/[^\s·;,()\[\]]+", md):
        pairs[doi.rstrip(".")] = "https://doi.org/" + doi.rstrip(".")
    for orcid in re.findall(r"ORCID (\d{4}-\d{4}-\d{4}-\d{3}[\dX])", md):
        pairs["ORCID " + orcid] = "https://orcid.org/" + orcid
    for host in re.findall(r"\b(?:[a-z0-9-]+\.)*irokosociety\.org\b", md):
        pairs[host] = "https://" + host
    return sorted(pairs.items(), key=lambda p: -len(p[0]))


FRONT = """---
type: cv
title: Selected CV, public web version
publication_name: Délé Fágbèmí Ọ̀.
source: IHS-Website/cv.html
published_as: https://irokosociety.org/assets/Fagbemi-CV-selected.pdf
export_template: resume
resume_template: application-crimson-nov-2026.docx
created: 2026-12-07
modified: {today}
tags:
  - cv
---

%% Generated from IHS-Website/cv.html; edits made here are overwritten. Build the published PDF with
IHS-Website/tools/build_web_cv.py, not with a plain Obsidian export: the export skips the header
and footer layout and keeps the template's own file properties. %%

"""


def read_docx(path):
    with zipfile.ZipFile(path) as z:
        return {i.filename: z.read(i.filename) for i in z.infolist()}


def write_docx(path, files):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)


def headline_break(doc):
    """The title line under the rule: the initiatory titles start on a second line, and the
    paragraph is set at 1.15 line spacing."""
    run = re.search(r'(<w:r>(?:<w:rPr>(?:(?!</w:rPr>).)*</w:rPr>)?)(<w:t[^>]*>)'
                    r'((?:(?!</w:t>).)*?Iroko Historical Society) · (Babalawo(?:(?!</w:t>).)*)</w:t></w:r>', doc)
    if not run:
        raise SystemExit("build_web_cv: title line before 'Babalawo' not found")
    head, t, first, rest = run.groups()
    doc = doc.replace(run.group(0), "%s%s%s</w:t></w:r>%s<w:br/>%s%s</w:t></w:r>"
                      % (head, t, first, head, t, rest))
    start = [m.start() for m in re.finditer(r"<w:p[ >]", doc[:run.start()])][-1]
    para = doc[start:doc.index("</w:p>", run.start())]
    line = 'w:line="276" w:lineRule="auto"'
    spacing = re.search(r"<w:spacing\b([^>]*?)/>", para.split("</w:pPr>")[0])
    if spacing:
        attrs = re.sub(r'\s*w:(line|lineRule)="[^"]*"', "", spacing.group(1))
        fixed = para.replace(spacing.group(0), "<w:spacing%s %s/>" % (attrs, line), 1)
    elif "<w:pPr>" in para:
        fixed = para.replace("<w:pPr>", "<w:pPr><w:spacing %s/>" % line, 1)
    else:
        fixed = re.sub(r"^(<w:p[^>]*>)", r"\1<w:pPr><w:spacing %s/></w:pPr>" % line, para)
    return doc[:start] + fixed + doc[start + len(para):]


def web_layout(path):
    """Changes the resume template does not make: the initiatory titles on their own line,
    ORCID on its own row with space above the crimson line, and the 'Selected CV' line moved
    from the body into every page's footer."""
    files = read_docx(path)
    doc = headline_break(files["word/document.xml"].decode("utf-8"))

    run = re.search(r'<w:r><w:rPr>((?:(?!</w:rPr>).)*)</w:rPr><w:t xml:space="preserve">'
                    r'((?:(?!</w:t>).)*?) • (ORCID [^<]*)</w:t></w:r>', doc)
    status = re.search(r'<w:p><w:pPr>(?:(?!</w:p>).)*?<w:t xml:space="preserve">'
                       r'(Selected CV[^<]*)</w:t></w:r></w:p>', doc)
    if not (run and status):
        raise SystemExit("build_web_cv: contact line or 'Selected CV' line not found")

    rpr, first, orcid = run.groups()
    plain = '<w:r><w:rPr>%s</w:rPr><w:t xml:space="preserve">%s</w:t></w:r>'
    contact = plain % (rpr, first) + "<w:r><w:rPr>%s</w:rPr><w:br/></w:r>" % rpr + plain % (rpr, orcid)
    doc = doc.replace(status.group(0), "").replace(run.group(0), contact)

    start = doc.rindex("<w:p>", 0, doc.index(contact))
    end = start + doc[start:].index("<w:jc ")
    doc = doc[:end] + '<w:spacing w:after="160"/>' + doc[end:]  # 8 pt above the line
    files["word/document.xml"] = doc.encode("utf-8")

    footer = files["word/footer1.xml"].decode("utf-8")
    tab = "<w:tab/></w:r>"  # the first one runs to the centre tab stop
    at = footer.index(tab) + len(tab)
    line = ('<w:r><w:rPr><w:color w:val="7F7F7F"/><w:sz w:val="16"/><w:szCs w:val="16"/></w:rPr>'
            '<w:t xml:space="preserve">%s</w:t></w:r>') % status.group(1)
    files["word/footer1.xml"] = (footer[:at] + line + footer[at:]).encode("utf-8")
    write_docx(path, files)


def clean_properties(path):
    """Replace the template's file properties, then refuse to export any listed private text."""
    files = read_docx(path)
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<dc:title>%s</dc:title><dc:creator>%s</dc:creator><cp:lastModifiedBy>%s</cp:lastModifiedBy>'
            '</cp:coreProperties>') % (escape("Curriculum Vitae, " + NAME), escape(NAME), escape(NAME))
    files["docProps/core.xml"] = core.encode("utf-8")
    app = files["docProps/app.xml"].decode("utf-8")
    app = re.sub(r"<(Company|Manager)>.*?</\1>|<(Company|Manager)/>", "", app, flags=re.S)
    app = re.sub(r"<(TitlesOfParts|HeadingPairs)>.*?</\1>", "", app, flags=re.S)
    files["docProps/app.xml"] = app.encode("utf-8")
    files.pop("docProps/custom.xml", None)
    write_docx(path, files)
    if not NEVER_PUBLISH.is_file():
        raise SystemExit("build_web_cv: not exporting without %s" % NEVER_PUBLISH)
    patterns = [re.compile(line.strip().encode("ascii"), re.I)
                for line in NEVER_PUBLISH.read_text(encoding="ascii").splitlines() if line.strip()]
    leftovers = [n for n, d in files.items() if any(p.search(d) for p in patterns)]
    if leftovers or not patterns:
        raise SystemExit("build_web_cv: not exporting; private text or an empty list: %s" % leftovers)


def main():
    front = FRONT.format(today=datetime.date.today().isoformat())
    md = build_markdown()  # checks the page first, so a failure leaves the note as it was
    with open(NOTE, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(front + md)
    sys.path.insert(0, str(PANDOC / "Scripts"))
    from resume_docx import render
    with tempfile.TemporaryDirectory(prefix="web-cv-") as tmp:
        work = Path(tmp).resolve()
        docx, pdf = work / "cv-selected.docx", work / PDF.name
        render(str(NOTE), str(TEMPLATE), str(docx))
        web_layout(docx)
        clean_properties(docx)
        links = work / "links.tsv"
        links.write_text("".join("%s\t%s\n" % p for p in link_pairs(md)), encoding="utf-8")
        subprocess.run(["powershell.exe", "-NoProfile", "-File", str(SCRIPTS / "export_web_cv.ps1"),
                        "-Docx", str(docx), "-Pdf", str(pdf), "-LinkFile", str(links)],
                       check=True, timeout=180)
        shutil.copyfile(pdf, PDF)
    print("wrote", PDF)


if __name__ == "__main__":
    main()
