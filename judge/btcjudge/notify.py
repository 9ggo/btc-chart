# -*- coding: utf-8 -*-
"""네이버 메일로 보내기 (환경변수 NAVER_USER, NAVER_PASS, MAIL_TO)"""
import os
import smtplib
import ssl
from email.mime.text import MIMEText
from email.header import Header


def configured():
    return bool(os.environ.get("NAVER_USER") and os.environ.get("NAVER_PASS"))


def send_mail(subject, body):
    user = os.environ.get("NAVER_USER", "")
    pw = os.environ.get("NAVER_PASS", "")
    to = os.environ.get("MAIL_TO") or (user + "@naver.com" if user and "@" not in user else user)
    if not (user and pw):
        raise RuntimeError("NAVER_USER / NAVER_PASS 환경변수가 없어요")
    sender = user if "@" in user else user + "@naver.com"
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = sender
    msg["To"] = to
    with smtplib.SMTP_SSL("smtp.naver.com", 465, context=ssl.create_default_context(), timeout=30) as s:
        s.login(user.split("@")[0], pw)
        s.sendmail(sender, [to], msg.as_string())


def make_notifier(print_too=True, send=True):
    """send=False거나 메일 설정이 없으면 화면(기록 파일)에만 출력"""
    def notify(subject, body):
        if print_too:
            print("\n" + "=" * 60 + "\n" + body + "\n" + "=" * 60, flush=True)
        if send and configured():
            try:
                send_mail(subject, body)
                print("[메일 보냄]", subject, flush=True)
            except Exception as e:  # noqa
                print("[메일 실패]", e, flush=True)
    return notify
