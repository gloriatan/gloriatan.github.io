"""模型调用。CLI 用本机已登录的 Claude Code；Replay 回放保存的记录，不联网也能复现结果。"""
import hashlib
import json
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

MODEL = "claude-opus-5-6"


def key(system, prompt, rep=0):
    return hashlib.sha256(f"{MODEL}\0{system}\0{prompt}\0{rep}".encode()).hexdigest()[:16]


def parse(text):
    found = re.search(r"\{.*\}", text, re.S)
    if not found:
        raise ValueError("回答里没有 JSON")
    return json.loads(found.group())


def valid(record, check):
    """旧记录也要过现在的检查，规则改严后不会放行不合格的旧回答。"""
    try:
        check(record["output"])
        return True
    except (ValueError, KeyError, TypeError):
        return False


class Client:
    """先查记录，没有再调用模型。live=False 时缺记录直接报错，不会编造结果。"""

    def __init__(self, path, live=False, effort="low"):
        self.path, self.live, self.effort = Path(path), live, effort
        self.lock = threading.Lock()
        self.key_locks = {}
        self.records = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                r = json.loads(line)
                self.records[r["key"]] = r

    def ask(self, role, system, prompt, check, rep=0):
        k = key(system, prompt, rep)
        with self.lock:
            mine = self.key_locks.setdefault(k, threading.Lock())
        with mine:  # 同样的问题并发时只问一次，否则下游拿到的答案会和记录对不上
            if k not in self.records or not valid(self.records[k], check):
                if not self.live:
                    raise KeyError(f"没有 {role} 的合格记录，需要加 --live 重新运行")
                r = self._call(system, prompt, check)
                r.update(key=k, role=role)
                with self.lock:
                    self.records[k] = r
                    with self.path.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
            return self.records[k]

    def _call(self, system, prompt, check, tries=2):
        spent = dict(seconds=0.0, tokens_in=0, tokens_out=0, cost_usd=0.0, unmeasured=0)
        for attempt in range(1, tries + 1):
            start = time.time()
            with tempfile.TemporaryDirectory() as cwd:
                p = subprocess.run(
                    ["claude", "-p", "--model", MODEL, "--effort", self.effort, "--tools", "",
                     "--system-prompt", system, "--output-format", "json"],
                    input=prompt, capture_output=True, text=True, timeout=180, cwd=cwd)
            spent["seconds"] = round(spent["seconds"] + time.time() - start, 1)
            try:  # 失败的尝试同样花了钱，先记用量再检查回答
                raw = json.loads(p.stdout)
                u = raw["usage"]
                spent["tokens_in"] += u["input_tokens"] + u["cache_creation_input_tokens"] + u["cache_read_input_tokens"]
                spent["tokens_out"] += u["output_tokens"]
                spent["cost_usd"] = round(spent["cost_usd"] + raw["total_cost_usd"], 5)
            except (ValueError, KeyError, TypeError):
                spent["unmeasured"] += 1
            try:
                output = parse(json.loads(p.stdout)["result"])
                check(output)
            except (ValueError, KeyError, TypeError) as e:
                error = f"{e!r} {p.stderr[-200:]} {p.stdout[-300:]}"
                continue
            return dict(output=output, attempts=attempt, **spent)
        raise RuntimeError(f"连续 {tries} 次没有得到合格回答：{error}")
