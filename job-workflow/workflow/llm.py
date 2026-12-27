"""模型调用。任务只写“用哪一档模型”，具体模型在 MODELS 里换；有记录就回放，不联网也能复现。"""
import hashlib
import json
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

MODELS = {"省": "claude-haiku-5-5", "强": "claude-opus-5-6"}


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
    def __init__(self, path, live=False):
        self.path, self.live = Path(path), live
        self.lock = threading.Lock()
        self.records, self.used = {}, []
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                r = json.loads(line)
                self.records[r["key"]] = r

    def ask(self, tier, system, prompt, check, rep=0):
        model = MODELS[tier]
        k = hashlib.sha256(f"{model}\0{system}\0{prompt}\0{rep}".encode()).hexdigest()[:16]
        r = self.records.get(k)
        if r is None or not valid(r, check):
            if not self.live:
                raise KeyError("没有这一步的合格记录，加 --live 才会调用模型")
            r = dict(key=k, model=model, **self._call(model, system, prompt, check))
            with self.lock:
                self.records[k] = r
                with self.path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
        self.used.append(r)
        return r["output"]

    @staticmethod
    def _call(model, system, prompt, check, tries=2):
        spent = dict(seconds=0.0, tokens=0, cost_usd=0.0, unmeasured=0)
        for attempt in range(1, tries + 1):
            start = time.time()
            with tempfile.TemporaryDirectory() as cwd:
                p = subprocess.run(["claude", "-p", "--model", model, "--effort", "low", "--tools", "",
                                    "--system-prompt", system, "--output-format", "json"],
                                   input=prompt, capture_output=True, text=True, timeout=180, cwd=cwd)
            spent["seconds"] = round(spent["seconds"] + time.time() - start, 1)
            try:  # 失败的尝试也计入用量
                raw = json.loads(p.stdout)
                u = raw["usage"]
                spent["tokens"] += sum(u[n] for n in ("input_tokens", "cache_creation_input_tokens",
                                                      "cache_read_input_tokens", "output_tokens"))
                spent["cost_usd"] = round(spent["cost_usd"] + raw["total_cost_usd"], 5)
            except (ValueError, KeyError, TypeError):
                spent["unmeasured"] += 1
            try:
                output = parse(json.loads(p.stdout)["result"])
                check(output)
                return dict(output=output, attempts=attempt, **spent)
            except (ValueError, KeyError, TypeError) as e:
                error = f"{e!r} {p.stderr[-200:]} {p.stdout[-200:]}"
        raise RuntimeError(f"连续 {tries} 次没有得到合格回答：{error}")
