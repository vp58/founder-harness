#!/usr/bin/env python3
"""Read a shell command the way the shell will, so a safety hook judges what runs and not what is only mentioned.

    for part in parts(command):
        part.words      the command and its arguments, with quotes removed
        part.writes_to  files it writes with > or >>
        part.code       program text it runs: python3 -c "...", a here-document fed to python, osascript -e "..."

Every command in a chain is its own part: a ; b, a && b, a | b, a & b, $(a), `a`, (a), bash -c "a", ssh host "a".
Comments are dropped. sudo, env, nohup, timeout, xargs and the like are looked through. A variable set earlier in the
same command is filled in. Standard library only. A command that cannot be read raises ValueError: the hook then blocks.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish"}
CODE_RUNNERS = {"python", "node", "deno", "bun", "perl", "ruby", "php", "osascript", "swift", "pwsh", "powershell"}
CODE_FLAGS = {"-c", "-e", "-E", "-r", "-p", "-pe", "-ne", "--eval", "--print", "--execute", "-Command", "-command", "-CommandWithArgs", "-commandwithargs"}
LOOK_THROUGH = {"env", "sudo", "doas", "nohup", "time", "timeout", "gtimeout", "nice", "ionice", "command", "builtin", "exec", "xargs", "stdbuf", "setsid",
                "caffeinate", "uv", "uvx", "pipx", "npx", "bunx", "poetry", "arch", "parallel", "watch"}
TAKES_VALUE = {"-u", "-g", "-C", "-n", "-s", "-k", "-I", "-P", "-L", "-d", "--user", "--group", "--chdir", "--unset", "--signal", "--with", "--python"}
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "fi", "done", "coproc"}
ASSIGN = re.compile(r"([A-Za-z_]\w*)=(.*)", re.S)
DEEPEST = 12


@dataclass
class Part:
    words: list[str] = field(default_factory=list)
    writes_to: list[str] = field(default_factory=list)
    stdin: str = ""      # here-documents and here-strings
    fed: bool = False      # a file is its input: < body.json
    code: str = ""
    piped: bool = False      # reads the output of the part before it

    @property
    def program(self) -> str:
        return os.path.basename(self.words[0]) if self.words else ""

    @property
    def script(self) -> str:
        """The script file an interpreter runs, such as send.py in `python3 -u tools/send.py --now`."""
        if runner(self.program) or self.program in SHELLS:
            for w in self.words[1:]:
                if w in CODE_FLAGS or w == "-":
                    return ""
                if not w.startswith("-"):
                    return os.path.basename(w)
        return ""


def runner(program: str) -> str:
    base = re.sub(r"[\d.]+$", "", program.lower())
    return base if base in CODE_RUNNERS else ""


def _closing(text: str, i: int) -> int:
    """The index of the ) that closes a $( whose contents start at i."""
    depth, quote = 1, ""
    while i < len(text):
        c = text[i]
        if c == "\\" and quote != "'":
            i += 1
        elif quote:
            quote = "" if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if not depth:
                return i
        i += 1
    raise ValueError("a $( is never closed")


def _tick(text: str, i: int) -> int:
    end = text.find("`", i + 1)
    if end < 0:
        raise ValueError("a ` is never closed")
    return end


def _scan(text: str, inner: list[str]) -> list[Part]:
    out, cur, word, have, i, n = [], Part(), "", False, 0, len(text)
    waiting: list[tuple[str, bool, Part]] = []      # here-documents whose text starts on the next line
    redirect = ""

    def end_word():
        nonlocal word, have, redirect
        if have:
            if redirect == "<<<":
                cur.stdin += word + "\n"
            elif redirect.lstrip("0") == "<":
                cur.fed = True
            elif ">" in redirect:
                cur.writes_to.append(word)
            elif not redirect:
                cur.words.append(word)
            redirect = ""
        word, have = "", False

    def end_part(piped=False):
        nonlocal cur
        end_word()
        if cur.words or cur.stdin or cur.writes_to or any(o is cur for _t, _l, o in waiting):
            out.append(cur)
        cur = Part(piped=piped)

    while i < n:
        c = text[i]
        if c == "\\" and i + 1 < n:
            if text[i + 1] != "\n":
                word, have = word + text[i + 1], True
            i += 2
        elif c == "'" or (c == "$" and text[i + 1:i + 2] == "'"):
            i += c == "$"
            end = text.find("'", i + 1)
            if end < 0:
                raise ValueError("a quote is never closed")
            word, have, i = word + text[i + 1:end], True, end + 1
        elif c == '"':
            i, have = i + 1, True
            while True:
                if i >= n:
                    raise ValueError("a quote is never closed")
                d = text[i]
                if d == '"':
                    i += 1
                    break
                if d == "\\" and text[i + 1:i + 2] in ('"', "\\", "$", "`", "\n"):
                    word, i = word + text[i + 1].replace("\n", ""), i + 2
                elif d == "$" and text[i + 1:i + 2] == "(" and text[i + 1:i + 3] != "((":
                    end = _closing(text, i + 2)
                    inner.append(text[i + 2:end])
                    word, i = word + "$(" + text[i + 2:end] + ")", end + 1
                elif d == "`":
                    end = _tick(text, i)
                    inner.append(text[i + 1:end])
                    word, i = word + "$(" + text[i + 1:end] + ")", end + 1
                else:
                    word, i = word + d, i + 1
        elif c in "$<>" and text[i + 1:i + 2] == "(" and text[i + 1:i + 3] != "((":
            end = _closing(text, i + 2)
            inner.append(text[i + 2:end])
            word, have, i = word + "$(" + text[i + 2:end] + ")", True, end + 1
        elif c == "`":
            end = _tick(text, i)
            inner.append(text[i + 1:end])
            word, have, i = word + "$(" + text[i + 1:end] + ")", True, end + 1
        elif c == "#" and not have:
            end = text.find("\n", i)
            i = n if end < 0 else end
        elif text.startswith("<<<", i):
            end_word()
            redirect, i = "<<<", i + 3
        elif text.startswith("<<", i):
            end_word()
            m = re.compile(r"<<-?[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([^\s;&|<>()]+))").match(text, i)
            if not m:
                raise ValueError("a here-document has no end word")
            waiting.append((m[1] or m[2] or m[3], bool(m[3]), cur))
            i = m.end()
        elif c in "<>":
            if have and word.isdigit():      # 2>
                word, have = "", False
            end_word()
            m = re.compile(r">>|>\||>&|<&|<>|>|<").match(text, i)
            redirect, i = m[0], m.end()
            if redirect in (">&", "<&") and (num := re.compile(r"[ \t]*[\d-]+").match(text, i)):      # 2>&1
                i, redirect = num.end(), ""
        elif c == "&" and text[i + 1:i + 2] == ">":
            end_word()
            i += 1
        elif c == "\n" and waiting:
            end_part()
            i += 1
            for tag, live, owner in waiting:
                body = []
                while i < n:
                    end = text.find("\n", i)
                    line, i = (text[i:], n) if end < 0 else (text[i:end], end + 1)
                    if line.strip() == tag:
                        break
                    body.append(line)
                body = "\n".join(body)
                owner.stdin += body + "\n"
                if live:      # the shell still runs $(...) inside it
                    inner.extend(m[1] or m[2] or "" for m in re.finditer(r"(?<!\\)\$\(([^()]*(?:\([^()]*\)[^()]*)*)\)|(?<!\\)`([^`]*)`", body))
            waiting = []
        elif c in ";&|\n()":
            two = text[i:i + 2]
            end_part(piped=c == "|" and two != "||")
            i += 2 if two in ("&&", "||", ";;", "|&") else 1
        elif c in " \t\r":
            end_word()
            i += 1
        else:
            word, have, i = word + c, True, i + 1
    end_part()
    return out


def _fill(word: str, known: dict[str, str]) -> str:
    return re.sub(r"\$(?:\{(\w+)\}|(\w+))", lambda m: known.get(m[1] or m[2], m[0]), word) if "$" in word else word


def _peel(words: list[str], known: dict[str, str]) -> list[str]:
    """Drop what comes before the real command: settings such as A=1, `sudo -u me`, `timeout 5`, `if`, `then`."""
    while words:
        if m := ASSIGN.fullmatch(words[0]):
            known[m[1]] = m[2]
            words = words[1:]
        elif words[0] in KEYWORDS:
            words = words[1:]
        elif (name := os.path.basename(words[0])) in LOOK_THROUGH and len(words) > 1:
            rest = words[1:]
            if name == "command" and rest[0] in ("-v", "-V"):      # only asks where a program is
                return []
            while rest and (rest[0].startswith("-") or ASSIGN.fullmatch(rest[0]) or (name in ("timeout", "gtimeout", "nice") and re.fullmatch(r"[\d.]+[smhd]?", rest[0]))):
                rest = rest[2 if rest[0] in TAKES_VALUE and len(rest) > 2 else 1:]
            if name in ("uv", "pipx", "poetry"):
                if rest[:1] != ["run"]:
                    return words
                rest = rest[1:]
            words = rest
        else:
            break
    return words


def parts(command: str, _depth: int = 0, _known: dict[str, str] | None = None) -> list[Part]:
    if _depth > DEEPEST:
        raise ValueError("too many commands inside commands")
    known, inner, out = dict(_known or {}), [], []
    before = None
    for p in _scan(command, inner):
        filled = []
        for w in p.words:      # a setting earlier in the same command counts for the words after it
            filled.append(_fill(w, known))
        p.words = _peel(filled, known)
        if p.words and p.words[0] != filled[0] and " " in p.words[0]:
            p.words = p.words[0].split() + p.words[1:]
        p.writes_to = [_fill(w, known) for w in p.writes_to]
        again: list[str] = []
        name, rest = p.program, p.words[1:]
        said = "\n".join([" ".join(before.words[1:]), before.stdin]) if p.piped and before else ""
        if name in SHELLS:
            at = next((k for k, w in enumerate(rest) if re.fullmatch(r"-[a-z]*c[a-z]*", w)), None)
            if at is not None and at + 1 < len(rest):
                again.append(rest[at + 1])
            elif not p.script:
                again += [p.stdin, said]
        elif runner(name):
            p.code = "\n".join(w for f, w in zip(rest, rest[1:]) if f in CODE_FLAGS)
            if not p.script:
                p.code += "\n" + p.stdin + "\n" + said
        elif name == "eval":
            again.append(" ".join(rest))
        elif name == "ssh":
            at = 0
            while at < len(rest) and rest[at].startswith("-"):
                at += 2 if rest[at] in ("-i", "-p", "-l", "-o", "-F", "-J", "-L", "-R", "-D", "-E", "-W") else 1
            again += [" ".join(rest[at + 1:]), p.stdin if len(rest) <= at + 1 else ""]
        elif name == "find":
            for k, w in enumerate(rest):
                if w in ("-exec", "-execdir", "-ok"):
                    out.append(Part(words=_peel(rest[k + 1:], known)))
        out.append(p)
        for text in again:
            if text.strip():
                out += parts(text, _depth + 1, known)
        before = p
    for text in inner:
        out += parts(text, _depth + 1, known)
    if m := re.match(r"\s*\$\((?:echo|printf)\s+([^()]*)\)(.*)", command, re.S):      # $(echo x.py) --now runs x.py
        out += parts(re.sub(r"['\"]", "", m[1]) + m[2], _depth + 1, known)
    return out


# ---------- web requests ----------

HTTP = {"curl", "curlie", "wget", "http", "https", "xh", "xhs"}
SAFE = {"GET", "HEAD", "OPTIONS"}


def request(p: Part) -> tuple[str, bool] | None:
    """(everything that names the address, does it write) for a command that talks to the web, else None."""
    if p.program not in HTTP:
        return None
    w, writes = p.words[1:], False
    if p.program in ("curl", "curlie"):
        get, skip, ordered = False, False, False      # ordered: a method that writes, or a settings file nobody read. --get does not undo those
        for k, a in enumerate(w):
            if skip:
                skip = False
                continue
            value = w[k + 1] if k + 1 < len(w) else ""
            if a.startswith("--"):
                name, _, given = a.partition("=")
                if re.match(r"--req(?!uest-)", name):
                    ordered |= (given or value).upper() not in SAFE
                ordered |= name.startswith("--conf")
                writes |= bool(re.match(r"--(?:data|form|json|upload-file)", name))
                get |= name in ("--get", "--head")
            elif a.startswith("-") and len(a) > 1:
                for at, flag in enumerate(a[1:], 1):      # -sSXPOST, -sd
                    if flag == "X":
                        ordered |= (a[at + 1:] or value).upper() not in SAFE
                    ordered |= flag == "K"
                    writes |= flag in "dFT"
                    get |= flag in "GI"
                    if flag in "XdFTKHoAuebmxwcDErtyYzCQUP":      # the rest of the word, or the next word, is its value
                        skip = at == len(a) - 1
                        break
        writes = ordered or writes and not get
    elif p.program == "wget":
        for k, a in enumerate(w):
            method = a[9:] if a.startswith("--method=") else w[k + 1] if a == "--method" and k + 1 < len(w) else ""
            writes |= a.startswith(("--post-", "--body-")) or bool(method and method.upper() not in SAFE)
    else:
        verb = next((a.upper() for a in w if re.fullmatch(r"[A-Za-z]{3,7}", a)), "")
        writes = verb not in SAFE and (verb in ("POST", "PUT", "PATCH", "DELETE") or bool(p.stdin) or p.fed or p.piped or any(re.match(r"[\w.\[\]-]+(?::=|=(?!=)|@)", a) for a in w))
    return "\n".join(w), writes


def hidden_address(p: Part) -> bool:
    """A web request whose address is still in a variable, so nobody can tell where it goes."""
    return not any(re.search(r"https?://[\w.\[:-]+|^(?:localhost|[\w-]+(?:\.[\w-]+)+)(?:[:/]|$)", w) for w in p.words[1:]) and any(re.match(r"(?:https?://)?\$", w) for w in p.words[1:])
