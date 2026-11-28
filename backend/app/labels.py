"""Human-readable names for the 32 model features (used in explanations)."""
FEATURE_LABELS = {
    "logon_n": "Logons today", "logon_off": "Off-hours logons", "pcs_used": "Different PCs used",
    "first_hour": "First logon hour", "last_hour": "Last logon hour",
    "usb_n": "USB connections today", "usb_off": "Off-hours USB connections",
    "file_n": "Files accessed/copied", "file_off": "Off-hours file activity", "file_exe": "Executable (.exe) files",
    "mail_n": "Emails sent", "mail_bytes": "Email volume (bytes)", "mail_attach": "Email attachments",
    "mail_ext": "Emails to external addresses", "mail_off": "Off-hours emails",
    "is_weekend": "Weekend activity", "usb_days_30": "USB-use days in last 30 days",
    "usb_first_time": "First-ever USB use",
    "logon_n_s14": "Logons vs own 14-day normal", "logon_off_s14": "Off-hours logons vs own normal",
    "usb_n_s14": "USB use vs own normal", "file_n_s14": "File activity vs own normal",
    "mail_n_s14": "Email count vs own normal", "mail_ext_s14": "External email vs own normal",
    "mail_attach_s14": "Attachments vs own normal", "mail_bytes_s14": "Email volume vs own normal",
    "web_off": "Off-hours web activity", "web_job": "Job-site visits", "web_cloud": "File-sharing site visits",
    "web_off_s14": "Off-hours web vs own normal", "web_job_s14": "Job-site visits vs own normal",
    "web_cloud_s14": "File-sharing visits vs own normal",
}


def label(feature: str) -> str:
    return FEATURE_LABELS.get(feature, feature)
