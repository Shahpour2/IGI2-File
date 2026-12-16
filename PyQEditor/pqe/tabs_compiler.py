"""Compiler / Tools tab: QSC syntax check, QVM inspector, experimental
QSC -> QVM compiler (byte-verified subset)."""

import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from . import theme
from . import qsc
from . import qvm as qvmmod
from .qvm import read_qvm, QvmError, CompileError, disassemble, compile_statements


class CompilerTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master)
        self.app = app

        bar = tk.Frame(self, bg=theme.BG_PANEL)
        bar.pack(fill="x")
        ttk.Button(bar, text="Syntax Check File", command=self.check_file).pack(side="left", padx=4, pady=4)
        ttk.Button(bar, text="Check Current Editor File", command=self.check_current).pack(side="left", padx=2)
        ttk.Button(bar, text="Check Whole Folder", command=self.check_folder).pack(side="left", padx=2)
        ttk.Button(bar, text="Inspect .qvm", command=self.inspect_qvm).pack(side="left", padx=(16, 2))
        ttk.Button(bar, text="Compile QSC -> QVM (experimental)", style="Accent.TButton",
                   command=self.compile_qsc).pack(side="left", padx=(16, 2))

        warn = ("EXPERIMENTAL: the compiler reproduces the verified aiIdle.qvm subset "
                "byte-for-byte (plain calls + if-chains, int/string args). Always keep a "
                "backup of your original .qvm files.")
        ttk.Label(self, text=warn, style="Dim.TLabel", wraplength=900).pack(fill="x", padx=8, pady=(2, 4))

        pan = ttk.Frame(self)
        pan.pack(fill="both", expand=True)

        self.log = tk.Text(pan, bg=theme.BG, fg=theme.FG, relief="flat",
                           insertbackground=theme.FG, font=("Consolas", 9))
        lsb = ttk.Scrollbar(pan, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=lsb.set)
        lsb.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)

        self.log.tag_configure("err", foreground=theme.ERROR_FG)
        self.log.tag_configure("warn", foreground=theme.WARN_FG)
        self.log.tag_configure("ok", foreground=theme.OK_FG)
        self.log.tag_configure("dim", foreground=theme.FG_DIM)
        self.log.tag_configure("head", foreground=theme.C_CONST,
                               font=("Consolas", 9, "bold underline"))

        self._log_header("PyQEditor tools ready. QSC syntax checker, QVM inspector and an "
                         "experimental QSC->QVM compiler are available.")

    # ----------------------------------------------------------- logging
    def _log_header(self, text):
        self.log.insert("end", text + "\n", ("dim",))
        self.log.see("end")

    def _log(self, text, tag=None):
        self.log.insert("end", text + "\n", (tag,) if tag else ())
        self.log.see("end")

    def _load_keywords(self):
        return self.app.keywords or set()

    # ------------------------------------------------------ syntax check
    def check_current(self):
        ed = self.app.editor_tab.current_editor()
        if not ed:
            messagebox.showinfo("Syntax Check", "Open a QSC file in the Script Editor first.")
            return
        self.check_text(ed.get(), self.app.editor_tab.current, editor=ed)

    def check_file(self):
        path = filedialog.askopenfilename(title="Select QSC file",
                                          filetypes=[("QSC files", "*.qsc"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError as e:
            messagebox.showerror("Syntax Check", str(e))
            return
        self.check_text(text, path)

    def check_text(self, text, path, editor=None):
        self.log.insert("end", "\n=== SYNTAX CHECK: %s ===\n" % (path or "<buffer>"), ("head",))
        issues, stats = qsc.validate(text, self._load_keywords())
        for iss in issues:
            tag = "err" if iss.severity == "error" else "warn"
            self._log(iss.render(), tag)
            if editor is not None and iss.severity == "error":
                pass
        n_err = sum(1 for i in issues if i.severity == "error")
        n_warn = sum(1 for i in issues if i.severity == "warning")
        color = "ok" if n_err == 0 else "err"
        self._log("RESULT: %d error(s), %d warning(s)  |  functions=%d calls=%d "
                  "if=%d strings=%d max_depth=%d"
                  % (n_err, n_warn, stats.get("functions", 0), stats.get("calls", 0),
                     stats.get("ifs", 0), stats.get("strings", 0), stats.get("max_depth", 0)), color)
        if editor is not None and issues:
            editor.mark_error_line(issues[0].line)
        return issues, stats

    def check_folder(self):
        folder = filedialog.askdirectory(title="Select folder with .qsc files to check")
        if not folder:
            return
        self.log.insert("end", "\n=== BATCH CHECK: %s ===\n" % folder, ("head",))
        files = []
        for root, _dirs, names in os.walk(folder):
            for n in names:
                if n.lower().endswith(".qsc"):
                    files.append(os.path.join(root, n))
        files.sort()
        if not files:
            self._log("no .qsc files found", "warn")
            return
        total_err = total_warn = 0
        bad = 0
        kw = self._load_keywords()
        for path in files:
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError as e:
                self._log("%s: read error %s" % (path, e), "err")
                continue
            issues, _stats = qsc.validate(text, kw)
            n_err = sum(1 for i in issues if i.severity == "error")
            n_warn = sum(1 for i in issues if i.severity == "warning")
            total_err += n_err
            total_warn += n_warn
            if n_err or n_warn:
                bad += 1
                self._log("%s: %d error(s), %d warning(s)" % (path, n_err, n_warn),
                          "err" if n_err else "warn")
                for iss in issues[:6]:
                    self._log("   " + iss.render(), "err" if iss.severity == "error" else "warn")
        self._log("BATCH RESULT: %d file(s) checked, %d file(s) with findings, "
                  "%d error(s), %d warning(s)" % (len(files), bad, total_err, total_warn),
                  "ok" if total_err == 0 else "err")

    # ------------------------------------------------------- qvm inspect
    def inspect_qvm(self):
        path = filedialog.askopenfilename(title="Select .qvm file",
                                          filetypes=[("QVM files", "*.qvm"), ("All files", "*.*")])
        if not path:
            return
        self.log.insert("end", "\n=== QVM INSPECTOR: %s ===\n" % path, ("head",))
        try:
            q = read_qvm(path)
        except QvmError as e:
            self._log("ERROR: %s" % e, "err")
            return
        self._log("size=%d bytes  version=%d  flag=%d" % (q.size, q.version, q.flag1))
        self._log("string table: %d entries (at 0x%x, data at 0x%x, %d bytes)"
                  % (len(q.strings), q.table_off, q.str_off, q.str_size))
        self._log("code: at 0x%x, %d bytes" % (q.code_off, q.code_size))
        self._log("")
        self._log("STRINGS:")
        for i, s in enumerate(q.strings):
            self._log("  [%3d] %s" % (i, s))
        self._log("")
        self._log("DISASSEMBLY:")
        for line in disassemble(q):
            self._log("  " + line)

    # ---------------------------------------------------------- compile
    def compile_qsc(self):
        # prefer the file currently open in the editor
        src_path = self.app.editor_tab.current
        if not src_path or not os.path.isfile(src_path):
            src_path = filedialog.askopenfilename(title="Select QSC file to compile",
                                                  filetypes=[("QSC files", "*.qsc"), ("All files", "*.*")])
            if not src_path:
                return
        text = None
        ed = self.app.editor_tab.current_editor()
        if ed and self.app.editor_tab.current == src_path:
            text = ed.get()          # compile what's in the editor (unsaved edits included)
        else:
            try:
                with open(src_path, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read()
            except OSError as e:
                messagebox.showerror("Compile", str(e))
                return

        self.log.insert("end", "\n=== COMPILE (experimental): %s ===\n" % src_path, ("head",))

        issues, _ = qsc.validate(text, self._load_keywords())
        n_err = sum(1 for i in issues if i.severity == "error")
        if n_err:
            self._log("Cannot compile: %d syntax error(s) found. Fix them first:" % n_err, "err")
            shown = 0
            for iss in issues:
                if iss.severity == "error" and shown < 10:
                    self._log("  " + iss.render(), "err")
                    shown += 1
            return

        res = qsc.parse_source(text)
        try:
            image = compile_statements(res.stmts)
        except CompileError as e:
            self._log("COMPILE FAILED: %s" % e, "err")
            self._log("Tip: the experimental compiler supports plain call statements and "
                      "if-chains with '==' conditions; int/string/constant arguments.")
            return

        out_default = os.path.splitext(src_path)[0] + ".qvm"
        out_path = filedialog.asksaveasfilename(
            title="Save compiled .qvm as", initialfile=os.path.basename(out_default),
            defaultextension=".qvm", filetypes=[("QVM files", "*.qvm")])
        if not out_path:
            self._log("Compile cancelled (no output path).", "warn")
            return
        if os.path.exists(out_path):
            bak = out_path + ".bak"
            try:
                with open(out_path, "rb") as f_in, open(bak, "wb") as f_out:
                    f_out.write(f_in.read())
                self._log("backup written: %s" % bak, "warn")
            except OSError as e:
                self._log("COMPILE ABORTED: could not write backup file: %s" % e, "err")
                self._log("Original output was not overwritten.", "warn")
                return
        try:
            with open(out_path, "wb") as f:
                f.write(image)
        except OSError as e:
            self._log("COMPILE FAILED: %s" % e, "err")
            return
        self._log("OK: wrote %s (%d bytes)" % (out_path, len(image)), "ok")
        self._log("NOTE: output follows the reverse-engineered subset verified against "
                  "aiIdle.qvm (byte-identical). Test in game with backups.", "warn")

    def check_from_request(self, path):
        """Called from the editor toolbar: check a specific path."""
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError as e:
            messagebox.showerror("Syntax Check", str(e))
            return
        self.check_text(text, path)
