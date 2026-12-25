"""Conservative line-oriented import adapters for common source layouts."""
import posixpath
import re
from collections import defaultdict
from pathlib import PurePosixPath

CPP = (".cpp", ".cc", ".cxx", ".hpp", ".h", ".hh", ".hxx")
EXTENSIONS = CPP + (".java", ".go", ".rs")
COMMENTS = re.compile(r'("(?:\\.|[^"\\])*"|`[^`]*`)|//[^\n]*|/\*.*?\*/', re.S)


def parse_native(data, suffix):
    def strip(match):
        return match[1] or " " + "\n" * match[0].count("\n")

    code = COMMENTS.sub(strip, data.decode("utf-8-sig"))
    refs = []
    package = ""
    grouped = False
    for line, raw in enumerate(code.splitlines(), 1):
        text = raw.strip()
        match = None
        if suffix in CPP:
            match = re.match(r'#\s*include\s*"([^"]+)"', text)
        elif suffix == ".java":
            decl = re.match(r"package\s+([\w.]+)\s*;", text)
            if decl:
                package = decl[1]
            match = re.match(r"import\s+(?:static\s+)?([\w.]+(?:\*)?)\s*;", text)
        elif suffix == ".go":
            if re.fullmatch(r"import\s*\(", text):
                grouped = True
            elif text.startswith(")"):
                grouped = False
            else:
                prefix = "" if grouped else r"import\s+"
                match = re.match(prefix + r'(?:[.\w]+\s+)?["`]([^"`]+)["`]', text)
        elif suffix == ".rs":
            match = re.match(r"(?:pub(?:\([^)]*\))?\s+)?mod\s+(\w+)\s*;", text)
        if match:
            refs.append((match[1], "", "", line))
    return dict(refs=refs, package=package, uses=[], symbols=[])


class NativeIndex:
    def __init__(self, root, modules):
        self.java = defaultdict(list)
        self.go = defaultdict(list)
        manifest = root / "go.mod"
        module = None
        if manifest.is_file() and not manifest.is_symlink():
            try:
                module = re.search(r"(?m)^module[ \t]+([^\s]+)", manifest.read_text(encoding="utf8"))
            except (OSError, UnicodeError):
                pass
        for name, facts in modules.items():
            path = PurePosixPath(name)
            if name.endswith(".java") and "package" in facts:
                prefix = facts["package"]
                self.java[prefix + "." + path.stem].append(name)
                self.java[prefix + ".*"].append(name)
            if module and name.endswith(".go") and not name.endswith("_test.go") and "package" in facts:
                key = posixpath.normpath(module[1] + "/" + str(path.parent))
                self.go[key].append(name)

    def resolve(self, file, source, modules):
        path = PurePosixPath(file)
        if path.suffix == ".go":
            return self.go.get(source, []), "external or missing Go package"
        if path.suffix == ".java":
            matches = self.java.get(source, [])
            if not matches and "." in source:
                matches = self.java.get(source.rsplit(".", 1)[0], [])
            if source.endswith(".*") and source in self.java:
                return matches, "missing package"
        elif path.suffix == ".rs":
            folder = path.parent
            if path.stem not in ("main", "lib", "mod"):
                folder /= path.stem
            matches = [str(p) for p in (folder / (source + ".rs"), folder / source / "mod.rs")
                       if str(p) in modules]
        else:
            if not source.endswith(CPP):
                return [], "unsupported header"
            for folder in (str(path.parent), "."):
                name = posixpath.normpath(posixpath.join(folder, source))
                if name in modules:
                    return [name], ""
            return [], "missing local header"
        if len(matches) > 1:
            return [], "ambiguous local import"
        return matches, "external or unknown"
