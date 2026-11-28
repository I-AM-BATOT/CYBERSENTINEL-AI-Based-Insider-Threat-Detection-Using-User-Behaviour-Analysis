"""Raw CERT-style logs -> the 32 model features.

This mirrors the notebook (Cell 5 base features, Cell 20 web summary, Cell 27 safe rolling
features, usb_days_30 / usb_first_time). It has been checked for shape and logic on synthetic
logs; it has NOT been compared row-by-row with features_v4.csv from Colab.

Rolling features look at each user's previous 14 active days, so uploads with only a few days
per user will produce mostly zero rolling features (same behaviour as the notebook).
"""
import numpy as np
import pandas as pd

JOB_RE = "monster|linkedin|indeed|careerbuilder|simplyhired|hotjobs|jobhuntersbible|craigslist"
CLOUD_RE = "wikileaks|dropbox|mediafire|4shared|megaupload|rapidshare|sendspace|box\\.com|drive\\.google"

SAFE_BASE = ["logon_n", "logon_off", "usb_n", "file_n", "mail_n", "mail_ext", "mail_attach",
             "mail_bytes", "web_off", "web_job", "web_cloud"]

REQUIRED_COLUMNS = {
    "logon": ["date", "user", "pc", "activity"],
    "device": ["date", "user", "activity"],
    "file": ["date", "user", "filename"],
    "email": ["date", "user", "to", "cc", "bcc", "size", "attachments"],
    "http": ["date", "user", "url"],
}


class PipelineError(ValueError):
    pass


def _check(name: str, df: pd.DataFrame) -> None:
    missing = [c for c in REQUIRED_COLUMNS[name] if c not in df.columns]
    if missing:
        raise PipelineError(f"{name} file is missing columns: {', '.join(missing)}")


def _prep(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date", "user"])
    df["day"] = df["date"].dt.normalize()
    df["hour"] = df["date"].dt.hour
    df["off"] = ((df["hour"] < 7) | (df["hour"] >= 18)).astype(int)
    return df


def _daily_web(http: pd.DataFrame) -> pd.DataFrame:
    h = _prep(http)
    dom = h["url"].astype(str).str.extract(r"https?://(?:www\.)?([^/]+)", expand=False).fillna("").str.lower()
    out = pd.DataFrame({
        "user": h["user"].values, "day": h["day"].values, "web_off": h["off"].values,
        "web_job": dom.str.contains(JOB_RE).astype(int).values,
        "web_cloud": dom.str.contains(CLOUD_RE).astype(int).values,
    })
    return out.groupby(["user", "day"], as_index=False).sum()


def build_features(logon: pd.DataFrame, device: pd.DataFrame | None = None, file: pd.DataFrame | None = None,
                   email: pd.DataFrame | None = None, http: pd.DataFrame | None = None) -> pd.DataFrame:
    """Return one row per user per active day with all 32 model features (plus user, day)."""
    _check("logon", logon)
    lo = _prep(logon)
    lo = lo[lo["activity"] == "Logon"]
    frames = [lo.groupby(["user", "day"]).agg(
        logon_n=("hour", "size"), logon_off=("off", "sum"), pcs_used=("pc", "nunique"),
        first_hour=("hour", "min"), last_hour=("hour", "max"))]

    if device is not None and len(device):
        _check("device", device)
        d = _prep(device)
        d = d[d["activity"] == "Connect"]
        frames.append(d.groupby(["user", "day"]).agg(usb_n=("hour", "size"), usb_off=("off", "sum")))
    if file is not None and len(file):
        _check("file", file)
        f = _prep(file)
        f["is_exe"] = f["filename"].astype(str).str.lower().str.endswith(".exe").astype(int)
        frames.append(f.groupby(["user", "day"]).agg(
            file_n=("hour", "size"), file_off=("off", "sum"), file_exe=("is_exe", "sum")))
    if email is not None and len(email):
        _check("email", email)
        e = _prep(email)
        e["attachments"] = pd.to_numeric(e["attachments"], errors="coerce").fillna(0)
        e["size"] = pd.to_numeric(e["size"], errors="coerce").fillna(0)
        allr = e["to"].fillna("").astype(str) + ";" + e["cc"].fillna("").astype(str) + ";" + e["bcc"].fillna("").astype(str)
        e["n_ext"] = allr.str.count("@") - allr.str.count("@dtaa.com")
        frames.append(e.groupby(["user", "day"]).agg(
            mail_n=("hour", "size"), mail_bytes=("size", "sum"), mail_attach=("attachments", "sum"),
            mail_ext=("n_ext", "sum"), mail_off=("off", "sum")))

    feat = frames[0].join(frames[1:], how="outer").reset_index()
    for c in ["usb_n", "usb_off", "file_n", "file_off", "file_exe", "mail_n", "mail_bytes",
              "mail_attach", "mail_ext", "mail_off"]:
        if c not in feat:
            feat[c] = 0
    web_cols = ["web_off", "web_job", "web_cloud"]
    if http is not None and len(http):
        _check("http", http)
        feat = feat.merge(_daily_web(http), on=["user", "day"], how="outer")
    else:
        for c in web_cols:
            feat[c] = 0
    feat = feat.fillna(0)
    feat["is_weekend"] = (feat["day"].dt.dayofweek >= 5).astype(int)
    feat = feat.sort_values(["user", "day"]).reset_index(drop=True)

    used = (feat["usb_n"] > 0).astype(int)
    prior_days = used.groupby(feat["user"]).transform(lambda s: s.shift(1, fill_value=0).cumsum())
    feat["usb_first_time"] = ((feat["usb_n"] > 0) & (prior_days == 0)).astype(int)
    feat["usb_days_30"] = used.groupby(feat["user"]).transform(
        lambda s: s.shift(1).rolling(30, min_periods=1).sum()).fillna(0)

    for c in SAFE_BASE:
        g = feat.groupby("user")[c]
        mu = g.transform(lambda s: s.shift(1).rolling(14, min_periods=5).mean())
        sd = g.transform(lambda s: s.shift(1).rolling(14, min_periods=5).std())
        feat[c + "_s14"] = ((feat[c] - mu) / np.maximum(sd.fillna(0), 1.0)).clip(-10, 10).fillna(0)
    return feat


# Column order of the final model (final_features_v4.json from the notebook).
FINAL_FEATURES = [
    "logon_n", "logon_off", "pcs_used", "first_hour", "last_hour", "usb_n", "usb_off", "file_n", "file_off",
    "file_exe", "mail_n", "mail_bytes", "mail_attach", "mail_ext", "mail_off", "is_weekend", "usb_days_30",
    "usb_first_time", "logon_n_s14", "logon_off_s14", "usb_n_s14", "file_n_s14", "mail_n_s14", "mail_ext_s14",
    "mail_attach_s14", "mail_bytes_s14", "web_off", "web_job", "web_cloud", "web_off_s14", "web_job_s14",
    "web_cloud_s14",
]
