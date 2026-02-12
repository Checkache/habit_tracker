import sqlite3
import sys
import os
import calendar
from datetime import date, datetime
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog


DB_NAME = "habits.db"


def resource_path(relative_path: str) -> str:
    """Получить путь к файлу, работает и для .exe."""
    try:
        base_path = sys._MEIPASS  # type: ignore[attr-defined]
    except Exception:
        base_path = os.path.abspath(".")
    return os.path.join(base_path, relative_path)


class HabitTrackerApp:
    def __init__(self, master: tk.Tk) -> None:
        self.master = master
        self.master.title("Трекер привычек")
        self.master.geometry("520x360")
        self.master.resizable(False, False)

        self.conn = self._init_db()

        self._build_ui()
        self.refresh_habits()
        self.refresh_stats()

    # ---------- База данных ----------
    def _init_db(self) -> sqlite3.Connection:
        conn = sqlite3.connect(resource_path(DB_NAME))
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS habits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                streak INTEGER NOT NULL DEFAULT 0,
                last_done TEXT
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS habit_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                habit_id INTEGER NOT NULL,
                done_date TEXT NOT NULL,
                UNIQUE(habit_id, done_date)
            )
            """
        )
        conn.commit()
        return conn

    def _fetch_habits(self):
        """Получить список привычек и при необходимости сбросить streak, если пропущен день."""
        cur = self.conn.cursor()
        cur.execute("SELECT id, name, streak, last_done FROM habits ORDER BY id")
        rows = cur.fetchall()

        today = date.today()
        updated = False
        habits = []

        for habit_id, name, streak, last_done_str in rows:
            last_done_date = None
            if last_done_str:
                try:
                    last_done_date = datetime.strptime(last_done_str, "%Y-%m-%d").date()
                except ValueError:
                    last_done_date = None

            # Если streak был >0, но пользователь пропустил хотя бы один день,
            # сбрасываем streak в 0.
            if last_done_date is not None:
                days_diff = (today - last_done_date).days
                if days_diff > 1 and streak != 0:
                    streak = 0
                    updated = True
                    cur.execute(
                        "UPDATE habits SET streak = ? WHERE id = ?",
                        (streak, habit_id),
                    )

            habits.append((habit_id, name, streak, last_done_str))

        if updated:
            self.conn.commit()

        return habits

    def _add_habit_to_db(self, name: str):
        cur = self.conn.cursor()
        cur.execute(
            "INSERT INTO habits (name, streak, last_done) VALUES (?, 0, NULL)",
            (name,),
        )
        self.conn.commit()

    def _update_habit_done(self, habit_id: int, current_streak: int, last_done_str: str | None):
        today = date.today()
        today_str = today.strftime("%Y-%m-%d")

        last_done_date = None
        if last_done_str:
            try:
                last_done_date = datetime.strptime(last_done_str, "%Y-%m-%d").date()
            except ValueError:
                last_done_date = None

        if last_done_date == today:
            # Уже отмечено сегодня — просто сообщаем и выходим.
            messagebox.showinfo("Уже выполнено", "Эта привычка уже отмечена сегодня.")
            return

        if last_done_date is None:
            new_streak = 1
        else:
            diff = (today - last_done_date).days
            if diff == 1:
                new_streak = current_streak + 1
            else:
                # Пропущен как минимум один день — начинаем streak заново.
                new_streak = 1

        cur = self.conn.cursor()
        cur.execute(
            "UPDATE habits SET streak = ?, last_done = ? WHERE id = ?",
            (new_streak, today_str, habit_id),
        )
        self.conn.commit()
        self._log_history(habit_id, today_str)

    def _log_history(self, habit_id: int, done_date: str):
        """Сохранить запись о выполнении привычки в историю."""
        cur = self.conn.cursor()
        cur.execute(
            "INSERT OR IGNORE INTO habit_history (habit_id, done_date) VALUES (?, ?)",
            (habit_id, done_date),
        )
        self.conn.commit()

    def _get_completed_days_for_month(self, year: int, month: int):
        """Вернуть множество дат (date), когда в указанном месяце была выполнена любая привычка."""
        first_day = date(year, month, 1)
        _, num_days = calendar.monthrange(year, month)
        last_day = date(year, month, num_days)

        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT DISTINCT done_date
            FROM habit_history
            WHERE done_date BETWEEN ? AND ?
            """,
            (
                first_day.strftime("%Y-%m-%d"),
                last_day.strftime("%Y-%m-%d"),
            ),
        )
        rows = cur.fetchall()

        completed = set()
        for (d_str,) in rows:
            try:
                d = datetime.strptime(d_str, "%Y-%m-%d").date()
                completed.add(d)
            except ValueError:
                continue

        return completed

    # ---------- UI ----------
    def _build_ui(self):
        # Две вкладки: Привычки и Статистика
        self.notebook = ttk.Notebook(self.master)
        self.notebook.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        habits_tab = ttk.Frame(self.notebook)
        stats_tab = ttk.Frame(self.notebook)

        self.notebook.add(habits_tab, text="Привычки")
        self.notebook.add(stats_tab, text="Статистика")

        self._build_habits_tab(habits_tab)
        self._build_stats_tab(stats_tab)

    def _build_habits_tab(self, parent):
        # Верхняя панель с кнопкой добавления
        top_frame = ttk.Frame(parent, padding=(10, 10, 10, 5))
        top_frame.pack(side=tk.TOP, fill=tk.X)

        add_btn = ttk.Button(
            top_frame,
            text="+ Добавить привычку",
            command=self.on_add_habit,
        )
        add_btn.pack(side=tk.LEFT)

        # Заголовки таблицы
        header_frame = ttk.Frame(parent, padding=(10, 0, 10, 0))
        header_frame.pack(side=tk.TOP, fill=tk.X)

        ttk.Label(header_frame, text="Привычка", width=25, anchor="w").grid(
            row=0, column=0, padx=(0, 5)
        )
        ttk.Label(header_frame, text="Streak", width=8, anchor="center").grid(
            row=0, column=1, padx=(0, 5)
        )
        ttk.Label(header_frame, text="Последняя отметка", width=18, anchor="center").grid(
            row=0, column=2, padx=(0, 5)
        )
        ttk.Label(header_frame, text="").grid(row=0, column=3)  # под кнопку

        # Область со списком привычек (прокручиваемая, на всякий случай)
        list_container = ttk.Frame(parent, padding=(10, 5, 10, 10))
        list_container.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        canvas = tk.Canvas(list_container, borderwidth=0, highlightthickness=0)
        scrollbar = ttk.Scrollbar(list_container, orient="vertical", command=canvas.yview)
        self.habits_frame = ttk.Frame(canvas)

        self.habits_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )

        canvas.create_window((0, 0), window=self.habits_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def _build_stats_tab(self, parent):
        container = ttk.Frame(parent, padding=(10, 10, 10, 10))
        container.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self.stats_month_label = ttk.Label(
            container,
            text="",
            font=("TkDefaultFont", 11, "bold"),
        )
        self.stats_month_label.pack(side=tk.TOP, pady=(0, 5))

        self.stats_canvas = tk.Canvas(
            container,
            borderwidth=1,
            relief="solid",
            background="white",
        )
        self.stats_canvas.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

    def _clear_habits_frame(self):
        for child in self.habits_frame.winfo_children():
            child.destroy()

    def refresh_habits(self):
        self._clear_habits_frame()
        habits = self._fetch_habits()

        if not habits:
            ttk.Label(self.habits_frame, text="Пока нет ни одной привычки.").grid(
                row=0, column=0, sticky="w", pady=5
            )
            return

        for row_idx, (habit_id, name, streak, last_done_str) in enumerate(habits):
            name_lbl = ttk.Label(self.habits_frame, text=name, width=25, anchor="w")
            name_lbl.grid(row=row_idx, column=0, sticky="w", padx=(0, 5), pady=3)

            streak_lbl = ttk.Label(
                self.habits_frame, text=str(streak), width=8, anchor="center"
            )
            streak_lbl.grid(row=row_idx, column=1, padx=(0, 5), pady=3)

            last_done_text = last_done_str if last_done_str else "—"
            last_done_lbl = ttk.Label(
                self.habits_frame, text=last_done_text, width=18, anchor="center"
            )
            last_done_lbl.grid(row=row_idx, column=2, padx=(0, 5), pady=3)

            done_btn = ttk.Button(
                self.habits_frame,
                text="✓ Выполнено",
                command=lambda hid=habit_id, s=streak, ld=last_done_str: self.on_done_click(
                    hid, s, ld
                ),
                width=12,
            )
            done_btn.grid(row=row_idx, column=3, padx=(0, 0), pady=3)

    def refresh_stats(self):
        """Перерисовать календарь статистики на текущий месяц."""
        # Может быть вызван до инициализации вкладки статистики
        if not hasattr(self, "stats_canvas"):
            return

        today = date.today()
        year, month = today.year, today.month

        # Названия месяцев по-русски
        month_names_ru = {
            1: "Январь",
            2: "Февраль",
            3: "Март",
            4: "Апрель",
            5: "Май",
            6: "Июнь",
            7: "Июль",
            8: "Август",
            9: "Сентябрь",
            10: "Октябрь",
            11: "Ноябрь",
            12: "Декабрь",
        }
        month_title = month_names_ru.get(month, f"{month}")
        self.stats_month_label.config(text=f"{month_title} {year}")

        completed_days = self._get_completed_days_for_month(year, month)

        first_weekday, num_days = calendar.monthrange(year, month)  # 0 = понедельник

        weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]

        cell_w = 40
        cell_h = 30
        weeks = ((first_weekday + num_days - 1) // 7) + 1

        width = cell_w * 7 + 20
        height = cell_h * (weeks + 1) + 20  # +1 строка под заголовки дней недели

        self.stats_canvas.config(width=width, height=height)
        self.stats_canvas.delete("all")

        x_offset = 10
        y_offset = 10

        # Заголовок дней недели
        for col, name in enumerate(weekdays):
            x = x_offset + col * cell_w + cell_w / 2
            y = y_offset + cell_h / 2
            self.stats_canvas.create_text(
                x,
                y,
                text=name,
                font=("TkDefaultFont", 9, "bold"),
            )

        # Дни месяца
        for day in range(1, num_days + 1):
            day_date = date(year, month, day)
            day_index = first_weekday + (day - 1)
            row = day_index // 7 + 1  # +1 из-за строки заголовков
            col = day_index % 7

            x1 = x_offset + col * cell_w
            y1 = y_offset + row * cell_h
            x2 = x1 + cell_w
            y2 = y1 + cell_h

            fill_color = "#4caf50" if day_date in completed_days else "#d0d0d0"

            self.stats_canvas.create_rectangle(
                x1,
                y1,
                x2,
                y2,
                fill=fill_color,
                outline="#aaaaaa",
            )
            self.stats_canvas.create_text(
                x1 + 5,
                y1 + 5,
                text=str(day),
                anchor="nw",
                font=("TkDefaultFont", 9),
            )

    # ---------- Обработчики ----------
    def on_add_habit(self):
        name = simpledialog.askstring("Новая привычка", "Название привычки:", parent=self.master)
        if name:
            name = name.strip()
            if not name:
                messagebox.showwarning("Пустое название", "Название не может быть пустым.")
                return
            self._add_habit_to_db(name)
            self.refresh_habits()

    def on_done_click(self, habit_id: int, streak: int, last_done_str: str | None):
        self._update_habit_done(habit_id, streak, last_done_str)
        self.refresh_habits()
        self.refresh_stats()

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass


def main():
    root = tk.Tk()
    app = HabitTrackerApp(root)

    def on_close():
        app.close()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


if __name__ == "__main__":
    main()

