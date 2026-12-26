"""End-to-end verification of a bundled Auralis engine runtime.

Runs against ``build/stage/engine`` by default, or any installed engine folder::

    backend\\.venv\\Scripts\\python.exe scripts\\verify_bundle.py
    backend\\.venv\\Scripts\\python.exe scripts\\verify_bundle.py --engine-dir "C:\\...\\resources\\engine" --label installed

Checks:
  * engine boots on a free port from a clean data dir (startup time measured)
  * health / templates / library / UI / manifest endpoints answer fast
  * /api/preview renders real speech; /api/generate saves, lists and deletes a render
  * run_mcp.py speaks MCP stdio: initialize, tools/list (10 tools), studio_status,
    generate_voice (auto-starts an engine if none is running), delete_generation
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def free_port(start: int = 8137) -> int:
    for port in range(start, start + 40):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            return port
    raise RuntimeError("no free port")


def http_json(url: str, timeout: float = 30.0, method: str | None = None, payload: dict | None = None, raw: bool = False):
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    t0 = time.perf_counter()
    try:
        with NO_PROXY.open(req, timeout=timeout) as resp:
            body = resp.read()
            elapsed = (time.perf_counter() - t0) * 1000
            if raw:
                return resp.status, body, resp.headers.get("Content-Type", ""), elapsed
            return resp.status, json.loads(body.decode("utf-8")), resp.headers, elapsed
    except urllib.error.HTTPError as err:
        body = err.read()
        try:
            parsed = json.loads(body.decode("utf-8"))
        except Exception:
            parsed = body.decode("utf-8", "replace")
        return err.code, parsed, err.headers, (time.perf_counter() - t0) * 1000


def wait_health(base: str, timeout: float = 30.0, proc: subprocess.Popen | None = None) -> float:
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        if proc is not None and proc.poll() is not None:
            raise RuntimeError(f"engine exited early with code {proc.returncode}")
        try:
            status, data, _headers, _elapsed = http_json(f"{base}/api/health", timeout=1.0)
            if status == 200 and isinstance(data, dict) and data.get("status") == "ok":
                return (time.perf_counter() - t0) * 1000
        except Exception:
            pass
        time.sleep(0.035)
    raise RuntimeError(f"engine at {base} did not become healthy in {timeout}s")


def kill_tree(pid: int) -> None:
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=10)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Minimal MCP stdio client
# ---------------------------------------------------------------------------
class McpStdio:
    def __init__(self, command: list[str], cwd: str, env: dict[str, str]):
        self.proc = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self._id = 0
        self._lines: list[bytes] = []
        self._cond = threading.Condition()
        self._reader = threading.Thread(target=self._read_stdout, daemon=True)
        self._reader.start()
        self._err_reader = threading.Thread(target=self._read_stderr, daemon=True)
        self._err_reader.start()
        self.stderr_text = ""

    def _read_stdout(self) -> None:
        assert self.proc.stdout is not None
        for line in iter(self.proc.stdout.readline, b""):
            with self._cond:
                self._lines.append(line)
                self._cond.notify_all()
        with self._cond:
            self._cond.notify_all()

    def _read_stderr(self) -> None:
        assert self.proc.stderr is not None
        for line in iter(self.proc.stderr.readline, b""):
            self.stderr_text += line.decode("utf-8", "replace")[-2000:]

    def send(self, obj: dict) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write((json.dumps(obj) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def notify(self, method: str, params: dict | None = None) -> None:
        self.send({"jsonrpc": "2.0", "method": method, **({"params": params} if params is not None else {})})

    def request(self, method: str, params: dict | None = None, timeout: float = 90.0) -> dict:
        self._id += 1
        req_id = self._id
        self.send({"jsonrpc": "2.0", "id": req_id, "method": method, **({"params": params} if params is not None else {})})
        deadline = time.time() + timeout
        while True:
            with self._cond:
                for index, line in enumerate(self._lines):
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        msg = json.loads(line.decode("utf-8"))
                    except Exception:
                        continue
                    if msg.get("id") == req_id:
                        self._lines.pop(index)
                        return msg
                remaining = deadline - time.time()
                if remaining <= 0:
                    raise TimeoutError(f"MCP request {method} timed out; stderr: {self.stderr_text[-800:]}")
                self._cond.wait(remaining)

    def call_tool(self, name: str, arguments: dict, timeout: float = 120.0) -> tuple[dict, float]:
        t0 = time.perf_counter()
        msg = self.request("tools/call", {"name": name, "arguments": arguments}, timeout=timeout)
        elapsed = (time.perf_counter() - t0) * 1000
        if "error" in msg:
            raise RuntimeError(f"tools/call {name} failed: {msg['error']}")
        result = msg.get("result", {})
        # MCP 2.x returns structuredContent and/or content[0].text
        payload = result.get("structuredContent")
        if payload is None:
            texts = [c.get("text", "") for c in result.get("content", []) if isinstance(c, dict) and c.get("type") == "text"]
            joined = "\n".join(texts)
            try:
                payload = json.loads(joined)
            except Exception:
                payload = {"raw": joined}
        return payload, elapsed

    def close(self) -> None:
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=4)
        except Exception:
            self.proc.kill()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine-dir", default=str(ROOT / "build" / "stage" / "engine"))
    parser.add_argument("--label", default="stage")
    parser.add_argument("--skip-engine-boot", action="store_true", help="only run the MCP auto-start test")
    args = parser.parse_args()

    engine_dir = Path(args.engine_dir).resolve()
    python = engine_dir / "python.exe"
    backend = engine_dir / "backend"
    entry = backend / "engine_entry.py"
    run_mcp = backend / "run_mcp.py"
    for required in (python, entry, run_mcp, engine_dir / "frontend" / "dist" / "index.html"):
        if not required.exists():
            print(f"MISSING required bundle file: {required}")
            return 2

    work = Path(tempfile.mkdtemp(prefix=f"auralis-verify-{args.label}-", dir=os.environ.get("TEMP") or None))
    data_dir = work / "data"
    out_dir = work / "auralis-audio"
    env = os.environ.copy()
    env.update(
        {
            "AURALIS_DATA_DIR": str(data_dir),
            "PYTHONUNBUFFERED": "1",
            "PYTHONIOENCODING": "utf-8",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    env.pop("AURALIS_URL", None)

    failures: list[str] = []
    report: dict = {"label": args.label, "engineDir": str(engine_dir), "workDir": str(work)}
    stopped_pids: set[int] = set()

    def check(name: str, ok: bool, detail: str) -> bool:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        if not ok:
            failures.append(f"{name}: {detail}")
        return ok

    try:
        if not args.skip_engine_boot:
            # ---------------------------------------------------------------
            # 1. Cold engine boot
            # ---------------------------------------------------------------
            port = free_port(8137)
            base = f"http://127.0.0.1:{port}"
            print(f"\n[{args.label}] Starting engine on {base} (data: {data_dir})")
            proc = subprocess.Popen(
                [str(python), str(entry), "--engine", "--port", str(port)],
                cwd=str(backend),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            try:
                boot_ms = wait_health(base, 40, proc)
                report["bootMs"] = round(boot_ms)
                check("engine boot → /api/health", boot_ms < 15000, f"{boot_ms:.0f} ms")
            except Exception as exc:
                check("engine boot → /api/health", False, str(exc))
                if proc.poll() is None:
                    kill_tree(proc.pid)
                raise

            runtime = json.loads((data_dir / "runtime.json").read_text(encoding="utf-8"))
            check("runtime.json written", runtime.get("port") == port and runtime.get("app") == "Auralis", json.dumps(runtime))

            # ---------------------------------------------------------------
            # 2. API latency
            # ---------------------------------------------------------------
            timings = {}
            for path in ("/api/health", "/api/templates", "/api/library", "/"):
                status, body, headers, elapsed = http_json(base + path, raw=True)
                timings[path] = round(elapsed, 1)
                check(f"GET {path}", status == 200 and len(body) > 10, f"{status} · {len(body)} bytes · {elapsed:.1f} ms")
            report["apiMs"] = timings

            status, templates, _h, _e = http_json(base + "/api/templates")
            template_list = templates.get("templates", []) if isinstance(templates, dict) else []
            check("14 voice templates", len(template_list) == 14, f"{len(template_list)} templates")
            status, catalog, _h, cat_ms = http_json(base + "/api/catalog", timeout=40)
            voices = catalog.get("voices", []) if isinstance(catalog, dict) else []
            check("catalog voices", status == 200 and len(voices) > 100, f"{len(voices)} voices · {cat_ms:.0f} ms")
            report["catalogMs"] = round(cat_ms)

            status, body, headers, _e = http_json(base + "/manifest.webmanifest", raw=True)
            check("manifest.webmanifest", status == 200 and b"Auralis" in body, f"{status} · {len(body)} bytes")
            status, body, headers, _e = http_json(base + "/favicon.svg", raw=True)
            check("favicon.svg", status == 200 and b"<svg" in body, f"{status} · {len(body)} bytes")

            # ---------------------------------------------------------------
            # 3. Real synthesis: preview + generate + delete
            # ---------------------------------------------------------------
            preview_req = {"templateId": template_list[0]["id"]} if template_list else {"voiceId": "en-US-AriaNeural"}
            status, body, content_type, elapsed = http_json(base + "/api/preview", timeout=90, method="POST", payload=preview_req, raw=True)
            preview_ok = status == 200 and len(body) > 2000 and "audio" in str(content_type)
            check("POST /api/preview (neural speech + mastering)", preview_ok, f"{status} · {content_type} · {len(body)} bytes · {elapsed:.0f} ms")

            first_voice = template_list[0] if template_list else {"id": "atlas", "voiceId": "en-US-AndrewNeural"}
            gen_req = {
                "text": "Auralis turns your words into studio-grade narration. [pause 300ms] Every take is mastered locally.",
                "title": f"Verify {args.label}",
                "voice": {"templateId": first_voice["id"]},
            }
            status, gen, headers, elapsed = http_json(base + "/api/generate", timeout=120, method="POST", payload=gen_req)
            gen_ok = status == 200 and isinstance(gen, dict) and bool(gen.get("id")) and bool(gen.get("audioUrl")) and (gen.get("sizeBytes") or 0) > 5000
            check("POST /api/generate", bool(gen_ok), f"{status} · {round(elapsed)} ms · " + (f"id={gen.get('id')} {gen.get('duration')}s {gen.get('format')}" if isinstance(gen, dict) and gen.get("id") else str(gen)[:180]))
            if gen_ok:
                status, audio, headers, _e = http_json(base + gen["audioUrl"], raw=True, timeout=30)
                check("saved render served", status == 200 and len(audio) == gen.get("sizeBytes", -1) and len(audio) > 5000, f"{status} · {len(audio)} bytes")
                status, lib, _h, _e = http_json(base + "/api/library")
                check("library lists render", any(item.get("id") == gen["id"] for item in lib.get("items", [])), f"count={lib.get('count')}")
                status, deleted, _h, _e = http_json(base + f"/api/library/{gen['id']}", method="DELETE")
                status2, lib2, _h, _e = http_json(base + "/api/library")
                check("DELETE /api/library/{id}", status in (200, 204) and not any(item.get("id") == gen["id"] for item in lib2.get("items", [])), f"{status} · count={lib2.get('count')}")

            report["enginePid"] = runtime.get("pid")
            stopped_pids.add(int(runtime.get("pid") or 0))
            kill_tree(int(runtime.get("pid") or 0))
            # give the port a moment to clear
            time.sleep(0.4)

        # -------------------------------------------------------------------
        # 4. MCP stdio server: handshake + tool call + auto-start
        # -------------------------------------------------------------------
        print(f"\n[{args.label}] MCP stdio handshake + auto-start test")
        mcp = McpStdio([str(python), str(run_mcp)], cwd=str(backend), env=env)
        try:
            init = mcp.request(
                "initialize",
                {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "auralis-verify", "version": "1.0.0"},
                },
                timeout=30,
            )
            server_info = (init.get("result") or {}).get("serverInfo") or {}
            check("MCP initialize", init.get("result", {}).get("protocolVersion") is not None, json.dumps(server_info))
            mcp.notify("notifications/initialized", {})

            tools_msg = mcp.request("tools/list", {}, timeout=20)
            tool_names = [tool.get("name") for tool in (tools_msg.get("result") or {}).get("tools", [])]
            check("MCP tools/list has 10 TTS tools", len(tool_names) == 10, ", ".join(tool_names))
            report["mcpTools"] = tool_names

            status_payload, elapsed = mcp.call_tool("studio_status", {}, timeout=60)
            check(
                "MCP studio_status answers (ok=true)",
                bool(status_payload.get("ok")) and isinstance(status_payload.get("running"), bool),
                f"running={status_payload.get('running')} · {elapsed:.0f} ms",
            )
            print(f"    studio_status (before): {json.dumps(status_payload)[:240]} · {elapsed:.0f} ms")

            gen_payload, elapsed = mcp.call_tool(
                "generate_voice",
                {
                    "script": "This render came from the Auralis MCP server. It runs on this computer and reuses the local studio.",
                    "title": f"MCP verify {args.label}",
                    "overrides": {"format": "mp3"},
                    "output_dir": str(out_dir),
                },
                timeout=180,
            )
            gen_ok = bool(gen_payload.get("ok")) and gen_payload.get("audio_path") and Path(str(gen_payload.get("audio_path"))).is_file()
            audio_path = Path(str(gen_payload.get("audio_path"))) if gen_payload.get("audio_path") else None
            check(
                "MCP generate_voice (auto-starts engine if needed)",
                bool(gen_ok),
                f"{round(elapsed)} ms · " + (f"{audio_path.name} {audio_path.stat().st_size} bytes" if audio_path and audio_path.is_file() else json.dumps(gen_payload)[:260]),
            )
            report["mcpGenerateMs"] = round(elapsed)

            status2, elapsed = mcp.call_tool("studio_status", {}, timeout=30)
            check(
                "MCP studio_status after render",
                bool(status2.get("ok")) and bool(status2.get("running")),
                json.dumps(status2)[:220],
            )

            gen_id = gen_payload.get("generation_id") or gen_payload.get("id")
            check("MCP generate_voice returned generation_id", bool(gen_id), f"generation_id={gen_id}")
            if gen_ok and gen_id:
                listed, _e = mcp.call_tool("list_generations", {"limit": 10}, timeout=30)
                in_lib = any(str(item.get("generation_id")) == str(gen_id) for item in listed.get("generations", [])) if isinstance(listed, dict) else False
                check("MCP list_generations sees render", bool(listed.get("ok")) and in_lib, f"id={gen_id} · ok={listed.get('ok')} · total={listed.get('total')}")
                deleted, _e = mcp.call_tool("delete_generation", {"generation_id": str(gen_id)}, timeout=30)
                check("MCP delete_generation", bool(deleted.get("ok")), json.dumps(deleted)[:200])
                listed2, _e = mcp.call_tool("list_generations", {"limit": 10}, timeout=30)
                gone = not any(str(item.get("generation_id")) == str(gen_id) for item in listed2.get("generations", [])) if isinstance(listed2, dict) else False
                check("MCP library cleaned up", gone, f"total={listed2.get('total') if isinstance(listed2, dict) else '?'}")
        finally:
            mcp.close()

        # Clean up the MCP-auto-started engine (if any) via runtime.json.
        time.sleep(0.2)
        runtime_file = data_dir / "runtime.json"
        if runtime_file.is_file():
            try:
                rt = json.loads(runtime_file.read_text(encoding="utf-8"))
                pid = int(rt.get("pid") or 0)
                if pid and pid not in stopped_pids:
                    kill_tree(pid)
                    stopped_pids.add(pid)
                    report["mcpAutoStartedPid"] = pid
            except Exception:
                pass

        report["failures"] = failures
        print("\n" + json.dumps(report, indent=2))
        print(f"\nRESULT [{args.label}]: {'ALL PASS' if not failures else str(len(failures)) + ' FAILURE(S)'}")
        return 0 if not failures else 1
    finally:
        for pid in stopped_pids:
            if pid:
                kill_tree(pid)
        # leave work dir behind only when failing
        if not failures:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
