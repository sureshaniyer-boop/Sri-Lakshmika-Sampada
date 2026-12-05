"""Local SLS review console. Run on a trusted desktop with private runtime credentials."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox
import webbrowser

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--state-dir", required=True)
    ap.add_argument("--config", required=True)
    args = ap.parse_args()
    state = Path(args.state_dir).expanduser().resolve()
    config = Path(args.config).expanduser().resolve()
    worker = Path(__file__).with_name("queue_worker.py")
    root = tk.Tk()
    root.title("Sri Lakshmika Sampada | Digital Employee")
    root.geometry("920x560")
    root.minsize(700, 440)
    shell = ttk.Frame(root, padding=18)
    shell.pack(fill="both", expand=True)
    ttk.Label(shell, text="Sri Lakshmika Sampada", font=("TkDefaultFont", 20, "bold")).pack(anchor="w")
    ttk.Label(shell, text="Digital Employee • Product review and publishing").pack(anchor="w", pady=(2,16))
    tree = ttk.Treeview(shell, columns=("sku","state","updated"), show="headings", selectmode="browse")
    for col, label, width in (("sku","Product SKU",140),("state","Status",240),("updated","Last updated (UTC)",260)):
        tree.heading(col, text=label)
        tree.column(col, width=width)
    tree.pack(fill="both", expand=True)
    notice = tk.StringVar(value="Ready. Select a product to review its six images.")
    ttk.Label(shell, textvariable=notice, wraplength=760).pack(anchor="w", pady=10)
    bar = ttk.Frame(shell)
    bar.pack(fill="x")
    buttons = []
    busy = False
    jobs = {}
    def invoke(*cmd):
        return subprocess.run([sys.executable, str(worker), "--state-dir", str(state), *cmd],
                              capture_output=True, text=True, check=False)
    def refresh():
        nonlocal jobs
        result = invoke("status")
        if result.returncode:
            notice.set("Cannot read queue. Check private setup.")
            return
        try:
            jobs = {r["sku"]:r for r in json.loads(result.stdout)}
        except Exception:
            notice.set("Queue output could not be read.")
            return
        selected = tree.selection()
        tree.delete(*tree.get_children())
        for row in jobs.values():
            tree.insert("", "end", iid=row["sku"], values=(row["sku"],row["state"],row["updated"][:19]))
        if selected and selected[0] in jobs:
            tree.selection_set(selected[0])
    def selection():
        items = tree.selection()
        if not items:
            messagebox.showinfo("Select product", "Select a product from the queue first.")
            return None
        return items[0]
    def launch(*cmd):
        nonlocal busy
        if busy:
            return
        busy = True
        for b in buttons:
            b.configure(state="disabled")
        notice.set("Working: " + cmd[0] + "…")
        def finish(result):
            nonlocal busy
            busy = False
            for b in buttons:
                b.configure(state="normal")
            if result.returncode:
                notice.set("Action failed. Check the private runtime logs and setup.")
                # Never display raw provider errors or credentials in the UI.
            else:
                notice.set("Action completed: " + cmd[0])
            refresh()
        def run():
            try:
                result = invoke(*cmd)
            except Exception:
                result = subprocess.CompletedProcess(cmd,1)
            root.after(0, lambda: finish(result))
        threading.Thread(target=run, daemon=True).start()
    def review():
        sku = selection()
        if not sku:
            return
        path = state / "drafts" / sku / "review.jpg"
        if not path.is_file():
            messagebox.showinfo("Not ready","No completed review image exists for this product.")
            return
        webbrowser.open(path.as_uri())
        # Full-size files and metadata may be inspected in the draft folder.
        folder = path.parent
        if os.name == "nt":
            os.startfile(str(folder))
        else:
            webbrowser.open(folder.as_uri())
    def approve():
        sku = selection()
        if sku and messagebox.askyesno("Approve product", "Have you checked all six full-size previews against the physical material, and verified the price, stock, colour and SKU? Approval permits the images to be pushed to the public review branch."):
            launch("approve", sku)
    def reject():
        sku = selection()
        if sku and messagebox.askyesno("Reject product","Reject this draft without publishing?"):
            launch("reject", sku)
    def submit():
        sku = selection()
        if sku and messagebox.askyesno("Create publishing request","Submit the approved images and product details to GitHub for final review? Nothing will be merged automatically."):
            launch("submit",sku)
    def open_pr():
        sku = selection()
        if sku:
            url = jobs.get(sku,{}).get("detail","")
            if url.startswith("https://github.com/sureshaniyer-boop/Sri-Lakshmika-Sampada/pull/"):
                webbrowser.open(url)
            else:
                messagebox.showinfo("Not submitted","This product has no publishing request yet.")
    for text, action in (("Scan Drive",lambda:launch("scan","--config",str(config))),
                         ("Review images",review),("Approve",approve),("Reject",reject),
                         ("Submit to GitHub",submit),("Open PR",open_pr),("Refresh",refresh)):
        b = ttk.Button(bar,text=text,command=action)
        b.pack(side="left",padx=(0,5))
        buttons.append(b)
    refresh()
    root.mainloop()

if __name__ == "__main__":
    main()
