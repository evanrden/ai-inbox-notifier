"""Turning an email into clean text for the AI."""

from datetime import datetime

from email_monitor import EmailInfo


def info(text="", html=""):
    return EmailInfo(uid="1", message_id="", subject="S", sender="a@x.com", sender_name="",
                     date=datetime(2026, 12, 6), body_text=text, body_html=html, has_attachments=False)


def test_plain_text_is_preferred_and_tidied():
    e = info(text="Hello\n\n\n\n\nWorld   again\n-----\n", html="<p>ignored</p>")
    assert e.clean_body == "Hello\n\nWorld again"


def test_html_is_turned_into_text_without_scripts_or_styles():
    html = ("<html><head><style>p{color:red}</style></head><body>"
            "<script>alert(1)</script><p>Hi Ann,</p><p>Your invoice is ready.</p></body></html>")
    assert info(html=html).clean_body == "Hi Ann,\nYour invoice is ready."


def test_an_empty_email_has_an_empty_body():
    assert info().clean_body == ""
    assert info(text="   ").clean_body == ""


def test_the_body_is_truncated_for_the_ai():
    assert info(text="x" * 20).get_truncated_body(max_length=5) == "xxxxx..."
    assert info(text="short").get_truncated_body(max_length=5) == "short"
