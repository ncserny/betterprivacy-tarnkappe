"""Birth dates, identity documents, licence plates, customer numbers, credentials, more tax numbers.

All numbers are invented or published examples.
"""
from tarnkappe import Detector

det = Detector()


def types(text):
    return {(e["type"], e["text"]) for e in det.detect(text)}


def kinds(text):
    return {e["type"] for e in det.detect(text)}


def test_birth_date_needs_its_keyword():
    for text, date in [("Max Mustermann, geb. 12.03.1985 in Köln", "12.03.1985"),
                       ("Geburtsdatum: 3. März 1985", "3. März 1985"),
                       ("born on March 12, 1985", "March 12, 1985"),
                       ("DOB: 1985-03-12", "1985-03-12"),
                       ("née le 3 mars 1990 à Lyon", "3 mars 1990"),
                       ("Fecha de nacimiento: 12 de marzo de 1985", "12 de marzo de 1985"),
                       ("Erika Muster (* 25. Februar 1951 in Wien)", "25. Februar 1951")]:
        assert ("DATE_OF_BIRTH", date) in types(text), text
    assert "DATE_OF_BIRTH" not in kinds("Das Meeting ist am 12.03.2025.")
    assert "DATE_OF_BIRTH" not in kinds("Rechnung vom 3. März 2024")


def test_a_date_is_not_a_phone_number():
    assert kinds("* 01.02.1950 † 03.04.2020") == {"DATE_OF_BIRTH"}
    assert "PHONE" not in kinds("Eingetragen am 09-10-2001")


def test_identity_documents():
    assert ("NATIONAL_ID", "L01X00T471") in types("Mein Ausweis L01X00T471 ist abgelaufen")      # check digit holds
    assert ("NATIONAL_ID", "C01X00T478") in types("Reisepass Nr. C01X00T478")
    assert "NATIONAL_ID" not in kinds("Die Seriennummer L01X00T472 steht hinten")                # wrong check digit
    assert ("NATIONAL_ID", "533401372") in types("passport number 533401372")
    assert ("NATIONAL_ID", "B072RRE2I55") in types("Führerschein-Nr.: B072RRE2I55")
    assert "NATIONAL_ID" not in kinds("Reisepass beantragen und abholen")


def test_licence_plates():
    for text, plate in [("Der Wagen B-MW 507 parkt im Hof", "B-MW 507"), ("HH-XY 12E", "HH-XY 12E"),
                        ("Kennzeichen: M AB 1234", "M AB 1234"), ("plaque AB-123-CD", "AB-123-CD"),
                        ("matrícula 1234 BCD", "1234 BCD"), ("registration AB12 CDE", "AB12 CDE"),
                        ("Kennzeichen W-12345 A", "W-12345 A")]:
        assert ("LICENSE_PLATE", plate) in types(text), text
    for text in ["DIN-EN 1090 gilt weiterhin", "das MPI-MF 1965 eine Kollegialleitung", "Format A-B 12"]:
        assert "LICENSE_PLATE" not in kinds(text), text


def test_customer_numbers_need_their_keyword():
    for text, number in [("Kundennummer: 4711-2234", "4711-2234"), ("Ihre Kd.-Nr. 889123", "889123"),
                         ("customer number is A-99812", "A-99812"), ("numéro client 55231", "55231"),
                         ("Vertragsnummer VN/2024/8891", "VN/2024/8891"), ("número de cliente: 77120", "77120")]:
        assert ("CUSTOMER_ID", number) in types(text), text
    assert "CUSTOMER_ID" not in kinds("Ihre Kundennummer finden Sie oben rechts")
    assert "CUSTOMER_ID" not in kinds("Bestellung 889123 wurde versandt")


def test_credentials():
    for text, secret in [("Passwort: Sommer2024!", "Sommer2024!"), ("password is hunter2", "hunter2"),
                         ("PIN: 4821", "4821"), ("Benutzername: mmuster85", "mmuster85"),
                         ("mot de passe : Soleil#44", "Soleil#44"),
                         ("api_key=sk-abc123def456ghi789jkl012", "sk-abc123def456ghi789jkl012"),
                         ("export AWS_KEY AKIAIOSFODNN7EXAMPLE", "AKIAIOSFODNN7EXAMPLE"),
                         ("Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.abcDEF123456",
                          "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.abcDEF123456")]:
        assert ("CREDENTIAL", secret) in types(text), text
    for text in ["Passwort vergessen?", "Das Passwort ist falsch", "Password: ********", "my pin is broken",
                 "The token is simple", "Login: Max Mustermann"]:
        assert "CREDENTIAL" not in kinds(text), text


def test_french_and_swiss_vat_and_german_tax_number():
    assert ("TAX_ID", "FR 40 303 265 045") in types("TVA : FR 40 303 265 045")
    assert "TAX_ID" not in kinds("TVA : FR 41 303 265 045")                                      # wrong key
    assert ("TAX_ID", "CHE-116.281.710") in types("IDE : CHE-116.281.710 TVA")
    assert "TAX_ID" not in kinds("IDE : CHE-116.281.711")
    assert ("TAX_ID", "21/815/08150") in types("Steuernummer: 21/815/08150")
    assert "PHONE" not in kinds("N° TVA FR08994659274")


def test_field_labels_are_not_names():
    for text in ["TVA", "CIF", "SIREN", "RGPD"]:
        assert det.detect(f"{text} : voir ci-dessous") == [] or all(e["text"] != text for e in det.detect(f"{text} : voir ci-dessous"))
    assert ("LAST_NAME", "de Gaulle") in types("Charles de Gaulle a parlé hier.")
