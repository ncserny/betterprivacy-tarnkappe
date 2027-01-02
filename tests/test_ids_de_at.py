"""German and Austrian identifiers with a check digit, vehicle identification numbers and IPv6 addresses.

All numbers are published example or test numbers.
"""
from tarnkappe import Detector

det = Detector()


def types(text):
    return {(e["type"], e["text"]) for e in det.detect(text)}


def kinds(text):
    return {e["type"] for e in det.detect(text)}


def test_german_pension_insurance_number():
    for number in ["15070649C103", "15 070649 C 103", "15 070649 C 10 3"]:
        assert ("NATIONAL_ID", number) in types(f"Rentenversicherungsnummer: {number}"), number
    assert "NATIONAL_ID" not in kinds("Rentenversicherungsnummer: 15070649C104")       # wrong check digit
    assert "NATIONAL_ID" not in kinds("Rentenversicherungsnummer: 15071349C103")       # month 13


def test_austrian_social_insurance_number():
    assert ("NATIONAL_ID", "1237 010180") in types("Versichert unter 1237 010180 bei der ÖGK.")
    assert ("NATIONAL_ID", "1237010180") in types("SVNR: 1237010180")
    assert "NATIONAL_ID" not in kinds("Bestellung 1237010180 wurde versandt")           # plain digits, no keyword
    assert "NATIONAL_ID" not in kinds("SVNR: 1238 010180")                              # wrong check digit


def test_german_tax_id():
    assert ("TAX_ID", "86 095 742 719") in types("Bitte überweisen Sie für 86 095 742 719 den Betrag.")
    assert ("TAX_ID", "65929970489") in types("Steuer-ID: 65929970489")
    assert ("TAX_ID", "57549285017") in types("Steuerliche Identifikationsnummer 57549285017")
    assert "TAX_ID" not in kinds("Bestellung 65929970489 wurde versandt")               # plain digits, no keyword
    assert "TAX_ID" not in kinds("Steuer-ID: 65929970488")                              # wrong check digit
    assert "TAX_ID" not in kinds("Steuer-ID: 11223344556")                              # several digits repeated


def test_vat_numbers():
    for number in ["DE136695976", "DE 136 695 976", "ATU13585627"]:
        assert ("TAX_ID", number) in types(f"USt-IdNr. {number}"), number
    assert "TAX_ID" not in kinds("USt-IdNr. DE136695977")
    assert "TAX_ID" not in kinds("UID ATU13585628")
    assert ("IBAN", "DE89 3704 0044 0532 0130 00") in types("IBAN DE89 3704 0044 0532 0130 00")


def test_identifier_label_is_not_a_name():
    for text in ["Steuer-ID: 65929970489", "Steuer-ID 65929970489", "Steuer-IdNr. 65929970489", "Steuer-ID",
                 "Patienten-ID: 88123", "SV-Nr: 1237010180"]:
        assert kinds(text) <= {"TAX_ID", "NATIONAL_ID", "CUSTOMER_ID"}, (text, types(text))
    assert ("LAST_NAME", "Steuer") in types("Herr Steuer hat die Steuer-ID 65929970489.")
    assert ("LAST_NAME", "Müller-Lüdenscheidt") in types("Müller-Lüdenscheidt rief an.")


def test_vehicle_identification_number():
    for number in ["WVWZZZ1JZ3W386752", "1HGCM82633A004352"]:
        assert ("VEHICLE_ID", number) in types(f"Fahrgestellnummer {number}, Erstzulassung 2019"), number
    assert "VEHICLE_ID" not in kinds("Sendung 12345678901234567 ist unterwegs")         # digits only
    assert "VEHICLE_ID" not in kinds("Teil WVWZZZ1JZ3W38675X")                          # does not end in four digits
    assert "VEHICLE_ID" not in kinds("Code WVWZZZ1JO3W386752")                          # a VIN has no letter O


def test_ipv6():
    for ip in ["2001:0db8:85a3:0000:0000:8a2e:0370:7334", "2001:db8::8a2e:370:7334", "fe80::1"]:
        assert ("IP_ADDRESS", ip) in types(f"Login from {ip} at 12:30:45."), ip
    for text in ["Treffen um 12:30:45 Uhr", "MAC 00:1A:2B:3C:4D:5E", "std::vector and dead::beef"]:
        assert "IP_ADDRESS" not in kinds(text), text
    assert ("IP_ADDRESS", "192.168.0.12") in types("Server 192.168.0.12")
