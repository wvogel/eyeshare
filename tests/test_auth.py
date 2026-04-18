from types import SimpleNamespace

from app.helpers import get_email, is_admin


def make_request(headers: dict):
    return SimpleNamespace(headers={k.lower(): v for k, v in headers.items()})


def test_get_email_prefers_x_forwarded_email():
    req = make_request({"x-forwarded-email": "a@b.de", "x-forwarded-user": "x"})
    assert get_email(req) == "a@b.de"


def test_get_email_falls_back_to_user_when_email_missing():
    req = make_request({"x-forwarded-user": "wolf"})
    assert get_email(req) == "wolf"


def test_get_email_empty_when_no_headers():
    assert get_email(make_request({})) == ""


def test_is_admin_true_when_group_matches():
    req = make_request({"x-forwarded-groups": "user-grp,admin-grp"})
    assert is_admin(req) is True


def test_is_admin_false_when_group_missing():
    req = make_request({"x-forwarded-groups": "user-grp,other-grp"})
    assert is_admin(req) is False


def test_is_admin_false_when_no_groups_header():
    assert is_admin(make_request({})) is False


def test_is_admin_handles_pipe_separator():
    req = make_request({"x-forwarded-groups": "user-grp|admin-grp"})
    assert is_admin(req) is True


def test_is_admin_handles_space_separator():
    req = make_request({"x-forwarded-groups": "user-grp admin-grp"})
    assert is_admin(req) is True
