from scanner import events as E


def test_kind_order_and_abbreviations():
    assert E._kind("1.01,2.03,9.01") == "deal"
    assert E._kind("2.01,1.01") == "acquisition"
    assert E._kind("8.01,9.01") == "other_event"
    assert E._kind("9.01") == "other"          # exhibits only: no event
    assert E._kind("5.07") == "other"          # votes: no event
    assert E._expand("Madrigal Pharms Inc.") == "MADRIGAL PHARMACEUTICALS INC"
