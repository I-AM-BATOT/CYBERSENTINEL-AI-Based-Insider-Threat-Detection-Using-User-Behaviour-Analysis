"""Turn saved daily feature rows back into a stream of log events (for demos and tests).

Only the daily totals are known, so the events are RECONSTRUCTED: the right number of logons, USB connects,
files, emails and web visits are created at plausible hours, so the engine ends each day with the same
features as the original. The original raw events are not used.
"""
import pandas as pd


def _off(hour: int) -> int:
    return int(hour < 7 or hour >= 18)


_COLS = ["logon_n", "logon_off", "pcs_used", "first_hour", "last_hour", "usb_n", "usb_off", "file_n", "file_off",
         "file_exe", "mail_n", "mail_bytes", "mail_attach", "mail_ext", "web_off", "web_job", "web_cloud", "mail_off"]


def _split(total: int, parts: int) -> list[int]:
    if parts <= 0:
        return []
    base, rem = divmod(int(total), parts)
    return [base + (1 if i < rem else 0) for i in range(parts)]


def events_for_row(user: str, day, row: dict) -> list[dict]:
    day = pd.Timestamp(day).normalize()
    out: list[dict] = []

    def add(kind: str, hour: int, minute: int, **fields) -> None:
        ts = day + pd.Timedelta(hours=int(hour), minutes=int(minute) % 60)
        out.append({"type": kind, "user": user, "timestamp": ts.isoformat(), **fields})

    n = int(round(row["logon_n"]))
    if n > 0:
        first, last = int(row["first_hour"]), int(row["last_hour"])
        off = int(round(row["logon_off"]))
        pcs = max(int(round(row["pcs_used"])), 1)
        if n == 1:
            hours = [first]
        else:
            mid = n - 2
            need_off = min(max(off - _off(first) - _off(last), 0), mid)
            off_c = [h for h in range(first, last + 1) if _off(h)] or [first]
            on_c = [h for h in range(first, last + 1) if not _off(h)] or [first]
            hours = ([first] + [off_c[i % len(off_c)] for i in range(need_off)]
                     + [on_c[i % len(on_c)] for i in range(mid - need_off)] + [last])
        for i, h in enumerate(hours):
            add("logon", h, i * 3, pc=f"PC-{i % pcs}", activity="Logon")

    for i in range(int(round(row["usb_n"]))):
        add("device", 19 if i < int(round(row["usb_off"])) else 13, i, pc="PC-0", activity="Connect")

    n_file, f_off, f_exe = int(round(row["file_n"])), int(round(row["file_off"])), int(round(row["file_exe"]))
    for i in range(n_file):
        add("file", 20 if i < f_off else 11, i, pc="PC-0", filename=f"F{i:04d}." + ("exe" if i < f_exe else "doc"))

    n_mail = int(round(row["mail_n"]))
    if n_mail > 0:
        sizes = _split(round(row["mail_bytes"]), n_mail)
        attach = _split(round(row["mail_attach"]), n_mail)
        ext = _split(round(row["mail_ext"]), n_mail)
        m_off = int(round(row["mail_off"]))
        for i in range(n_mail):
            to = ";".join(["colleague@dtaa.com"] + [f"outside{j}@gmail.com" for j in range(ext[i])])
            add("email", 19 if i < m_off else 10, i, pc="PC-0", to=to, cc="", bcc="", size=sizes[i],
                attachments=attach[i])

    job, cloud, w_off = int(round(row["web_job"])), int(round(row["web_cloud"])), int(round(row["web_off"]))
    special = job + cloud
    for i in range(job):
        add("http", 21 if i < w_off else 12, i, pc="PC-0", url="http://www.monster.com/jobs")
    for i in range(cloud):
        add("http", 21 if job + i < w_off else 12, i, pc="PC-0", url="http://www.dropbox.com/files")
    for i in range(max(w_off - special, 0)):
        add("http", 21, i, pc="PC-0", url="http://www.news.com/story")
    return out


def events_from_features(df: pd.DataFrame, users=None, start=None, end=None) -> list[dict]:
    """df has columns user, day and the feature columns. Returns events sorted by time."""
    f = df.reset_index() if "user" not in df.columns else df
    if users is not None:
        f = f[f["user"].isin(set(users))]
    if start is not None:
        f = f[f["day"] >= pd.Timestamp(start)]
    if end is not None:
        f = f[f["day"] < pd.Timestamp(end)]
    events: list[dict] = []
    cols = ["user", "day"] + _COLS
    for rec in f[cols].to_dict("records"):
        events.extend(events_for_row(rec["user"], rec["day"], rec))
    events.sort(key=lambda e: e["timestamp"])
    return events
