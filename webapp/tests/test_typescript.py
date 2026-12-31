from app.typescript import FILE, written


def test_the_types_of_the_frontend_are_those_of_the_routes():
    assert FILE.read_text(encoding="utf-8") == written(), "Run bin/types."
