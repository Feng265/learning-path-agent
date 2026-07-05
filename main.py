from __future__ import annotations

from datetime import date

from src.agents.learning_agent import LearningAgent
from src.config import load_config
from src.memory.memory_service import MemoryService


HELP_TEXT = """
Commands:
  /profile     Create or update your learning profile
  /today       Show today's planned task
  /done        Mark today's task as completed
  /note        Save a learning note into vector memory
  /error       Save a mistake into vector memory
  /reviews     Show due spaced-repetition reviews
  /weekly      Run weekly planning reflection now
  /help        Show commands
  /exit        Quit

You can also chat naturally, for example:
  找个免费的 Python 数据分析课程
  我以前在 SQL 这里犯过什么错
  明天帮我找一个学习时间段
""".strip()


def _input_multiline(prompt: str) -> str:
    print(prompt)
    return input("> ").strip()


def main() -> None:
    config = load_config()
    memory = MemoryService(config)
    agent = LearningAgent(config, memory)

    print("Learning Path Agent started. Type /help for commands.")
    print()

    while True:
        user_input = input("you> ").strip()
        if not user_input:
            continue

        command = user_input.lower()
        if command in {"/exit", "exit", "quit"}:
            print("bye.")
            break

        if command == "/help":
            print(HELP_TEXT)
            continue

        if command == "/profile":
            goal = _input_multiline("Learning goal:")
            foundation = _input_multiline("Current foundation:")
            available_time = _input_multiline("Available study time, for example: weekdays 1h, weekend 3h:")
            memory.save_profile(goal, foundation, available_time)
            result = agent.chat("请基于我的学习画像生成本周学习计划")
            print(result)
            continue

        if command == "/today":
            task = memory.get_today_task()
            if not task:
                print("No task for today. Run /profile or /weekly to create a plan.")
            else:
                print(f"{task['title']}\n{task['objective']}\nTopics: {', '.join(task['topics'])}")
            continue

        if command == "/done":
            task = memory.get_today_task()
            if not task:
                print("No task for today.")
                continue
            rating = input("Feedback (easy/medium/difficult): ").strip() or "medium"
            minutes_raw = input("Actual minutes: ").strip() or "0"
            note = input("Short note: ").strip()
            try:
                actual_minutes = int(minutes_raw)
            except ValueError:
                actual_minutes = 0
            memory.complete_task(task["id"], rating, note, actual_minutes)
            print("Completed and review items have been scheduled.")
            continue

        if command == "/note":
            topic = input("Topic: ").strip() or "general"
            text = _input_multiline("Note:")
            memory.add_note(topic, text, kind="note")
            print("Saved to vector memory.")
            continue

        if command == "/error":
            topic = input("Topic: ").strip() or "general"
            text = _input_multiline("Mistake:")
            memory.add_note(topic, text, kind="error")
            print("Saved as a mistake memory.")
            continue

        if command == "/reviews":
            due = memory.due_reviews(date.today())
            if not due:
                print("No reviews due now.")
            for item in due:
                print(f"- {item['topic']} ({item['interval_days']} day review): {item['question']}")
            continue

        if command == "/weekly":
            print(agent.run_weekly_review())
            continue

        print(agent.chat(user_input))


if __name__ == "__main__":
    main()
