from __future__ import annotations

from pathlib import Path
import textwrap

import imageio.v3 as iio
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "learning_agent_tutorial.mp4"

SLIDES = [
    (
        "学习路径规划师 Agent 架构",
        "本项目从被动脚本升级为 LangGraph Agent：规划、执行、反思形成闭环。",
    ),
    (
        "Planning & Reflection",
        "状态图包含 planner、executor、reflector。每周日 20:00 自动复盘，决定加速、复习或更换资源。",
    ),
    (
        "Tool Use",
        "当用户请求课程资源时调用 Tavily 或 DuckDuckGo；当用户请求时间安排时读取 ICS/CalDAV 日历。",
    ),
    (
        "Long-term Memory",
        "SQLite 保存画像、计划、任务、反馈和复习；Chroma 保存学习笔记、错题和历史卡点。",
    ),
    (
        "Proactive Notification",
        "run_scheduler.py 使用 schedule 轮询复习任务，并通过控制台横幅与桌面通知主动提醒。",
    ),
    (
        "运行方式",
        "python main.py 启动命令行 Agent；python run_scheduler.py 启动后台守护；docker compose up --build 一键部署。",
    ),
]


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/simhei.ttf",
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for candidate in candidates:
        path = Path(candidate)
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def _slide(title: str, body: str) -> Image.Image:
    image = Image.new("RGB", (1280, 720), "#f7f8fb")
    draw = ImageDraw.Draw(image)
    title_font = _font(54)
    body_font = _font(34)
    small_font = _font(24)

    draw.rectangle((0, 0, 1280, 88), fill="#172033")
    draw.text((64, 24), "Learning Path Agent 教学视频", fill="#ffffff", font=small_font)
    draw.text((64, 160), title, fill="#172033", font=title_font)

    y = 270
    for line in textwrap.wrap(body, width=29):
        draw.text((64, y), line, fill="#263245", font=body_font)
        y += 52

    draw.rectangle((64, 620, 1216, 624), fill="#35a7ff")
    draw.text((64, 646), "Generated locally from scripts/generate_teaching_video.py", fill="#607086", font=small_font)
    return image


def main() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    frames = []
    fps = 24
    seconds_per_slide = 5
    for title, body in SLIDES:
        frame = _slide(title, body)
        frames.extend([frame] * (fps * seconds_per_slide))
    iio.imwrite(OUTPUT, frames, fps=fps)
    print(f"Generated: {OUTPUT}")


if __name__ == "__main__":
    main()
