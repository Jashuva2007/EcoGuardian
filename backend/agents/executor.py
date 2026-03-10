"""
Executor Agent — The Nurturing Rain 🌧️
Converts the Planner's strategy into concrete, time-bound actions:
- Full dated task calendar anchored to user's start date
- Priority-sorted to-do list with completion tracking
- In-app reminder schedule (daily watering + milestone alerts)
- Shopping list grouped by urgency with INR cost estimates
- Progress tracking scaffold
"""

from datetime import datetime, timedelta, timezone
from typing import Optional


def execute_plan(plan: dict, start_date: Optional[str] = None) -> dict:
    base = datetime.fromisoformat(start_date) if start_date else datetime.now(timezone.utc)

    # Anchor to next Monday
    days_to_monday = (7 - base.weekday()) % 7
    week_start = base + timedelta(days=days_to_monday if days_to_monday > 0 else 0)

    # ── Dated task schedule ──────────────────────────────────────────────────
    task_schedule = []
    all_tasks = []

    for week_item in plan.get("weekly_plan", []):
        week_num  = week_item["week"]
        w_start   = week_start + timedelta(weeks=week_num - 1)
        w_end     = w_start + timedelta(days=6)

        day_slots = [0, 1, 3, 5]   # Mon, Tue, Thu, Sat
        priority_map = {0: "high", 1: "high", 2: "medium", 3: "low"}

        dated_tasks = []
        for i, task_text in enumerate(week_item.get("tasks", [])):
            due = w_start + timedelta(days=day_slots[i % 4])
            task = {
                "task_id":   f"w{week_num}_t{i+1}",
                "task":      task_text,
                "due_date":  due.strftime("%Y-%m-%d"),
                "due_label": due.strftime("%a, %d %b %Y"),
                "week":      week_num,
                "priority":  priority_map[i % 4],
                "completed": False,
            }
            dated_tasks.append(task)
            all_tasks.append(task)

        milestone = week_item.get("milestone")
        task_schedule.append({
            "week":       week_num,
            "theme":      week_item["theme"],
            "focus":      week_item["focus"],
            "week_start": w_start.strftime("%Y-%m-%d"),
            "week_end":   w_end.strftime("%Y-%m-%d"),
            "week_label": f"Week {week_num}: {w_start.strftime('%d %b')} – {w_end.strftime('%d %b %Y')}",
            "tasks":      dated_tasks,
            "milestone":  {
                "description":  milestone,
                "target_date":  w_end.strftime("%Y-%m-%d"),
                "target_label": w_end.strftime("%a, %d %b %Y"),
                "achieved":     False,
            } if milestone else None,
            "warnings": week_item.get("warnings", []),
        })

    # ── Upcoming tasks (next 7 days from today) ──────────────────────────────
    today = datetime.now(timezone.utc)
    upcoming = sorted(
        [t for t in all_tasks if 0 <= (datetime.fromisoformat(t["due_date"]).replace(tzinfo=timezone.utc) - today).days <= 7],
        key=lambda t: t["due_date"]
    )[:6]

    # If no tasks start in next 7 days (plan starts in future), show week 1
    if not upcoming and task_schedule:
        upcoming = task_schedule[0]["tasks"][:4]

    # ── In-app reminder schedule ─────────────────────────────────────────────
    reminders = []

    # Watering reminders every other day for 8 weeks
    for d in range(56):
        if d % 2 == 0:
            r_date = week_start + timedelta(days=d)
            reminders.append({
                "type":    "watering",
                "icon":    "💧",
                "message": "Time to check soil moisture and water your plants",
                "date":    r_date.strftime("%Y-%m-%d"),
                "time":    "07:30",
                "done":    False,
            })

    # Milestone reminders (2 days before)
    for w in task_schedule:
        if w["milestone"]:
            remind_dt = datetime.fromisoformat(w["week_end"]) - timedelta(days=2)
            reminders.append({
                "type":    "milestone",
                "icon":    "🏆",
                "message": f"Milestone approaching: {w['milestone']['description']}",
                "date":    remind_dt.strftime("%Y-%m-%d"),
                "time":    "09:00",
                "done":    False,
            })

    # Fertiliser reminders (Weeks 3, 4, 5, 6)
    for week_num in [3, 4, 5, 6]:
        fert_date = week_start + timedelta(weeks=week_num - 1)
        reminders.append({
            "type":    "fertiliser",
            "icon":    "🌿",
            "message": f"Week {week_num} fertiliser application due",
            "date":    fert_date.strftime("%Y-%m-%d"),
            "time":    "08:00",
            "done":    False,
        })

    reminders.sort(key=lambda r: r["date"])

    # ── Shopping list split ──────────────────────────────────────────────────
    shopping = plan.get("shopping_list", [])
    shopping_sorted = sorted(
        shopping,
        key=lambda x: ({"essential":0,"recommended":1,"optional":2}.get(x.get("priority","optional"),2), x.get("week_needed",99))
    )
    immediate = [s for s in shopping_sorted if s.get("week_needed",1) <= 2]
    later     = [s for s in shopping_sorted if s.get("week_needed",1) > 2]

    total_cost_inr = sum(s.get("estimated_cost_inr", 0) for s in shopping_sorted)
    essential_cost = sum(s.get("estimated_cost_inr", 0) for s in shopping_sorted if s.get("priority") == "essential")

    return {
        "execution_id":      f"eco_{int(today.timestamp())}",
        "garden_start_date": week_start.strftime("%Y-%m-%d"),
        "garden_end_date":   (week_start + timedelta(weeks=8)).strftime("%Y-%m-%d"),
        "task_schedule":     task_schedule,
        "upcoming_tasks":    upcoming,
        "reminders":         reminders[:40],
        "shopping": {
            "immediate_needs":  immediate,
            "later_needs":      later,
            "total_items":      len(shopping),
            "total_cost_inr":   total_cost_inr,
            "essential_cost_inr": essential_cost,
        },
        "progress": {
            "total_tasks":        len(all_tasks),
            "completed_tasks":    0,
            "total_milestones":   sum(1 for w in task_schedule if w["milestone"]),
            "achieved_milestones":0,
            "completion_pct":     0,
        },
        "generated_at": today.isoformat(),
    }
