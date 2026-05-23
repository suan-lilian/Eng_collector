#!/usr/bin/env python3
"""
EngPet Widget — 영어 단어 수집 반려동물
Cmd+C 복사 → Shift+C 저장 + 위젯 더블클릭으로 직접 입력
"""

import webview
import threading
import json
import urllib.request
import urllib.parse
import urllib.error
import subprocess
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime
from pathlib import Path

try:
    from pynput import keyboard
    KEYBOARD_AVAILABLE = True
except ImportError:
    KEYBOARD_AVAILABLE = False
    print("[EngPet] 'pynput' 설치 필요: pip install pynput")

DATA_FILE = Path.home() / ".engpet_list.json"
SKIN_FILE = Path.home() / ".engpet_skin.json"
PORT = 9848

# ── 데이터 ─────────────────────────────────────────────
def load_list():
    try:
        if DATA_FILE.exists():
            return json.loads(DATA_FILE.read_text(encoding="utf-8"))
        return []
    except Exception as e:
        print(f"[EngPet] load_list 오류: {e}")
        return []

def save_list(data):
    try:
        DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as e:
        print(f"[EngPet] save_list 오류: {e}")

# ── 사전 API ────────────────────────────────────────────
def fetch_definition(word):
    word = word.strip().lower().split()[0]
    try:
        url = f"https://api.dictionaryapi.dev/api/v2/entries/en/{urllib.parse.quote(word)}"
        req = urllib.request.Request(url, headers={"User-Agent": "EngPet/1.0"})
        with urllib.request.urlopen(req, timeout=5) as res:
            data = json.loads(res.read())
            meanings = data[0].get("meanings", [])
            if meanings:
                part = meanings[0].get("partOfSpeech", "")
                defs = meanings[0].get("definitions", [])
                if defs:
                    definition = defs[0].get("definition", "")
                    return f"{part}. {definition}" if part else definition
    except Exception as e:
        print(f"[EngPet] 사전 오류: {e}")
    return ""

# ── 클립보드 ────────────────────────────────────────────
def get_clipboard():
    try:
        return subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=2).stdout.strip()
    except:
        return ""

def get_selected_text():
    return get_clipboard()

# ── JS ↔ Python API ────────────────────────────────────
class EngPetAPI:
    def __init__(self):
        self.window = None
        self.hotkey_listener = None

    def get_list(self):
        return load_list()

    def add_word(self, word: str, definition: str = "", source: str = "manual"):
        try:
            word = word.strip()
            if not word:
                return {"ok": False}

            # definition이 비어있으면 자동으로 사전에서 가져오기
            if not definition:
                definition = fetch_definition(word)

            lst = load_list()

            # 중복 체크 - 중복이면 카운트 증가
            for item in lst:
                if item["word"].lower() == word.lower():
                    item["duplicateAttempts"] = item.get("duplicateAttempts", 0) + 1
                    save_list(lst)
                    return {"ok": False, "error": "duplicate", "attempts": item["duplicateAttempts"]}

            # 새 단어 추가
            lst.append({
                "word": word,
                "definition": definition,
                "added": datetime.now().strftime("%Y-%m-%d"),
                "source": source,
                "duplicateAttempts": 0
            })
            save_list(lst)
            return {"ok": True, "count": len(lst), "definition": definition}
        except Exception as e:
            print(f"[EngPet] add_word 오류: {e}")
            return {"ok": False, "error": "exception"}

    def update_word(self, index: int, definition: str):
        """단어의 뜻을 수정"""
        try:
            lst = load_list()
            if 0 <= index < len(lst):
                lst[index]["definition"] = definition
                save_list(lst)
                return {"ok": True}
            return {"ok": False, "error": "index out of range"}
        except Exception as e:
            print(f"[EngPet] update_word 오류: {e}")
            return {"ok": False, "error": "exception"}

    def toggle_favorite(self, index: int):
        """단어의 즐겨찾기 상태 토글"""
        try:
            lst = load_list()
            if 0 <= index < len(lst):
                lst[index]["favorite"] = not lst[index].get("favorite", False)
                save_list(lst)
                return {"ok": True, "favorite": lst[index]["favorite"]}
            return {"ok": False, "error": "index out of range"}
        except Exception as e:
            print(f"[EngPet] toggle_favorite 오류: {e}")
            return {"ok": False, "error": "exception"}

    def delete_word(self, index: int):
        try:
            lst = load_list()
            if 0 <= index < len(lst):
                lst.pop(index)
                save_list(lst)
            return {"ok": True}
        except Exception as e:
            print(f"[EngPet] delete_word 오류: {e}")
            return {"ok": False}

    def clear_all(self):
        try:
            save_list([])
            return {"ok": True}
        except Exception as e:
            print(f"[EngPet] clear_all 오류: {e}")
            return {"ok": False}

    def get_skin(self):
        try:
            if SKIN_FILE.exists():
                return json.loads(SKIN_FILE.read_text(encoding="utf-8"))
            return {}
        except Exception as e:
            print(f"[EngPet] get_skin 오류: {e}")
            return {}

    def move_window(self, dx: int, dy: int):
        try:
            if self.window:
                # 현재 위치에 델타를 더해서 이동
                current_x = self.window.x if hasattr(self.window, 'x') else 80
                current_y = self.window.y if hasattr(self.window, 'y') else 80
                self.window.move(current_x + dx, current_y + dy)
        except Exception as e:
            print(f"[EngPet] move_window 오류: {e}")

    def quit_app(self):
        try:
            if self.window:
                self.window.destroy()
        except Exception as e:
            print(f"[EngPet] quit_app 오류: {e}")

    def pause_hotkey(self):
        """단축키 리스너 일시 정지 (input 입력 중 사용)"""
        try:
            if self.hotkey_listener:
                self.hotkey_listener.pause()
        except Exception as e:
            print(f"[EngPet] pause_hotkey 오류: {e}")

    def resume_hotkey(self):
        """단축키 리스너 재개"""
        try:
            if self.hotkey_listener:
                self.hotkey_listener.resume()
        except Exception as e:
            print(f"[EngPet] resume_hotkey 오류: {e}")

# ── 전역 단축키 (Shift+C) ────────────────────
class HotkeyListener:
    def __init__(self, api):
        self.api = api
        self.current_keys = set()
        self.running = True
        self.last_clipboard = ""
        self.paused = False  # 일시 정지 플래그

    def start(self):
        # 환경변수로 단축키 비활성화 가능
        import os
        if os.environ.get("ENGPET_NO_HOTKEY") == "1":
            print("[EngPet] ⚠️  단축키 비활성 (환경변수 설정)")
            print("[EngPet]   직접 입력만 사용: 위젯 더블클릭")
            return

        # pynput 방식 시도 (불안정할 수 있음)
        if KEYBOARD_AVAILABLE:
            threading.Thread(target=self._start_pynput_listener, daemon=True).start()
        else:
            print("[EngPet] ⚠️  pynput 미설치: 직접 입력만 가능")
            print("[EngPet]   직접 입력: 위젯 더블클릭")

    def pause(self):
        """keyboard listener 일시 정지"""
        self.paused = True

    def resume(self):
        """keyboard listener 재개"""
        self.paused = False

    def _start_pynput_listener(self):
        """pynput 기반 키보드 리스너 (별도 스레드, 자동 재시작)"""
        restart_count = 0
        max_restarts = 3

        while self.running and restart_count < max_restarts:
            try:
                def on_press(key):
                    try:
                        # 일시 정지 중이면 무시
                        if self.paused:
                            return True

                        # Shift 키 체크
                        if 'shift' in str(key).lower():
                            self.current_keys.add('shift')
                            return True

                        # C 키 체크
                        if hasattr(key, 'char') and key.char and key.char.lower() == 'c':
                            if 'shift' in self.current_keys:
                                threading.Thread(target=self._handle_save, daemon=True).start()
                            return True
                    except:
                        pass
                    return True

                def on_release(key):
                    try:
                        # 일시 정지 중이면 무시
                        if self.paused:
                            return True

                        if 'shift' in str(key).lower():
                            self.current_keys.discard('shift')
                    except:
                        pass
                    return True

                listener = keyboard.Listener(
                    on_press=on_press,
                    on_release=on_release,
                    suppress=False
                )
                listener.daemon = True

                if restart_count == 0:
                    print("[EngPet] ✓ 단축키 활성 (Shift+C)")
                    print("[EngPet]   사용법: Cmd+C 복사 → Shift+C 저장")
                    print("[EngPet]   직접 입력: 위젯 더블클릭")
                else:
                    print(f"[EngPet] 단축키 재시작 ({restart_count}/{max_restarts})")

                listener.start()
                listener.join()  # listener가 종료될 때까지 대기

            except Exception as e:
                restart_count += 1
                if restart_count < max_restarts:
                    print(f"[EngPet] 단축키 오류, 재시작 시도 중... ({restart_count}/{max_restarts})")
                    time.sleep(1)
                else:
                    print(f"[EngPet] ⚠️  단축키 비활성 (재시작 실패)")
                    print("[EngPet]   직접 입력만 사용: 위젯 더블클릭")
                    break

    def _handle_save(self):
        try:
            time.sleep(0.05)
            text = get_clipboard()
            if not text or len(text) > 50:
                return

            word = text.strip().split()[0] if len(text.split()) > 3 else text.strip()
            word = word.strip(".,!?;:\"'()[]").strip()
            if not word or len(word) < 2:
                return

            print(f"[EngPet] 단어 저장: {word}")
            definition = fetch_definition(word)
            result = self.api.add_word(word, definition, source="hotkey")

            if self.api.window:
                try:
                    if result.get("error") == "duplicate":
                        self.api.window.evaluate_js(f"window.triggerDuplicate({json.dumps(word)})")
                    else:
                        self.api.window.evaluate_js(f"window.triggerFeed({json.dumps(word)}, {json.dumps(definition)})")
                except:
                    pass
        except:
            pass
# ── HTTP 서버 ───────────────────────────────────────────
def make_handler(api):
    dashboard_html = (Path(__file__).parent / "dashboard.html").read_text(encoding="utf-8")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def _cors(self):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")

        def do_OPTIONS(self):
            self.send_response(200)
            self._cors()
            self.end_headers()

        def do_GET(self):
            if self.path == "/dashboard":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self._cors()
                self.end_headers()
                self.wfile.write(dashboard_html.encode("utf-8"))
            elif self.path == "/list":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self._cors()
                self.end_headers()
                self.wfile.write(json.dumps({"list": load_list()}, ensure_ascii=False).encode())
            else:
                self.send_response(404)
                self.end_headers()

        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self._cors()
            self.end_headers()
            try:
                msg = json.loads(body) if body else {}
                path = self.path

                if path == "/add":
                    word = msg.get("word", "").strip()
                    definition = msg.get("definition", "")
                    source = msg.get("source", "manual")
                    if word and not definition:
                        definition = fetch_definition(word)
                    result = api.add_word(word, definition, source)
                    if result.get("ok") and api.window:
                        api.window.evaluate_js(
                            f"window.triggerFeed({json.dumps(word)}, {json.dumps(definition)})"
                        )
                    self.wfile.write(json.dumps({**result, "definition": definition}).encode())
                    return

                elif path == "/delete":
                    api.delete_word(msg.get("index", -1))

                elif path == "/clear":
                    api.clear_all()

                elif path == "/update":
                    index = msg.get("index", -1)
                    definition = msg.get("definition", "")
                    result = api.update_word(index, definition)
                    self.wfile.write(json.dumps(result).encode())
                    return

                elif path == "/favorite":
                    index = msg.get("index", -1)
                    result = api.toggle_favorite(index)
                    self.wfile.write(json.dumps(result).encode())
                    return

                elif path == "/skin":
                    SKIN_FILE.write_text(json.dumps(msg, ensure_ascii=False), encoding="utf-8")
                    if api.window:
                        api.window.evaluate_js(f"window.applySkin({json.dumps(msg)})")

                self.wfile.write(b'{"ok":true}')
            except Exception as e:
                print(f"[EngPet] 오류: {e}")
                self.wfile.write(b'{"ok":false}')
    return Handler

# ── 메인 ───────────────────────────────────────────────
def main():
    api = EngPetAPI()
    html_path = Path(__file__).parent / "index.html"

    server = HTTPServer(("127.0.0.1", PORT), make_handler(api))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"[EngPet] 서버 시작 → http://127.0.0.1:{PORT}")
    print(f"[EngPet] 대시보드 → http://127.0.0.1:{PORT}/dashboard")

    # 단축키 리스너 시작
    hotkey = HotkeyListener(api)
    api.hotkey_listener = hotkey  # API에서 접근 가능하도록 연결
    hotkey.start()

    window = webview.create_window(
        title="EngPet",
        url=str(html_path),
        width=160,
        height=320,
        x=80,
        y=80,
        resizable=False,
        frameless=True,
        transparent=True,
        on_top=True,
        background_color="#FFFCF2",
        js_api=api,
        min_size=(120, 180),
    )
    api.window = window
    webview.start(debug=False)

if __name__ == "__main__":
    main()
