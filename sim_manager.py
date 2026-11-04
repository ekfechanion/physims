#!/usr/bin/env python3
"""
Sim Manager — Διαχείριση Προσομοιώσεων Φυσικής
Τρέξε: python3 sim_manager.py
"""

import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext
import subprocess, threading, re, json
from pathlib import Path

BG       = "#0f1117"
BG2      = "#1a1d27"
BG3      = "#22263a"
ACCENT   = "#4f8ef7"
GREEN    = "#3ecf8e"
RED      = "#f87171"
YELLOW   = "#fbbf24"
TEXT     = "#e8eaf0"
MUTED    = "#8890a8"
FONT     = ("Segoe UI", 10)
FONT_B   = ("Segoe UI", 10, "bold")
FONT_MON = ("Courier New", 9)

ICON_MAP = {
    ("electron","ohm","electric"):            "⚡",
    ("water","nerou","torricelli","clock"):   "💧",
    ("hourglass","klepsydra"):                "⏳",
    ("sand","ammos","granul"):                "⌛",
    ("newton","second_law","kinisi"):         "🔴",
    ("eythygrammi","linear","motion"):        "➡️",
    ("dissol","dialy"):                       "🧪",
    ("hydro","pressure","piesi"):             "🌊",
    ("lab",):                                 "🔬",
}
TAG_MAP = {
    ("electron","ohm","electric"):                    ["Ηλεκτρισμός"],
    ("newton","second_law","kinisi","eythygrammi"):   ["Μηχανική"],
    ("water","nerou","torricelli","hydro"):           ["Ρευστά"],
    ("klepsydra","hourglass","clock"):                ["Κλεψύδρα","Ρευστά"],
    ("sand","ammos"):                                 ["Κοκκώδη Μέσα"],
    ("dissol",):                                      ["Χημεία","Ρευστά"],
    ("hydrostatic","pressure"):                       ["Υδροστατική"],
}

def guess_icon(f):
    f = f.lower()
    for keys, icon in ICON_MAP.items():
        if any(k in f for k in keys): return icon
    return "🔬"

def guess_tags(f):
    f = f.lower()
    tags = set()
    for keys, t in TAG_MAP.items():
        if any(k in f for k in keys): tags.update(t)
    return sorted(tags) if tags else ["Φυσική"]

def slug_to_title(filename):
    name = re.sub(r'\.html?$', '', filename, flags=re.I)
    return name.replace('-',' ').replace('_',' ').title()

def build_js_list(sims):
    lines = ["const simulations = ["]
    for s in sims:
        tags_js = ", ".join(f'"{t}"' for t in s["tags"])
        lines.append(f'  {{ file: "{s["file"]}", title: "{s["title"]}", icon: "{s["icon"]}", tags: [{tags_js}] }},')
    lines.append("];")
    return "\n".join(lines)


class SimManager(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Sim Manager — Προσομοιώσεις Φυσικής")
        self.geometry("860x620")
        self.minsize(600, 480)
        self.configure(bg=BG)

        self.repo_dir  = tk.StringVar(value=str(Path.home() / "simulations"))
        self.simulations = []
        self.meta_file = Path(__file__).parent / "meta.json"
        self.meta      = self._load_meta()

        self._build_ui()
        self._scan_files()

    # ── UI ──────────────────────────────────────────────────────────────────
    def _build_ui(self):

        # ── Γραμμή 1: τίτλος + φάκελος ──
        row1 = tk.Frame(self, bg=BG2, pady=8)
        row1.pack(fill="x")

        tk.Label(row1, text="⚛  Sim Manager", bg=BG2, fg=TEXT,
                 font=("Segoe UI", 12, "bold")).pack(side="left", padx=14)

        tk.Label(row1, text="Φάκελος repo:", bg=BG2, fg=MUTED,
                 font=FONT).pack(side="left", padx=(20, 4))

        tk.Entry(row1, textvariable=self.repo_dir, bg=BG3, fg=TEXT,
                 insertbackground=TEXT, font=FONT_MON, relief="flat", bd=4
                 ).pack(side="left", fill="x", expand=True, padx=4)

        self._btn(row1, "📂  Επιλογή φακέλου", self._browse,
                  bg=BG3, fg=ACCENT).pack(side="left", padx=(4, 14))

        # ── Γραμμή 2: κουμπιά git ──
        row2 = tk.Frame(self, bg=BG3, pady=8)
        row2.pack(fill="x")

        self._btn(row2, "⬇   Git Pull",      self._git_pull,
                  bg="#1e3a5f", fg="#7ab4ff", pad=14).pack(side="left", padx=10)
        self._btn(row2, "💾   Αποθήκευση",   self._save,
                  bg="#1a3328", fg=GREEN,    pad=14).pack(side="left", padx=4)
        self._btn(row2, "⬆   Commit & Push", self._git_push,
                  bg="#2d1f5e", fg="#b09ef7", pad=14).pack(side="left", padx=10)

        tk.Label(row2, text="(διπλό κλικ σε γραμμή για επεξεργασία)",
                 bg=BG3, fg=MUTED, font=("Segoe UI", 9)).pack(side="right", padx=14)

        # ── Status bar (κάτω) ──
        status_bar = tk.Frame(self, bg=BG3, pady=4)
        status_bar.pack(fill="x", side="bottom")
        self.status_dot = tk.Label(status_bar, text="●", bg=BG3, fg=GREEN, font=FONT)
        self.status_dot.pack(side="left", padx=(12, 4))
        self.status_var = tk.StringVar(value="Έτοιμο")
        tk.Label(status_bar, textvariable=self.status_var,
                 bg=BG3, fg=MUTED, font=FONT).pack(side="left")
        self.count_var = tk.StringVar(value="")
        tk.Label(status_bar, textvariable=self.count_var,
                 bg=BG3, fg=MUTED, font=FONT).pack(side="right", padx=12)

        # ── Log (κάτω) ──
        log_frame = tk.Frame(self, bg=BG2)
        log_frame.pack(fill="x", side="bottom")
        tk.Label(log_frame, text="Αποτέλεσμα git:", bg=BG2, fg=MUTED,
                 font=FONT).pack(anchor="w", padx=12, pady=(6, 0))
        self.log = scrolledtext.ScrolledText(
            log_frame, height=6, bg=BG3, fg="#a8b4cc",
            font=FONT_MON, relief="flat", bd=0,
            insertbackground=TEXT, state="disabled")
        self.log.pack(fill="x", padx=8, pady=(2, 8))
        self.log.tag_config("ok",  foreground=GREEN)
        self.log.tag_config("err", foreground=RED)
        self.log.tag_config("hd",  foreground=ACCENT)

        # ── Πίνακας προσομοιώσεων ──
        table_frame = tk.Frame(self, bg=BG)
        table_frame.pack(fill="both", expand=True, padx=6, pady=6)

        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview",
            background=BG2, foreground=TEXT, fieldbackground=BG2,
            rowheight=30, font=FONT, borderwidth=0)
        style.configure("Treeview.Heading",
            background=BG3, foreground=MUTED,
            font=("Segoe UI", 9, "bold"), relief="flat")
        style.map("Treeview",
            background=[("selected", BG3)],
            foreground=[("selected", ACCENT)])

        cols = ("icon", "title", "tags", "file")
        self.tree = ttk.Treeview(table_frame, columns=cols,
                                  show="headings", selectmode="browse")
        self.tree.heading("icon",  text="Icon")
        self.tree.heading("title", text="Τίτλος")
        self.tree.heading("tags",  text="Tags")
        self.tree.heading("file",  text="Αρχείο")
        self.tree.column("icon",  width=55,  anchor="center", stretch=False)
        self.tree.column("title", width=230, anchor="w")
        self.tree.column("tags",  width=210, anchor="w")
        self.tree.column("file",  width=260, anchor="w")

        sb = ttk.Scrollbar(table_frame, orient="vertical",
                            command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self._on_double_click)

    def _btn(self, parent, text, cmd, bg=BG3, fg=TEXT, pad=10):
        return tk.Button(parent, text=text, command=cmd,
                         bg=bg, fg=fg, activebackground=BG,
                         activeforeground=ACCENT, font=FONT_B,
                         relief="flat", bd=0, padx=pad, pady=6,
                         cursor="hand2")

    # ── Repo / scan ─────────────────────────────────────────────────────────
    def _browse(self):
        d = filedialog.askdirectory(title="Επιλογή φακέλου repo",
                                    initialdir=self.repo_dir.get())
        if d:
            self.repo_dir.set(d)
            self._scan_files()

    def _scan_files(self):
        repo = Path(self.repo_dir.get())
        if not repo.exists():
            self._set_status(f"❌ Δεν βρέθηκε: {repo}", RED)
            return
        files = sorted(f.name for f in repo.glob("*.html")
                       if f.name.lower() != "index.html")
        self.simulations = []
        for fname in files:
            m = self.meta.get(fname, {})
            self.simulations.append({
                "file":  fname,
                "title": m.get("title") or slug_to_title(fname),
                "icon":  m.get("icon")  or guess_icon(fname),
                "tags":  m.get("tags")  or guess_tags(fname),
            })
        self._refresh_table()
        self._set_status(f"✅ Βρέθηκαν {len(files)} προσομοιώσεις", GREEN)
        self.count_var.set(f"{len(files)} αρχεία")

    def _refresh_table(self):
        self.tree.delete(*self.tree.get_children())
        for s in self.simulations:
            self.tree.insert("", "end", values=(
                s["icon"], s["title"], ", ".join(s["tags"]), s["file"]))

    # ── Double-click ─────────────────────────────────────────────────────────
    def _on_double_click(self, event):
        item = self.tree.focus()
        if not item: return
        idx = self.tree.index(item)
        EditDialog(self, self.simulations[idx], idx, self._on_edit_done)

    def _on_edit_done(self, idx, updated):
        self.simulations[idx] = updated
        self._refresh_table()

    # ── Save ─────────────────────────────────────────────────────────────────
    def _save(self):
        index_path = Path(self.repo_dir.get()) / "index.html"

        # Έλεγχος ύπαρξης
        if not index_path.exists():
            self._set_status(f"❌ Δεν βρέθηκε: {index_path}", RED)
            tk.messagebox.showerror("Σφάλμα",
                f"Δεν βρέθηκε index.html στο:\n{index_path}\n\n"
                "Βεβαιώσου ότι έχεις επιλέξει τον σωστό φάκελο repo.")
            return

        # Έλεγχος ότι είναι το σωστό αρχείο (όχι Flask template)
        file_content = index_path.read_text(encoding="utf-8")
        if "@@SIMULATIONS_START" not in file_content:
            self._set_status("❌ Λάθος index.html — δεν έχει markers", RED)
            tk.messagebox.showerror("Σφάλμα",
                f"Το αρχείο:\n{index_path}\n\n"
                "δεν περιέχει τους markers @@SIMULATIONS_START / @@SIMULATIONS_END.\n\n"
                "Βεβαιώσου ότι το index.html του repo είναι αυτό που δημιουργήσαμε.")
            return

        # Επιβεβαίωση
        ok = tk.messagebox.askokcancel("Επιβεβαίωση αποθήκευσης",
            f"Θα ενημερωθεί το αρχείο:\n\n{index_path}\n\n"
            f"με {len(self.simulations)} προσομοιώσεις.\n\nΣυνέχεια;")
        if not ok:
            return

        # Αποθήκευση meta
        for s in self.simulations:
            self.meta[s["file"]] = {
                "title": s["title"], "icon": s["icon"], "tags": s["tags"]}
        self.meta_file.write_text(
            json.dumps(self.meta, ensure_ascii=False, indent=2), encoding="utf-8")

        # Ενημέρωση index.html
        new_js  = build_js_list(self.simulations)
        pattern = r'(// @@SIMULATIONS_START\n).*?(// @@SIMULATIONS_END)'
        new_content, n = re.subn(pattern,
                                  r'\g<1>' + new_js + '\n' + r'\2',
                                  file_content, flags=re.DOTALL)
        if n == 0:
            self._set_status("❌ Αποτυχία αντικατάστασης markers", RED)
            return
        index_path.write_text(new_content, encoding="utf-8")
        self._set_status(f"✅ Αποθηκεύτηκε → {index_path}", GREEN)

    # ── Git ──────────────────────────────────────────────────────────────────
    def _git_pull(self):
        self._run_git_async(["pull"], "⬇  Git Pull")

    def _git_push(self):
        def do():
            for args, label in [
                (["add", "index.html"],                       "git add"),
                (["commit", "-m", "Update index via sim_manager"], "git commit"),
                (["push"],                                    "git push"),
            ]:
                rc = self._run_git_sync(args, label)
                if rc not in (0, 1): break
            self._set_status("✅ Push ολοκληρώθηκε", GREEN)
        threading.Thread(target=do, daemon=True).start()

    def _run_git_async(self, args, label):
        self._log_clear()
        self._log(f"▶ {label}\n", "hd")
        self._set_status(f"⏳ {label}…", YELLOW)
        def worker():
            try:
                proc = subprocess.Popen(
                    ["git"] + args, cwd=self.repo_dir.get(),
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, bufsize=1)
                for line in proc.stdout:
                    self._log(line)
                proc.wait()
                clr = GREEN if proc.returncode == 0 else RED
                self._set_status(
                    ("✅" if proc.returncode == 0 else "❌") + f" {label} (code {proc.returncode})", clr)
            except Exception as e:
                self._log(f"❌ {e}\n", "err")
                self._set_status("❌ Σφάλμα", RED)
        threading.Thread(target=worker, daemon=True).start()

    def _run_git_sync(self, args, label):
        self._log(f"▶ git {' '.join(args)}\n", "hd")
        try:
            proc = subprocess.Popen(
                ["git"] + args, cwd=self.repo_dir.get(),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, bufsize=1)
            for line in proc.stdout:
                self._log(line)
            proc.wait()
            return proc.returncode
        except Exception as e:
            self._log(f"❌ {e}\n", "err")
            return -1

    # ── Log helpers ──────────────────────────────────────────────────────────
    def _log_clear(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def _log(self, msg, tag=None):
        self.log.configure(state="normal")
        t = tag or ("ok" if msg.startswith("✅") else "err" if msg.startswith("❌") else None)
        self.log.insert("end", msg, t)
        self.log.see("end")
        self.log.configure(state="disabled")
        self.update_idletasks()

    def _set_status(self, msg, color=MUTED):
        self.status_var.set(msg)
        self.status_dot.configure(fg=color)

    def _load_meta(self):
        if self.meta_file.exists():
            return json.loads(self.meta_file.read_text(encoding="utf-8"))
        return {}


# ── Παράθυρο επεξεργασίας ───────────────────────────────────────────────────
class EditDialog(tk.Toplevel):
    ICONS    = ["⚡","💧","⏳","⌛","🔴","➡️","🧪","🌊","🕰️","🧲","🔬","🔵","🌡️","🔦","🔊","⚛️"]
    ALL_TAGS = ["Ηλεκτρισμός","Μηχανική","Ρευστά","Κλεψύδρα",
                "Κοκκώδη Μέσα","Χημεία","Υδροστατική","Φυσική"]

    def __init__(self, parent, sim, idx, callback):
        super().__init__(parent)
        self.sim      = dict(sim)
        self.sim_idx  = idx
        self.callback = callback
        self.tags     = list(sim["tags"])

        self.title(f"Επεξεργασία — {sim['file']}")
        self.configure(bg=BG)
        self.resizable(False, False)
        self._build()
        self.update_idletasks()
        self.geometry("500x400")
        self.grab_set()
        self.focus_force()

    def _build(self):
        pad = {"padx": 16, "pady": 5}

        tk.Label(self, text=self.sim["file"], bg=BG, fg=MUTED,
                 font=FONT_MON).pack(anchor="w", padx=16, pady=(12,0))

        # Τίτλος
        tk.Label(self, text="Τίτλος", bg=BG, fg=MUTED, font=FONT).pack(anchor="w", padx=16)
        self.title_var = tk.StringVar(value=self.sim["title"])
        tk.Entry(self, textvariable=self.title_var, bg=BG3, fg=TEXT,
                 insertbackground=TEXT, font=FONT, relief="flat",
                 bd=6, width=46).pack(anchor="w", **pad)

        # Icon
        tk.Label(self, text="Icon", bg=BG, fg=MUTED, font=FONT).pack(anchor="w", padx=16)
        icon_frame = tk.Frame(self, bg=BG)
        icon_frame.pack(anchor="w", padx=16, pady=4)
        self.icon_var = tk.StringVar(value=self.sim["icon"])
        for ic in self.ICONS:
            tk.Radiobutton(icon_frame, text=ic, variable=self.icon_var, value=ic,
                           bg=BG, fg=TEXT, selectcolor=BG3, activebackground=BG,
                           font=("Segoe UI", 14), indicatoron=False,
                           relief="flat", bd=2, padx=3, pady=2,
                           cursor="hand2").pack(side="left")

        # Tags
        tk.Label(self, text="Tags", bg=BG, fg=MUTED, font=FONT).pack(anchor="w", padx=16)
        self.tags_frame = tk.Frame(self, bg=BG)
        self.tags_frame.pack(anchor="w", padx=16, pady=4, fill="x")
        self._render_tags()

        # Κουμπιά
        btn_row = tk.Frame(self, bg=BG)
        btn_row.pack(side="bottom", pady=14)
        tk.Button(btn_row, text="✅  Αποθήκευση", command=self._save,
                  bg=GREEN, fg="#0f1a14", font=FONT_B, relief="flat",
                  padx=16, pady=6, cursor="hand2").pack(side="left", padx=8)
        tk.Button(btn_row, text="Ακύρωση", command=self.destroy,
                  bg=BG3, fg=MUTED, font=FONT, relief="flat",
                  padx=12, pady=6, cursor="hand2").pack(side="left")

    def _render_tags(self):
        for w in self.tags_frame.winfo_children():
            w.destroy()
        for tag in self.tags:
            f = tk.Frame(self.tags_frame, bg=BG3, padx=6, pady=2)
            f.pack(side="left", padx=3)
            tk.Label(f, text=tag, bg=BG3, fg="#7ab4ff", font=FONT).pack(side="left")
            tk.Button(f, text="✕", bg=BG3, fg=MUTED, font=("Segoe UI", 8),
                      relief="flat", bd=0, cursor="hand2",
                      command=lambda t=tag: self._remove_tag(t)).pack(side="left")
        # Μενού προσθήκης tag
        mb = tk.Menubutton(self.tags_frame, text="+ tag", bg=BG2, fg=ACCENT,
                            font=FONT, relief="flat", cursor="hand2")
        m = tk.Menu(mb, tearoff=0, bg=BG3, fg=TEXT,
                    activebackground=BG, activeforeground=ACCENT)
        for t in self.ALL_TAGS:
            m.add_command(label=t, command=lambda tag=t: self._add_tag(tag))
        m.add_separator()
        m.add_command(label="+ Νέο tag…", command=self._custom_tag)
        mb["menu"] = m
        mb.pack(side="left", padx=4)

    def _add_tag(self, tag):
        if tag not in self.tags:
            self.tags.append(tag)
            self._render_tags()

    def _remove_tag(self, tag):
        self.tags = [t for t in self.tags if t != tag]
        self._render_tags()

    def _custom_tag(self):
        win = tk.Toplevel(self)
        win.title("Νέο tag"); win.configure(bg=BG)
        win.geometry("260x100"); win.grab_set()
        tk.Label(win, text="Όνομα tag:", bg=BG, fg=TEXT, font=FONT).pack(pady=(14,4))
        v = tk.StringVar()
        e = tk.Entry(win, textvariable=v, bg=BG3, fg=TEXT, font=FONT,
                     insertbackground=TEXT, relief="flat", bd=6)
        e.pack(); e.focus()
        def ok(ev=None):
            if v.get().strip(): self._add_tag(v.get().strip())
            win.destroy()
        e.bind("<Return>", ok)
        tk.Button(win, text="OK", command=ok, bg=ACCENT, fg="white",
                  font=FONT_B, relief="flat", padx=10).pack(pady=8)

    def _save(self):
        self.sim["title"] = self.title_var.get().strip()
        self.sim["icon"]  = self.icon_var.get()
        self.sim["tags"]  = self.tags
        self.callback(self.sim_idx, self.sim)
        self.destroy()


if __name__ == "__main__":
    app = SimManager()
    app.mainloop()
