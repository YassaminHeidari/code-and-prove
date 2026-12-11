import pytest
from day3_request import build_request, send, merge_problems

def test_request_has_no_system_has_no_tools():
    request = build_request("haiku", "hi")
    assert "system" not in request
    assert "tools" not in request

def test_request_has_system_be_brief():
    request = build_request("haiku", "hi", system="Be brief.")
    assert request["system"] == "Be brief."

def test_build_request_raises_typeerror():
    with pytest.raises(TypeError):
        build_request("haiku", "hi", 500)
def fake_create(**kwargs):
    return kwargs

def test_send_passes_each_key_as_a_keyword():
    assert send(fake_create, {"model": "haiku", "max_tokens": 5}) == {"model": "haiku", "max_tokens": 5}

def test_merge_problems():
    assert merge_problems(["a"], [], ["b", "c"]) == ["a", "b", "c"]
    assert merge_problems() == []	
