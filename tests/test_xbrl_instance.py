from scanner.sources.xbrl_instance import parse_instance

HEAD = ('<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" '
        'xmlns:xbrldi="http://xbrl.org/2006/xbrldi" xmlns:us-gaap="http://fasb.org/us-gaap/2024" '
        'xmlns:dei="http://xbrl.sec.gov/dei/2024" xmlns:iso4217="http://www.xbrl.org/2003/iso4217">'
        '<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>')


def ctx(cid, member=None):
    seg = (f'<xbrli:segment><xbrldi:explicitMember dimension="dei:LegalEntityAxis">{member}'
           '</xbrldi:explicitMember></xbrli:segment>') if member else ""
    return (f'<xbrli:context id="{cid}"><xbrli:entity><xbrli:identifier scheme="x">1</xbrli:identifier>'
            f'{seg}</xbrli:entity><xbrli:period><xbrli:startDate>2026-07-01</xbrli:startDate>'
            '<xbrli:endDate>2026-09-30</xbrli:endDate></xbrli:period></xbrli:context>')


def rev(cid, val):
    return f'<us-gaap:Revenues contextRef="{cid}" unitRef="usd" decimals="-3">{val}</us-gaap:Revenues>'


def test_undimensioned_company_beats_a_lone_other_member():
    # BXP: own numbers undimensioned; the partnership is a co-registrant;
    # "unconsolidated joint ventures" is the one other member -> not the company
    xml = (HEAD + ctx("c1") + ctx("c2", "x:PartnershipMember") + ctx("c3", "x:JointVenturesMember")
           + '<dei:EntityCentralIndexKey contextRef="c2">0000000002</dei:EntityCentralIndexKey>'
           + rev("c1", 911) + rev("c2", 911) + rev("c3", 105) + "</xbrli:xbrl>")
    d = parse_instance(xml, 1, "a", "10-Q", "2026-11-06")
    assert d.loc[d["concept"] == "Revenues", "val"].tolist() == [911]


def test_member_only_registrant_still_read():
    # Tanger: the registrant's numbers carry its own member, cover data untagged
    xml = (HEAD + ctx("c1") + ctx("c2", "x:PartnershipMember") + ctx("c3", "x:TangerIncMember")
           + '<dei:EntityCentralIndexKey contextRef="c2">0000000002</dei:EntityCentralIndexKey>'
           + rev("c2", 500) + rev("c3", 500) + "</xbrli:xbrl>")
    d = parse_instance(xml, 1, "a", "10-Q", "2026-11-06")
    assert d.loc[d["concept"] == "Revenues", "val"].tolist() == [500]


def test_own_prefix_member_fills_gaps_only():
    # Cinemark: cover undimensioned, balance sheet only with cnk:CnkMember;
    # the member fills what the plain contexts lack, never replaces them
    assets = '<us-gaap:Assets contextRef="c2" unitRef="usd" decimals="-3">4500</us-gaap:Assets>'
    xml = (HEAD + ctx("c1") + ctx("c2", "cnk:CnkMember") + ctx("c3", "cnk:CinemarkUsaMember")
           + '<dei:EntityCentralIndexKey contextRef="c1">0000000001</dei:EntityCentralIndexKey>'
           + rev("c1", 800) + rev("c2", 790) + assets + rev("c3", 700) + "</xbrli:xbrl>")
    d = parse_instance(xml, 1, "a", "10-Q", "2026-11-06")
    assert d.loc[d["concept"] == "Revenues", "val"].tolist() == [800]
    assert d.loc[d["concept"] == "Assets", "val"].tolist() == [4500]
