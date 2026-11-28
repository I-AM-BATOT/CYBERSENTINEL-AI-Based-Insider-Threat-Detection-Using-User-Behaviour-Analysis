"""Simulated working days for demo employees (clearly synthetic): one normal day or one attack-style day."""
import hashlib

import numpy as np
import pandas as pd

KINDS = ("normal", "usb_exfiltration", "email_leak", "job_hunting")


def day_events(user: str, day: pd.Timestamp, kind: str) -> list[dict]:
    seed = int(hashlib.md5(f"{user}|{day.date()}|{kind}".encode()).hexdigest()[:8], 16)
    r = np.random.default_rng(seed)
    pc = f"PC-{int(hashlib.md5(user.encode()).hexdigest()[:4], 16) % 9000}"
    out: list[dict] = []
    ri = lambda a, b: int(r.integers(a, b + 1))

    def add(kind_, hour, minute, **f):
        ts = day + pd.Timedelta(hours=int(hour), minutes=int(minute) % 60)
        out.append({"type": kind_, "user": user, "timestamp": ts.isoformat(), "pc": pc, **f})

    def mail(hour, ext, size, att):
        to = ";".join(["colleague@dtaa.com"] + [f"outside{i}@gmail.com" for i in range(ext)])
        add("email", hour, ri(0, 59), to=to, cc="", bcc="", size=size, attachments=att)

    night = kind in ("usb_exfiltration", "email_leak")
    add("logon", ri(21, 22) if night else ri(8, 9), ri(0, 59), activity="Logon")
    if kind in ("normal", "job_hunting"):
        for _ in range(ri(8, 13)):
            mail(ri(9, 17), 1 if r.random() < 0.08 else 0, ri(20000, 50000), ri(0, 2))
        for _ in range(ri(2, 6)):
            add("file", ri(10, 16), ri(0, 59), filename=f"report{ri(1, 999)}.doc")
        for _ in range(ri(5, 10)):
            add("http", ri(9, 17), ri(0, 59), url="http://www.news.com/story")
    if kind == "job_hunting":
        for _ in range(ri(10, 18)):
            add("http", ri(10, 17), ri(0, 59), url="http://www.monster.com/jobs")
        for _ in range(ri(4, 8)):
            add("http", 20, ri(0, 59), url="http://www.indeed.com/jobs")
        mail(15, 2, 60000, 1)
    if kind == "usb_exfiltration":
        for i in range(ri(3, 5)):
            add("device", 22, i * 5, activity="Connect")
        for i in range(ri(25, 40)):
            add("file", ri(22, 23), ri(0, 59), filename=f"data{i}." + ("exe" if i < 3 else "doc"))
        for _ in range(2):
            add("http", 23, ri(0, 59), url="http://www.dropbox.com/upload")
    if kind == "email_leak":
        for _ in range(ri(6, 10)):
            mail(ri(20, 23), 3, ri(150000, 400000), ri(3, 5))
        for i in range(ri(5, 10)):
            add("file", ri(20, 23), ri(0, 59), filename=f"secret{i}.doc")
        for _ in range(2):
            add("http", 22, ri(0, 59), url="http://www.dropbox.com/upload")
    return out
