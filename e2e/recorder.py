"""Видеозапись прогона теста.

Chrome умеет транслировать вкладку по протоколу DevTools (Page.startScreencast): присылает
JPEG-кадр при каждом изменении страницы. Recorder подключается к той же вкладке, что и Selenium,
собирает кадры в фоновом потоке, а после теста склеивает их в MP4 через ffmpeg
(бинарник из пакета imageio-ffmpeg, отдельно ставить не нужно).
"""

from __future__ import annotations

import base64
import json
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import httpx
import imageio_ffmpeg
from websockets.sync.client import connect

TAIL_SECONDS = 2.5  # последний кадр держится на экране, чтобы успеть прочитать результат


class Recorder:
    def __init__(self, driver):
        address = driver.capabilities["goog:chromeOptions"]["debuggerAddress"]
        targets = httpx.get(f"http://{address}/json", timeout=5).json()
        self.ws_url = next(t for t in targets if t["type"] == "page")["webSocketDebuggerUrl"]
        self.frames: list[tuple[float, bytes]] = []  # (время кадра, JPEG)
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> "Recorder":
        self._thread.start()
        self._ready.wait(timeout=10)
        return self

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=10)

    def _run(self) -> None:
        with connect(self.ws_url, max_size=None, open_timeout=10) as ws:
            ws.send(json.dumps({"id": 1, "method": "Page.startScreencast",
                                "params": {"format": "jpeg", "quality": 85, "maxWidth": 1280, "maxHeight": 1000}}))
            self._ready.set()
            while not self._stop.is_set():
                try:
                    message = json.loads(ws.recv(timeout=0.2))
                except TimeoutError:
                    continue
                if message.get("method") != "Page.screencastFrame":
                    continue
                params = message["params"]
                self.frames.append((params["metadata"].get("timestamp") or time.time(), base64.b64decode(params["data"])))
                ws.send(json.dumps({"id": 2, "method": "Page.screencastFrameAck",
                                    "params": {"sessionId": params["sessionId"]}}))
            ws.send(json.dumps({"id": 3, "method": "Page.stopScreencast"}))

    def save(self, path: Path) -> float | None:
        """Склеивает кадры в MP4. Возвращает время первого кадра (начало видео) или None, если кадров нет."""
        frames = self._without_blank_start()
        if not frames:
            return None
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            lines = []
            for i, (stamp, jpeg) in enumerate(frames):
                name = f"{i:05d}.jpg"
                (Path(tmp) / name).write_bytes(jpeg)
                duration = frames[i + 1][0] - stamp if i + 1 < len(frames) else TAIL_SECONDS
                lines += [f"file '{name}'", f"duration {max(duration, 0.01):.3f}"]
            lines.append(f"file '{len(frames) - 1:05d}.jpg'")  # concat-демуксер берёт длительность последнего кадра только так
            (Path(tmp) / "frames.txt").write_text("\n".join(lines))
            subprocess.run(
                [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
                 "-f", "concat", "-safe", "0", "-i", "frames.txt",
                 "-vf", "fps=25,scale=trunc(iw/2)*2:trunc(ih/2)*2:out_range=tv,setsar=1,format=yuv420p",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "26", "-pix_fmt", "yuv420p",
                 "-movflags", "+faststart", str(path.resolve())],
                cwd=tmp, check=True,
            )
        return frames[0][0]

    def _without_blank_start(self) -> list[tuple[float, bytes]]:
        """Отбрасывает пустые кадры в начале (about:blank и загрузка страницы): однотонный JPEG весит в разы меньше."""
        if not self.frames:
            return []
        sizes = sorted(len(jpeg) for _, jpeg in self.frames)
        threshold = sizes[len(sizes) // 2] / 4
        first = next((i for i, (_, jpeg) in enumerate(self.frames) if len(jpeg) >= threshold), 0)
        return self.frames[first:]
