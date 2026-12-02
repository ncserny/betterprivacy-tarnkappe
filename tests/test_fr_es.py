"""French and Spanish: the pattern and rule layer, and the training-data generator.

The tagger itself is still trained on English and German only, so these tests cover only what rules decide:
legal forms, phone numbers, postcodes, titles, the first/last name split and company cue phrases.
"""
from tarnkappe import Detector, data
from tarnkappe.scan import context_company_spans, legal_form_spans

det = Detector()


def types(text, **kw):
    return {(e["type"], e["text"]) for e in det.detect(text, **kw)}


def split(name):
    return [(e["type"], name[e["start"]:e["end"]]) for e in det._split_person(name, {"start": 0, "end": len(name), "score": 1.0})]


def legal(text):
    return [e["text"] for e in legal_form_spans(text)]


def context(text):
    return [e["text"] for e in context_company_spans(text, [])]


# ---- companies with a legal form ------------------------------------------------------------

def test_french_legal_forms_with_accented_names():
    assert legal("Je suis Camille de la société Lumière Éditions SARL à Lyon.") == ["Lumière Éditions SARL"]
    assert legal("Cabinet Martin & Associés SELARL, Transports Girard EURL, Nordwind SASU.") == \
        ["Cabinet Martin & Associés SELARL", "Transports Girard EURL", "Nordwind SASU"]
    assert legal("Joly Sàrl, Genève") == ["Joly Sàrl"]


def test_spanish_legal_forms():
    assert legal("Firmó con Hermanos Ortega S.Coop. y con Pérez y Cía. ayer.") == ["Hermanos Ortega S.Coop.", "Pérez y Cía."]
    assert legal("Construcciones Ruiz S.L.U., Madrid") == ["Construcciones Ruiz S.L.U."]


def test_lower_case_article_is_dropped_but_a_capitalised_one_is_part_of_the_name():
    assert legal("Je travaille chez la société Nordvent SAS depuis 2019.") == ["Nordvent SAS"]
    assert legal("La Poste SA et El Corte Inglés S.A. ont signé.") == ["La Poste SA", "El Corte Inglés S.A."]
    assert legal("Y Combinator Inc invests.") == ["Y Combinator Inc"]


# ---- phone numbers and postcodes ------------------------------------------------------------

def test_french_and_spanish_national_phone_numbers():
    assert ("PHONE", "06 12 34 56 78") in types("Appelez-moi au 06 12 34 56 78 demain.")
    assert ("PHONE", "01.42.68.53.00") in types("Standard : 01.42.68.53.00")
    assert ("PHONE", "612 345 678") in types("Llámame al 612 345 678 cuando puedas.")
    assert ("PHONE", "+34 912 345 678") in types("Oficina: +34 912 345 678")


def test_postcode_keywords():
    assert ("ZIP", "28014") in types("C.P. 28014")
    assert ("ZIP", "08001") in types("Código postal: 08001")
    assert ("ZIP", "69003") in types("Code postal : 69003")


# ---- persons --------------------------------------------------------------------------------

def test_spanish_double_surname_and_compound_first_names():
    assert split("María José García López") == [("FIRST_NAME", "María José"), ("LAST_NAME", "García López")]
    assert split("Jean-Pierre Dupont") == [("FIRST_NAME", "Jean-Pierre"), ("LAST_NAME", "Dupont")]
    assert split("Pedro de la Fuente") == [("FIRST_NAME", "Pedro"), ("LAST_NAME", "de la Fuente")]
    assert split("don Pedro Sánchez Pérez") == [("FIRST_NAME", "Pedro"), ("LAST_NAME", "Sánchez Pérez")]


def test_titles_are_not_first_names():
    assert split("Madame Dubois") == [("LAST_NAME", "Dubois")]
    assert split("Sr. Fernández") == [("LAST_NAME", "Fernández")]


def test_english_and_german_names_split_as_before():
    assert split("Laura Becker") == [("FIRST_NAME", "Laura"), ("LAST_NAME", "Becker")]
    assert split("John F. Kennedy") == [("FIRST_NAME", "John F."), ("LAST_NAME", "Kennedy")]
    assert split("Anna Maria Schmidt") == [("FIRST_NAME", "Anna Maria"), ("LAST_NAME", "Schmidt")]
    assert split("Ludwig van Beethoven") == [("FIRST_NAME", "Ludwig"), ("LAST_NAME", "van Beethoven")]
    assert split("Don Johnson") == [("FIRST_NAME", "Don"), ("LAST_NAME", "Johnson")]   # "Don" is a name, "don" a title


# ---- company cue phrases --------------------------------------------------------------------

def test_french_and_spanish_employer_phrases():
    assert context("Elle travaille chez Nordvent depuis 2019.") == ["Nordvent"]
    assert context("Il a rejoint Kerlann en mars.") == ["Kerlann"]
    assert context("Trabaja en Ventolera desde 2020.") == ["Ventolera"]
    assert context("Fundadora de Lumbre.") == ["Lumbre"]
    assert context("Se incorporó a Biscaya Labs en 2021.") == ["Biscaya Labs"]


def test_english_articles_stay_part_of_company_names():
    assert context("He worked at La Trobe University and joined Le Monde.") == ["La Trobe University", "Le Monde"]


def test_street_first_is_not_a_company():
    from tarnkappe.detect import not_a_company
    for street in ["rue de la Paix", "12 rue de la Paix", "Calle Mayor 5", "C/ Alcalá 45", "Avenue des Champs-Élysées"]:
        assert not_a_company(street, {"start": 0, "end": len(street)}), street
    assert not not_a_company("Avenue Capital", {"start": 0, "end": 14})


def test_ambiguous_institutions_need_company_context():
    # "Podemos" is masked as a party next to another one (alone or as part of "PSOE y Podemos")
    assert any(t == "ORGANIZATION" and "Podemos" in v
               for t, v in types("Según El País, el PSOE y Podemos negocian.", profile="pages"))
    assert not any(t == "ORGANIZATION" for t, _ in types("Podemos hablar mañana.", profile="pages"))


# ---- generator ------------------------------------------------------------------------------

def test_generator_french_spanish_spans_are_aligned():
    seen = set()
    for split_ in ("train", "test"):
        for text, spans in data.make(split_, 1500, seed=4, fine=True, langs=data.ALL_LANGS):
            for a, b, lab in spans:
                v = text[a:b]
                assert v and v == v.strip(), (v, lab, text)
                seen.add(lab)
    assert seen == set(data.LABELS)


def test_generator_default_is_english_and_german_only():
    g = data.Generator("train", seed=1)
    assert g.langs == ["en", "de"] and set(g.templates) == {"en", "de"}


def test_generator_case_changes_keep_labels_aligned():
    # "ß".upper() == "SS" and "İ".lower() == "i̇" change the length; such texts are left in their original case
    for text, spans in data.make("train", 4000, seed=11, fine=True):
        for a, b, _ in spans:
            assert text[a:b] == text[a:b].strip() and text[a:b]


# ---- Belgium and Switzerland ----------------------------------------------------------------

def test_belgian_legal_forms():
    assert legal("Transports Lambert SRL, Les Amis du Parc ASBL et Dupont & Fils SPRL.") == \
        ["Transports Lambert SRL", "Les Amis du Parc ASBL", "Dupont & Fils SPRL"]


def test_prefixed_postcodes_win_over_the_taggers_pieces():
    assert ("ZIP", "CH-1204") in types("CH-1204 Genève")
    assert ("ZIP", "B-4000") in types("B-4000 Liège")


def test_belgian_phone_list_is_not_merged():
    got = types("Tél. +32 2 512 34 56 – 0470 12 34 56 – 02/512.34.56")
    assert {("PHONE", "+32 2 512 34 56"), ("PHONE", "0470 12 34 56"), ("PHONE", "02/512.34.56")} <= got


# ---- national identity numbers (published example numbers) ---------------------------------

def test_national_ids_with_valid_checks():
    for number in ["12345678Z", "X1234567L", "1 84 12 76 451 089 46", "85.07.30-033.28", "756.1234.5678.97"]:
        assert ("NATIONAL_ID", number) in types(f"Identifiant : {number}"), number


def test_national_ids_with_wrong_checks_are_ignored():
    for number in ["12345678A", "756.1234.5678.98", "85.07.30-033.29"]:
        assert not any(t == "NATIONAL_ID" for t, _ in types(f"Identifiant : {number}")), number


def test_belgian_number_as_plain_digits_needs_a_keyword():
    assert ("NATIONAL_ID", "85073003328") in types("Numéro de registre national : 85073003328")
    assert not any(t == "NATIONAL_ID" for t, _ in types("Commande 85073003328 expédiée"))


def test_generator_covers_belgium_and_switzerland():
    g = data.Generator("train", seed=3, langs=("fr",))
    be = next(f for f in g.fakers["fr"] if isinstance(f, data.BelgianFaker))
    streets = [be.street_address() for _ in range(50)]
    assert all(s.split()[0] in data.BelgianFaker.STREET_TYPES for s in streets)
    assert all(be.postcode().isdigit() and len(be.postcode()) == 4 for _ in range(20))
    assert any(getattr(f, "locales", None) == ["fr_CH"] for f in g.fakers["fr"])


# ---- findings from real pages ---------------------------------------------------------------

def test_company_registration_numbers_are_not_phones():
    # SIREN 732 829 320 passes the Luhn check; Belgian company number 0403.170.701 passes mod 97
    got = types("Nordvent SAS, RCS Lyon 732 829 320. Tél. 04 72 00 00 00")
    assert ("PHONE", "04 72 00 00 00") in got and not any(t == "PHONE" and "829" in x for t, x in got)
    assert not any(t == "PHONE" and "403" in x for t, x in types("N° d'entreprise : BE 0403.170.701 – Tél. 02 512 34 56"))
    assert ("PHONE", "02 512 34 56") in types("N° d'entreprise : BE 0403.170.701 – Tél. 02 512 34 56")


def test_phone_that_happens_to_pass_a_company_check_is_still_a_phone():
    assert ("PHONE", "0403 170 701") in types("Call 0403 170 701 now")
    assert ("PHONE", "732 829 320") in types("Tel. 732 829 320")


def test_spanish_postcode_forms():
    assert ("ZIP", "31.500") in types("C/ Mayor 4, 31.500 Tudela (Navarra)")
    assert not any(t == "ZIP" for t, _ in types("Tiene 12.500 habitantes."))
    assert ("ZIP", "28041") in types("Avda. de la Paz 3 (28041) Madrid")


def test_surname_first_in_capitals():
    assert split("DUPONT Marie") == [("LAST_NAME", "DUPONT"), ("FIRST_NAME", "Marie")]
    assert split("DE LA FUENTE Ana") == [("LAST_NAME", "DE LA FUENTE"), ("FIRST_NAME", "Ana")]
    assert split("Jean DUPONT") == [("FIRST_NAME", "Jean"), ("LAST_NAME", "DUPONT")]
    assert split("LAURA BECKER") == [("FIRST_NAME", "LAURA"), ("LAST_NAME", "BECKER")]
    assert split("HQ Austin") == [("FIRST_NAME", "HQ"), ("LAST_NAME", "Austin")]        # not a surname-first name
    assert split("DENISE L") == [("FIRST_NAME", "DENISE"), ("LAST_NAME", "L")]


def test_law_references_are_not_phones():
    assert not any(t == "PHONE" for t, _ in types("Ley 34/2002, de 11 de julio, de servicios de la sociedad de la información"))
