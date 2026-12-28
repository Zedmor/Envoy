"""Per-launch options. Only the isolated Envoy profile is changed."""

from pathlib import Path


def configure_stories(profile: Path, enabled: bool = False):
    target = profile / "mod/living/common/scripted_triggers/envoy_features.txt"
    value = "yes" if enabled else "no"
    text = f"envoy_stories_enabled = {{ always = {value} }}\n"
    if not target.is_file() or target.read_text(encoding="utf-8-sig") != text:
        stage = target.with_suffix(".new")
        stage.write_text(text, encoding="utf-8-sig")
        stage.replace(target)


def select_options(ru=False):
    """The optional launcher never stores secrets or silently changes providers."""
    import tkinter as tk
    from tkinter import ttk

    def tr(en, russian):
        return russian if ru else en

    root = tk.Tk()
    root.title("Envoy  ·  Crusader Kings III")
    root.resizable(False, False)
    box = ttk.Frame(root, padding=22)
    box.pack()
    model = tk.StringVar(value="codex")
    stories = tk.BooleanVar(value=False)
    choice = []
    ttk.Label(box, text=tr("The council chamber", "Малый совет"), font=("Georgia", 19)).pack(anchor="w")
    ttk.Label(box, text=tr("Dialogue engine", "Собеседники"), padding=(0, 16, 0, 5)).pack(anchor="w")
    for name, text in [
        ("codex", "Codex · Astra 6.3"),
        ("claude-code", "Claude Code"),
        ("claude", "Claude API"),
    ]:
        ttk.Radiobutton(box, text=text, variable=model, value=name).pack(anchor="w")
    ttk.Separator(box).pack(fill="x", pady=14)
    ttk.Checkbutton(
        box, variable=stories, text=tr("Add Envoy story events", "Добавить события Envoy")
    ).pack(anchor="w")
    ttk.Label(
        box,
        text=tr(
            "Leave off for CK3 events only. Enable for petitions and seasonal court politics. Chat, letters and advice on CK3 events work in both modes.",
            "По умолчанию — только события CK3. Включите, чтобы добавить прошения и сезонные придворные интриги. Беседы, письма и советы по событиям CK3 работают в обоих режимах.",
        ),
        wraplength=390,
        justify="left",
        padding=(0, 6, 0, 16),
    ).pack(anchor="w")

    def launch():
        choice.append((model.get(), stories.get()))
        root.destroy()

    ttk.Button(box, text=tr("Play Envoy", "Начать игру"), command=launch).pack(fill="x", ipady=5)
    root.bind("<Escape>", lambda _event: root.destroy())
    root.mainloop()
    return choice[0] if choice else None
