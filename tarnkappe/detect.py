"""Runtime: regex recognisers for structured PII + ONNX tagger for the rest.

Only needs numpy and onnxruntime.
"""
import json
import ipaddress
import os
import re

import numpy as np
import onnxruntime as ort

from .features import TAG2ID, TYPES, Vectors, featurize, tags_to_spans, tokenize

try:                                    # Google's libphonenumber, optional but strongly recommended
    import phonenumbers
except ImportError:                     # pragma: no cover
    phonenumbers = None

# Countries whose national phone formats are recognised (international "+.." numbers always are).
PHONE_REGIONS = ("DE", "AT", "CH", "GB", "US", "FR", "ES", "BE")
# Longest stretch of text given to the model at once (training texts were at most 400 tokens).
MAX_TOKENS = 320

HERE = os.path.join(os.path.dirname(__file__), "model")

# Structured identifiers: a pattern (plus checksum where one exists) beats any model.
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")
IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")
CARD_RE = re.compile(r"(?<!\d )(?<![\w.])[1-9](?:[ -]?\d){12,18}\b")   # no card number starts with 0
# National identity numbers with a check digit or letter. Each is accepted only when the check passes.
DNI_RE = re.compile(r"(?<![\w-])(?:\d{8}|[XYZ][- ]?\d{7})[- ]?[A-HJ-NP-TV-Z](?![\w-])")        # Spain: DNI, NIE (also the NIF of a person)
NIR_RE = re.compile(r"(?<![\w+])[12][ .]?\d{2}[ .]?(?:0[1-9]|1[0-2]|[2-9]\d)[ .]?(?:\d{2}|2[AB])[ .]?\d{3}[ .]?\d{3}[ .]?\d{2}(?!\w)")  # France: NIR
NRN_RE = re.compile(r"(?<![\w+.])\d{2}([.]?)\d{2}\1\d{2}[- .]?\d{3}[.]?\d{2}(?![\w.])")          # Belgium: national register number
NRN_CUE = re.compile(r"(?i)(?:registre national|n[°o]\s*national|NISS|INSZ|rijksregister|num[ée]ro national)\D{0,12}$")
# Company registration numbers. Not personal data, but written like phone numbers ("123 456 789", "0475.123.456"),
# so they are recognised only to keep the phone, card and postcode rules off them.
SIREN_RE = re.compile(r"(?<![\w.])\d{3}[ .]?\d{3}[ .]?\d{3}(?:[ .]?\d{5})?(?!\w|\.\d)")            # France: SIREN / SIRET
SIREN_CUE = re.compile(r"(?i)(?:SIREN|SIRET|R\.?\s?C\.?\s?S\.?(?:\s+[\w' -]{2,30}?)?|immatricul\w*|RM|r[ée]pertoire des m[ée]tiers)"
                       r"\W{0,6}(?:n[°o]\s*)?:?\s*$")
SIREN_AFTER = re.compile(r"^\s*(?:R\.?\s?C\.?\s?S\.?|RM)\b")
BCE_RE = re.compile(r"(?<![\w.])(?:BE\s?)?[01]?\d{3}[ .]?\d{3}[ .]?\d{3}(?!\w|\.\d)")
BCE_CUE = re.compile(r"(?i)(?:entreprise|BCE|KBO|TVA|BTW|VAT|RPM|RPR|ondernemingsnummer|onderneming)\W{0,6}(?:n[°o]\s*)?:?\s*$")              # Belgium: company number
AHV_RE = re.compile(r"(?<![\w.])756[.]?\d{4}[.]?\d{4}[.]?\d{2}(?![\w.])")                          # Switzerland: AHV/AVS number
# Germany: pension insurance number (Rentenversicherungsnummer), "15 070649 C 103": area, birth date, initial, serial, check
RVNR_RE = re.compile(r"(?<!\w)\d{2} ?\d{6} ?[A-Z] ?\d{2} ?\d(?!\w)")
# Austria: social insurance number, "1237 010180": serial, check digit, birth date
SVNR_RE = re.compile(r"(?<![\w+.])[1-9]\d{3}[ /-]?\d{6}(?!\w|\.\d)")
SVNR_CUE = re.compile(r"(?i)(?:SVNR|SV-?Nr|sozialversicherungs\w*|versicherungsnummer|VSNR)\D{0,15}$")
# Tax numbers. Germany: tax identification number (Steuer-ID, 11 digits); VAT numbers of Germany and Austria.
STEUERID_RE = re.compile(r"(?<![\w+.])[1-9]\d(?: ?\d{3}){3}(?!\w|\.\d)")
STEUERID_CUE = re.compile(r"(?i)(?:steuer\W?id|identifikationsnummer|idnr|id-nr|\bTIN\b|tax\W?id)\D{0,15}$")
VAT_RE = re.compile(r"(?<![\w-])(?:DE ?\d{3} ?\d{3} ?\d{3}|ATU ?\d{8})(?![\w-])")
# Vehicle identification number (ISO 3779): 17 characters without I, O and Q, the last four are digits
VIN_RE = re.compile(r"(?<![\w-])[A-HJ-NPR-Z0-9]{13}\d{4}(?![\w-])")
IPV6_RE = re.compile(r"(?<![\w:.])(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}(?![\w:])")
IPV4_RE = re.compile(r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b")
# French VAT number (FR + two check digits + SIREN) and Swiss company number (CHE-123.456.789, mod 11)
VAT2_RE = re.compile(r"(?<![\w-])(?:FR ?\d{2} ?\d{3} ?\d{3} ?\d{3}|CHE-?\d{3}\.?\d{3}\.?\d{3})(?![\w-]|\.\d)")
# German tax number (Steuernummer, not the tax ID): no check digit that holds in every state, so only after its keyword
STEUERNR_RE = re.compile(r"(?i)\b(?:steuernummer|steuer-nr|st\.?-?nr)\b\.?[\s:]{0,3}(\d{2,3} ?/ ?\d{3,4} ?/ ?\d{4,5}|\d{10,13})\b")

# ---- birth dates, identity documents, licence plates, customer numbers, credentials ----
_MONTH = (r"(?:jan(?:uar|uary|vier)?|feb(?:ruar|ruary)?|f[ée]v(?:rier)?|m[äa]r(?:z|ch|s)?|apr(?:il)?|avr(?:il)?|ma[iy]|mayo|"
          r"jun[ie]?|juin|jul[iy]?|juil(?:let)?|aug(?:ust)?|ao[uû]t|sep(?:t(?:ember|embre)?)?|o[ck]t(?:ober|obre)?|"
          r"nov(?:ember|embre)?|de[zc](?:ember)?|d[ée]c(?:embre)?|enero|febrero|marzo|abril|junio|julio|agosto|"
          r"septiembre|setiembre|octubre|noviembre|diciembre)")
_DATE = (r"(?:\d{1,2}[./-]\d{1,2}[./-](?:19|20)?\d{2}|(?:19|20)\d{2}-\d{1,2}-\d{1,2}"
         r"|\d{1,2}(?:\.|er|st|nd|rd|th)?\s+(?:de\s+)?" + _MONTH + r"\.?,?\s+(?:de\s+)?(?:19|20)\d{2}"
         r"|" + _MONTH + r"\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+(?:19|20)\d{2})")
# A date is a birth date only next to a word that says so: "geb. 12.03.1985", "born on March 12, 1985", "née le ..."
BIRTH_RE = re.compile(r"(?i)(?:\bgeb\.|\bgeboren(?:\s+am)?|\bgeburtsdatum|\bgeburtstag|\*|\bdate of birth|\bbirth ?date|"
                      r"\bd\.?o\.?b\b\.?|\bborn(?:\s+on)?|\bbirthday|\bn[ée]e?\s+le|\bdate de naissance|"
                      r"\bfecha de nacimiento|\bnacid[oa](?:\s+el)?)"
                      r"[\s:]{0,3}(?:(?:am|on|le|el|ist|is|est|es)\s+)?(" + _DATE + r")\b")
# German identity card and passport number: nine characters from a reduced alphabet and a check digit (weights 7, 3, 1)
IDCARD_RE = re.compile(r"(?<![\w-])[CFGHJKLMNPRTVWXYZ][CFGHJKLMNPRTVWXYZ0-9]{8}\d(?![\w-])")
# Any document number right after its keyword: "Reisepass Nr. C4J7K9P2", "passport number 533401372"
DOC_RE = re.compile(r"(?i)\b(?:(?:personal)?ausweis(?:nummer|-?nr)?|reisepass(?:nummer|-?nr)?|pass-?(?:nr|nummer)|passport|"
                    r"id card|identity card|dokumentennummer|carte d'identit[ée]|passeport|pasaporte|"
                    r"f[üu]hrerschein(?:nummer|-?nr)?|driving licen[cs]e|driver'?s licen[cs]e|permis de conduire)\b"
                    r"\.?[\s:]{0,3}(?:(?:n[ro°º]|nummer|number|no|num[ée]ro|n[úu]mero)\b\.?[\s:]{0,3}|#\s?)?"
                    r"([A-Za-z0-9]{6,12})\b")
# Licence plates. Without a keyword only two shapes are clear enough: German "M-AB 1234" and French "AB-123-CD".
PLATE_DE_RE = re.compile(r"(?<![\w-])([A-ZÄÖÜ]{1,3})-[A-Z]{1,2} \d{2,4}[EH]?(?![\w-])")
PLATE_FR_RE = re.compile(r"(?<![\w-])[A-HJ-NP-TV-Z]{2}-\d{3}-[A-HJ-NP-TV-Z]{2}(?![\w-])")
NOT_A_DISTRICT = {"DIN", "ISO", "EN", "IEC", "VDE", "USB", "TÜV", "DVD", "LED", "CD", "PC", "TV", "IT", "ICE", "IC", "RE", "RB",
                  "A"}       # "DIN-EN 1090", "A-B 12"
PLATE_CUE_RE = re.compile(
    r"(?i:\b(?:kennzeichen|nummernschild|kfz|license plate|licence plate|number plate|plate number|registration|"
    r"immatriculation|immatricul[ée]e?|plaque|matr[íi]cula)\b\.?[\s:]{0,3}(?:(?:n[ro°º]|nummer|number|no|lautet|ist|is)\b\.?[\s:]{0,3})?)"
    r"([A-ZÄÖÜ]{1,3}[- ][A-Z]{1,2}[ -]?\d{1,4}[EH]?|[A-Z]{1,2}[- ]\d{1,5} ?[A-Z]{1,3}|[A-Z]{2}[- ]?\d{3}[- ]?[A-Z]{2}|"
    r"\d{4}[ -]?[B-DF-HJ-NPR-TV-Z]{3}|[A-Z]{2}\d{2} ?[A-Z]{3}|[A-Z]{2} ?\d{1,6})\b")
# Customer, contract, member, policy, staff and patient numbers: only after their keyword, and only with a digit in them
CUSTOMER_RE = re.compile(
    r"(?i)(?:\b(?:kunden|kd|vertrags|mitglieds|personal|patienten|versicherungsschein|policen|debitoren|mandanten)"
    r"[-. ]{0,2}(?:nummer|nr|id|no)\b"
    r"|\b(?:customer|client|account|member|membership|policy|employee|patient|contract) (?:number|no|id)\b"
    r"|\b(?:customer|client|account|member) ?#"
    r"|\bnum[ée]ro (?:de )?(?:client|contrat|adh[ée]rent|dossier)\b|\bn[°º] ?(?:de )?(?:client|contrat|adh[ée]rent)\b"
    r"|\bn[úu]mero de (?:cliente|contrato|socio|p[óo]liza)\b|\bn[ºo°]\.? de (?:cliente|contrato|socio|p[óo]liza)\b)"
    r"\.?[\s:#]{0,3}(?:(?:lautet|ist|is|est|es)\s+)?([A-Za-z0-9][A-Za-z0-9/-]{2,23})\b")
# Keys and tokens that can be told by their shape
SECRET_RE = re.compile(
    r"-----BEGIN [A-Z ]{0,20}PRIVATE KEY-----[\x00-\x7f]{0,8000}?-----END [A-Z ]{0,20}PRIVATE KEY-----"
    r"|\b(?:sk-[A-Za-z0-9_-]{20,}|[spr]k_(?:live|test)_[A-Za-z0-9]{16,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"
    r"|glpat-[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|xox[abprs]-[A-Za-z0-9-]{10,}"
    r"|eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,})")
# Passwords, PINs, keys and user names after their keyword. Group 1: the keyword, 2: ":" / "=" (empty after "is",
# "ist", "lautet"), 3: the value.
CREDENTIAL_RE = re.compile(
    r"(?i)\b(passwor[dt]|kennwort|passwd|pwd|passphrase|mot de passe|contrase[ñn]a|pin|puk|tan|api[-_ ]?key|"
    r"client[-_ ]?secret|secret|token|zugangscode|access code|benutzername|username|user ?id|login|identifiant|usuario)\b"
    r"\s{0,2}(?:([:=])|(?:ist|is|lautet|est|es)\b:?)\s{0,2}[\"'“„«]?([^\s\"'“”„«»]{3,64})")
NOT_A_SECRET = {"vergessen", "vergessen?", "forgot", "forgotten", "forgotten?", "reset", "ändern", "change", "changed",
                "required", "erforderlich", "falsch", "wrong", "incorrect", "invalid", "ungültig", "null", "none", "true",
                "false", "oublié", "olvidada", "expired", "abgelaufen", "hidden", "redacted", "your", "ihr", "dein", "not",
                "nicht", "the", "das", "ein", "a", "and", "und", "oder", "or"}


def _idcard_ok(s):
    value = lambda c: int(c) if c.isdigit() else ord(c) - 55
    return sum(value(c) * w for c, w in zip(s[:9], (7, 3, 1) * 3)) % 10 == int(s[9])


def document_spans(text):
    """German identity card / passport numbers with a valid check digit (at least three digits in them, so that a word
    in capitals does not pass), and any 6-12 character number with a digit right after "Reisepass", "passport",
    "Führerschein" and the like."""
    out = [(m.start(), m.end()) for m in IDCARD_RE.finditer(text)
           if _idcard_ok(m.group()) and sum(c.isdigit() for c in m.group()) >= 3]
    out += [m.span(1) for m in DOC_RE.finditer(text) if any(c.isdigit() for c in m.group(1))]
    return out


def plate_spans(text):
    out = [m.span() for m in PLATE_DE_RE.finditer(text)          # "MPI-MF 1965": four digits that read as a year
           if m.group(1) not in NOT_A_DISTRICT and not re.search(r" (?:19|20)\d\d$", m.group())]
    out += [m.span() for m in PLATE_FR_RE.finditer(text)]
    return out + [m.span(1) for m in PLATE_CUE_RE.finditer(text)]


def credential_spans(text):
    out = [m.span() for m in SECRET_RE.finditer(text)]
    for m in CREDENTIAL_RE.finditer(text):
        key, sep = m.group(1).lower(), m.group(2)
        a, b = m.span(3)
        while b > a and text[b - 1] in ".,;)":
            b -= 1
        v = text[a:b]
        if len(v) < 3 or v.lower() in NOT_A_SECRET or not re.search(r"\w", v) or re.fullmatch(r"[xX*•.]+", v) or "://" in v:
            continue
        plain = bool(re.fullmatch(r"[^\W\d_]+", v)) and (v.islower() or v.istitle())     # an ordinary word
        if key in ("pin", "puk", "tan"):
            ok = bool(re.fullmatch(r"\d{4,8}", v))
        elif key in ("secret", "token", "zugangscode", "access code") or "key" in key or "client" in key:
            ok = bool(sep) and len(v) >= 8 and bool(re.search(r"\d", v))
        elif key in ("benutzername", "username", "userid", "user id", "login", "identifiant", "usuario"):
            ok = bool(sep) and not v[0].isupper()                     # "Login: Max" is a name, left to the tagger
        else:                                                           # password words
            ok = len(v) >= 4 and (bool(sep) or not plain)
        if ok:
            out.append((a, b))
    return out


EXT = r"(?:\s?(?:x|ext\.?)\s?\d{1,5})?"
PHONE_RE = re.compile(r"(?<!\d )(?<![\w.])(?:\+|00)\d{1,3}[\s\-/.]?(?:\(?\d{1,5}\)?[\s\-/.]?){2,5}\d{2,4}" + EXT + r"(?!\w)")
# national formats that are unambiguous: 555-123-4567, 555.123.4567x89, (030) 1234 5678
PHONE2_RE = re.compile(r"(?<!\d )(?<![\w.\-])(?:\(\d{2,5}\)\s?\d{3,4}|\d{3}[-.]\d{3})[-.\s]\d{4}" + EXT + r"(?![\w\-])")
# any run of 7 to 15 digits with phone punctuation; counts only next to a phone word ("call me on", "Tel.", "office")
PHONE3_RE = re.compile(r"(?<![\w.\-/])\+?\(?\d[\d\s().\-/]{5,20}\d(?![\w\-/])")
PHONE_BEFORE = re.compile(r"(?i)(?:call(?: me)?(?: on| at)?|phone|tel\.?|telefon|telephone|mobile?|mobil|handy|cell|fax|"
                          r"whats\s?app|ruf(?:nummer)?|anrufen|erreichbar unter|contact(?: me)? (?:on|at)|"
                          r"appel(?:ez|er|le)(?:[- ]moi| nous)?(?: au)?|joindre au|fixe|ligne directe|num[ée]ro(?: de t[ée]l[ée]phone)?|"
                          r"ll[áa]m(?:a|e|enos|ame|anos)(?: al)?|llamar al|whatsapp al|n[úu]mero(?: de tel[ée]fono)?|tfno\.?|telf\.?|"
                          r"number|nummer|nr\.|contact|kontakt|customer (?:care|service|support)|support|hotline|helpline|service client|"
                          r"t[ée]l[ée]phone|t[ée]l\.?|telefono|tel[ée]fono|telefone|tlf\.?|puhelin|m[óo]vil|cellulare|portable|"
                          r"reach (?:us|me|the office|our office) at|ring(?: me| us)?(?: on| at)?)\s*[:#\[(]?\s*$")
PHONE_AFTER = re.compile(r"(?i)^\s*-?\s*(?:office|fax|mobile|cell|home|work|tel|büro|privat)\b")

TITLE_BEFORE = re.compile(r"(?i)(?:herr|frau|dr|prof|mr|mrs|ms|miss|sir|von|van|de)\.?\s+$"
                          r"|\b(?i:monsieur|madame|mademoiselle|mme|mlle|ma[îi]tre|se[ñn]ora?|se[ñn]orita|sra|srta|do[ñn]a|dña|don)\.?\s+$"
                          r"|\b(?:M|Me|Sr|D|Dª)\.\s+$")


def brand_not_person(text, s, lex):
    """A one-word person guess that the company lexicon knows mostly as a company, with no title or
    first name in front: "Porsche", "Lufthansa", "Siemens". Surnames such as "Müller" stay persons."""
    w = text[s["start"]:s["end"]]
    if not re.fullmatch(r"[A-ZÄÖÜ][\w-]{3,}", w):
        return False
    st = lex.get(w.lower())
    if not st or st[3] < 4 or st[4] < 0.6 * st[3]:
        return False
    before = text[max(0, s["start"] - 25):s["start"]]
    return not TITLE_BEFORE.search(before) and not re.search(r"[A-ZÄÖÜ][a-zäöüß]+[ \t]+$", before)


EMPLOYER_BEFORE = re.compile(
    r"(?i)(?:\b(?:director|manager|head|engineer|developer|officer|founder|co-founder|partner|ceo|cto|cfo|coo|vp|president|"
    r"consultant|advisor|adviser|lead|analyst|designer|intern|architect|scientist|strategist|"
    r"geschäftsführer\w*|leiter\w*|berater\w*|mitarbeiter\w*|entwickler\w*|gründer\w*|vorstand\w*|partnerin)"
    r"(?:[ \t]+(?:of|for|für)[ \t]+[\w&\- ]{1,40})?"
    r"|\b(?:work|works|working|worked|employed|job|stint|internship|career|years))[ \t]+(?:at|bei|@)[ \t]+$")


def employer_slot(text, s):
    """'Director of Digital Strategy at AJ Bell', 'worked at Lufthansa': the name after a job title and 'at' is an
    employer, even when it looks like a person's name. 'Speaking at' or 'met at' do not count."""
    return bool(EMPLOYER_BEFORE.search(text[max(0, s["start"] - 80):s["start"]]))


# ---- postcodes -------------------------------------------------------------------------
# Formats that are distinctive enough to accept on sight.
ZIP_SURE = re.compile(
    r"\b(?:[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}"           # UK      NW1 6XE
    r"|[A-Z]\d[A-Z]\s?\d[A-Z]\d"                        # Canada  K1A 0B1
    r"|(?:D|DE|A|AT|CH|F|FR|B|BE|E|ES|NL|PL|DK|L)-\d{4,5}"  # prefixed D-10115, CH-1204, B-4000
    r"|\d{5}-\d{4})\b")                                 # US ZIP+4
# Formats that are just numbers: accepted only next to an address part or a keyword.
ZIP_MAYBE = re.compile(
    r"\b(?:[A-Z]\d{2}\s?[A-Z0-9]{4}"                    # Ireland T12 X8PN
    r"|\d{4}\s?[A-Z]{2}"                                # Netherlands 1012 AB
    r"|\d{4}-\d{3}"                                     # Portugal 3610-114
    r"|\d{2}-\d{3}"                                     # Poland 53-320
    r"|\d{3}\s\d{2}"                                    # Sweden, Czechia 114 55
    r"|\d{2}\.\d{3}"                                    # Spain, written with a thousands dot: 31.500 Tudela
    r"|\d{5}|\d{4}|\d{3})\b")
ZIP_KEYWORD = re.compile(r"(?:PLZ|Postleitzahl|ZIP(?: code)?|Zip(?: code)?|zip(?: code)?|Postcode|postcode|"
                         r"Postal code|postal code|[Cc]ode postal|CP|C\.P\.|[Cc][óo]digo postal|[Cc][óo]d\. postal)"
                         r"\s*(?:[:#]|is|ist|lautet|est|es|=)?\s*$")
US_STATE = re.compile(r"\b(?:A[LKZR]|C[AOT]|D[EC]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|"
                      r"O[HKR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY]),?\s$")
GAP = re.compile(r"^[\s,;|·\-\"'()]{0,4}$")            # what may sit between a postcode and its neighbour
# ... or, after a city, a state or country code: "Aalborg NO 9100", "Austin, TX 78701"
GAP_CODE = re.compile(r"^[\s,;|·]{0,3}(?:[A-Z]{2,3}|nan)?[\s,;|·]{0,3}$")
YEAR = re.compile(r"1\d{3}|20\d\d")                  # four digits that are likely a year

TITLES = {"mr", "mrs", "ms", "miss", "dr", "prof", "herr", "herrn", "frau", "sir", "madam", "mx",
          "mme", "mlle", "monsieur", "madame", "mademoiselle", "maître", "docteur",                 # French
          "sr", "sra", "srta", "señor", "señora", "señorita", "doña", "dña", "dra"}                 # Spanish
# Single letters are initials as often as titles ("M. Smith", "D. Trump"), so they are never dropped from a name.
# Written just before a name the model found, "M." / "Me" / "D." / "Dª" / lower-case "don" mark it as a surname.
TITLE_MARK_BEFORE = re.compile(r"(?:\b(?:M|Me|D|Dª)\.|\bdon|\bdoña)\s*$")
PARTICLES = {"von", "van", "de", "der", "den", "del", "della", "di", "da", "le", "la", "zu", "bin", "al", "el", "ten",
             "du", "des", "dos"}
# model label -> public label
PUBLIC = {"ORG": "ORGANIZATION"}
CONTEXT_BONUS = 0.2          # how much lower the company check's bar is after "worked at", "joined", "bei", "@"
# Never a company: a street name ("Obere Feldzeile", "Hauptstraße 12", "Baker Street") or a user name
# ("jdoe-dev", "@jdoe", "max_1990").
STREETISH = re.compile(r"(?i)(?:stra(?:ß|ss)e|str\.|gasse|weg|platz|allee|zeile|ufer|damm|ring|steig|chaussee|kai|"
                       r"street|st\.|avenue|ave\.?|road|rd\.?|lane|boulevard|blvd\.?|drive|dr\.?)(?:\s+\d+\w?(?:/\d+)?)?$")
# French and Spanish put the street type first: "rue de la Paix", "Calle Mayor 5", "C/ Alcalá 45". Words that are also
# English or company words ("Avenue", "Place", "Plaza", "Route") count only with a "de/du/des/del" after them.
STREET_FIRST = re.compile(r"(?i)^(?:\d+\s*(?:bis|ter)?,?\s+)?(?:"
                          r"(?:rue|boulevard|bd|allée|chemin|ch\.|impasse|quai|chaussée|drève|rte|calle|c/|avenida|avda\.?|"
                          r"paseo|carretera|ctra\.?|camino|travesía|rambla|glorieta|callejón|pasaje|ronda)\s+\S"
                          r"|(?:avenue|av\.|place|plaza|pza\.?|route|cours|square|passage|clos)\s+(?:de|du|des|del|de la|de los|de las|d')\b)")
USERNAME = re.compile(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*")


# The label of an identifier is not a name: "Steuer" in "Steuer-ID", "Patienten" in "Patienten-ID", "SV" in "SV-Nr",
# or the label word itself ("IdNr"). "Herr Steuer" stays a person.
ID_LABEL_AFTER = re.compile(r"-(?:IDs?|Id|Id-?Nr|Nr|Nummer|Number|No|Code)(?![^\W\d_])")
ID_LABEL = re.compile(r"(?i)(?:id-?nr|ust-?id(?:-?nr)?|sv-?nr|vsnr)\.?")


# A field label, a legal abbreviation or a function word on its own is not a name: "TVA", "CIF", "SIREN", "RGPD", "de".
NOT_A_NAME = frozenset("""tva cif nif nie siren siret cnae naf rcs rpm rpr btw vat ust ustid uid hrb hra rgpd gdpr
dsgvo lopd lopdgdd iso pme sme smes kmu null n/a iban bic swift tel fax email e-mail www http https pdf faq agb cgv cgu
de la le el los las du des del su un une the der die das und and et""".split())


def identifier_label(text, s):
    word = text[s["start"]:s["end"]]
    return bool(ID_LABEL_AFTER.match(text, s["end"]) or ID_LABEL.fullmatch(word) or word.lower() in NOT_A_NAME)


def not_a_company(text, s):
    word = text[s["start"]:s["end"]]
    if STREETISH.search(word) or STREET_FIRST.match(word):
        return True
    if s["start"] > 0 and text[s["start"] - 1] == "@":
        return True
    a, b = s["start"], s["end"]                         # look at the whole word around the span ("jdoe" in "jdoe-dev")
    while a > 0 and not text[a - 1].isspace():
        a -= 1
    while b < len(text) and not text[b].isspace():
        b += 1
    whole = text[a:b].rstrip(".,;:!?)")
    if whole.startswith("@"):
        return True
    return bool(USERNAME.fullmatch(whole) and re.search(r"[-_\d]", whole) and "." not in whole)


def _luhn(s):
    d = [int(c) for c in s if c.isdigit()][::-1]
    return len(d) >= 13 and sum(d[0::2] + [sum(divmod(2 * x, 10)) for x in d[1::2]]) % 10 == 0


def _iban_ok(s):
    s = s.replace(" ", "")
    if not 15 <= len(s) <= 34:
        return False
    n = "".join(str(int(c, 36)) for c in s[4:] + s[:4])
    return int(n) % 97 == 1


def _dni_ok(s):
    s = re.sub(r"[- ]", "", s.upper())
    num = s[:-1].replace("X", "0").replace("Y", "1").replace("Z", "2")
    return num.isdigit() and "TRWAGMYFPDXBNJZSQVHLCKE"[int(num) % 23] == s[-1]


def _nir_ok(s):
    s = re.sub(r"[ .]", "", s.upper())
    body = s[:13].replace("2A", "19").replace("2B", "18")
    return body.isdigit() and 97 - int(body) % 97 == int(s[13:])


def _nrn_ok(s):
    s = re.sub(r"\D", "", s)
    body, check = int(s[:9]), int(s[9:])
    if not (1 <= int(s[2:4]) <= 12 or s[2:4] == "00") or int(s[4:6]) > 31:
        return False
    return 97 - body % 97 == check or 97 - (2000000000 + body) % 97 == check     # born before / from 2000


def _ahv_ok(s):
    d = [int(c) for c in s if c.isdigit()]
    return len(d) == 13 and (10 - sum(x * (3 if i % 2 else 1) for i, x in enumerate(d[:12])) % 10) % 10 == d[12]


def _rvnr_ok(s):
    s = s.replace(" ", "")
    if not (1 <= int(s[2:4]) <= 31 and 1 <= int(s[4:6]) <= 12):
        return False
    digits = s[:8] + f"{ord(s[8]) - 64:02d}" + s[9:11]
    total = sum(sum(divmod(int(c) * w, 10)) for c, w in zip(digits, (2, 1, 2, 5, 7, 1, 2, 1, 2, 1, 2, 1)))
    return total % 10 == int(s[11])


def _svnr_ok(s):
    d = [int(c) for c in s if c.isdigit()]
    if len(d) != 10 or not (1 <= d[4] * 10 + d[5] <= 31 and 1 <= d[6] * 10 + d[7] <= 12):
        return False
    return sum(x * w for x, w in zip(d[:3] + d[4:], (3, 7, 9, 5, 8, 4, 2, 1, 6))) % 11 == d[3]


def _mod11_10(digits):
    """Check digit of ISO 7064 MOD 11,10, used by the German tax ID and VAT number."""
    p = 10
    for c in digits:
        p = ((int(c) + p) % 10 or 10) * 2 % 11
    return (11 - p) % 10


def _steuerid_ok(s):
    s = re.sub(r"\D", "", s)
    counts = sorted(s[:10].count(c) for c in set(s[:10]))
    # one digit is written twice or three times, every other digit at most once
    return len(s) == 11 and counts[-1] in (2, 3) and counts[:-1] == [1] * (len(counts) - 1) and _mod11_10(s[:10]) == int(s[10])


def _vat_ok(s):
    s = s.replace(" ", "")
    if s.startswith("DE"):
        return s[2] != "0" and _mod11_10(s[2:10]) == int(s[10])
    d = [int(c) for c in s[3:]]                          # Austria: ATU + 8 digits
    return (10 - (sum(d[0:7:2]) + sum(x // 5 + x * 2 % 10 for x in d[1:6:2]) + 4) % 10) % 10 == d[7]


def _vin_ok(s):
    return bool(re.search(r"[A-Z]", s[:3])) and sum(c.isalpha() for c in s) >= 2


def _ipv6_ok(s):
    if not any(c.isdigit() for c in s):                  # "dead::beef", "a::b" in code
        return False
    try:
        ipaddress.IPv6Address(s)
        return True
    except ValueError:
        return False


def tax_id_spans(text):
    """German tax identification number and German / Austrian VAT numbers, check digit verified. A tax ID written
    as eleven plain digits counts only after a keyword ("Steuer-ID", "IdNr", "TIN")."""
    out = []
    for m in STEUERID_RE.finditer(text):
        if _steuerid_ok(m.group()) and (not m.group().isdigit() or STEUERID_CUE.search(text[max(0, m.start() - 40):m.start()])):
            out.append((m.start(), m.end()))
    out += [(m.start(), m.end()) for m in VAT_RE.finditer(text) if _vat_ok(m.group())]
    out += [(m.start(), m.end()) for m in VAT2_RE.finditer(text) if _vat2_ok(m.group())]
    out += [m.span(1) for m in STEUERNR_RE.finditer(text)]
    return out


def _vat2_ok(s):
    d = re.sub(r"\D", "", s)
    if s.startswith("FR"):                                # key = (12 + 3 * (SIREN mod 97)) mod 97
        return (12 + 3 * (int(d[2:]) % 97)) % 97 == int(d[:2])
    r = 11 - sum(int(c) * w for c, w in zip(d, (5, 4, 3, 2, 7, 6, 5, 4))) % 11       # Switzerland: mod 11
    return (0 if r == 11 else r) == int(d[8])


def _bce_ok(s):
    d = re.sub(r"\D", "", s)
    d = d.zfill(10) if len(d) == 9 else d
    return len(d) == 10 and 97 - int(d[:8]) % 97 == int(d[8:])


def company_id_spans(text):
    """French SIREN/SIRET next to "SIREN", "RCS", "immatriculée" (or before "RCS"), and Belgian company numbers with a
    valid mod-97 check. Returned only to keep other rules off them."""
    out = []
    for m in SIREN_RE.finditer(text):
        if _luhn_any(m.group()) and (SIREN_CUE.search(text[max(0, m.start() - 50):m.start()]) or SIREN_AFTER.match(text[m.end():])):
            out.append((m.start(), m.end()))
    for m in BCE_RE.finditer(text):
        # written "0475.123.456" or "BE 0475 123 456" it is a company number; plain digits only after a keyword,
        # since a mobile number such as "0470 123 456" passes the check one time in 97
        sure = "." in m.group() or m.group().startswith("BE")
        if _bce_ok(m.group()) and (sure or BCE_CUE.search(text[max(0, m.start() - 40):m.start()])):
            out.append((m.start(), m.end()))
    return out


def _luhn_any(s):
    d = [int(c) for c in s if c.isdigit()][::-1]
    return sum(d[0::2] + [sum(divmod(2 * x, 10)) for x in d[1::2]]) % 10 == 0


def national_id_spans(text):
    """Spanish DNI/NIE, French NIR, Belgian national register number, Swiss AHV number and the German and Austrian
    social insurance numbers, checksum-verified. A Belgian number written as eleven plain digits counts only after a
    keyword ("registre national", "NISS"), an Austrian one written as ten plain digits only after "SVNR" and the like."""
    out = []
    for rx, ok in ((DNI_RE, _dni_ok), (NIR_RE, _nir_ok), (AHV_RE, _ahv_ok), (RVNR_RE, _rvnr_ok)):
        out += [(m.start(), m.end()) for m in rx.finditer(text) if ok(m.group())]
    for m in SVNR_RE.finditer(text):
        if _svnr_ok(m.group()) and (not m.group().isdigit() or SVNR_CUE.search(text[max(0, m.start() - 40):m.start()])):
            out.append((m.start(), m.end()))
    for m in NRN_RE.finditer(text):
        plain = m.group().isdigit()
        if _nrn_ok(m.group()) and (not plain or NRN_CUE.search(text[max(0, m.start() - 40):m.start()])):
            out.append((m.start(), m.end()))
    out.sort(key=lambda x: x[0] - x[1])
    kept = []
    for a, b in out:
        if all(b <= x or a >= y for x, y in kept):
            kept.append((a, b))
    return sorted(kept)


def regex_spans(text, regions=PHONE_REGIONS):
    out = []
    for m in EMAIL_RE.finditer(text):
        out.append(("EMAIL", m.start(), m.end()))
    for m in IBAN_RE.finditer(text):
        if _iban_ok(m.group()):
            out.append(("IBAN", m.start(), m.end()))
    ids = national_id_spans(text)
    out += [("NATIONAL_ID", a, b) for a, b in ids]
    tax = [(a, b) for a, b in tax_id_spans(text) if all(b <= x or a >= y for x, y in ids)]
    out += [("TAX_ID", a, b) for a, b in tax]
    ids = ids + tax + company_id_spans(text)      # from here on: no phone or card inside an ID number
    out += [("VEHICLE_ID", m.start(), m.end()) for m in VIN_RE.finditer(text) if _vin_ok(m.group())]
    out += [("NATIONAL_ID", a, b) for a, b in document_spans(text) if all(b <= x or a >= y for x, y in ids)]
    out += [("DATE_OF_BIRTH", *m.span(1)) for m in BIRTH_RE.finditer(text)]
    out += [("LICENSE_PLATE", a, b) for a, b in plate_spans(text)]
    known = [(a, b) for t, a, b in out if t not in ("PHONE", "CREDIT_CARD")]      # "Identifiant : 12345678Z" stays an ID
    out += [("CREDENTIAL", a, b) for a, b in credential_spans(text) if all(b <= x or a >= y for x, y in known)]
    taken = [(a, b) for _, a, b in out]
    for m in CUSTOMER_RE.finditer(text):                 # a number that is already something else keeps that type
        a, b = m.span(1)
        if re.search(r"\d", m.group(1)) and all(b <= x or a >= y for x, y in taken):
            out.append(("CUSTOMER_ID", a, b))
    ids = ids + [(a, b) for t, a, b in out if t in ("NATIONAL_ID", "DATE_OF_BIRTH", "CUSTOMER_ID", "CREDENTIAL")]
    for m in CARD_RE.finditer(text):
        if _luhn(m.group()) and all(m.end() <= a or m.start() >= b for a, b in ids):
            out.append(("CREDIT_CARD", m.start(), m.end()))
    for m in IPV4_RE.finditer(text):
        out.append(("IP_ADDRESS", m.start(), m.end()))
    out += [("IP_ADDRESS", m.start(), m.end()) for m in IPV6_RE.finditer(text) if _ipv6_ok(m.group())]
    not_id = lambda a, b: all(b <= x or a >= y for x, y in ids)
    for rx in (PHONE_RE, PHONE2_RE):       # clear formats only; the model covers the rest
        for m in rx.finditer(text):
            if sum(c.isdigit() for c in m.group()) >= 8 and not_id(m.start(), m.end()):
                out.append(("PHONE", m.start(), m.end()))
    for m in PHONE3_RE.finditer(text):     # any format, when a phone word stands right next to it
        g = m.group().rstrip(" (-.")
        digits = sum(c.isdigit() for c in g)
        if not 7 <= digits <= 15 or re.fullmatch(r"(?:19|20)\d\d[-./]\d\d?[-./]\d\d?|\d\d?[-./]\d\d?[-./](?:19|20)?\d\d", g.strip()):
            continue
        if not not_id(m.start(), m.start() + len(g)):
            continue
        if PHONE_BEFORE.search(text[max(0, m.start() - 30):m.start()]) or PHONE_AFTER.match(text[m.start() + len(g):]):
            if not any(t == "PHONE" and a < m.start() + len(g) and b > m.start() for t, a, b in out):
                out.append(("PHONE", m.start(), m.start() + len(g)))
    if phonenumbers is not None and sum(c.isdigit() for c in text) >= 7:
        seen = {(a, b) for t, a, b in out if t == "PHONE"}
        for region in regions:
            for m in phonenumbers.PhoneNumberMatcher(text, region):
                # " – " between digits separates two numbers in a list ("0470 12 34 56 – 02/512.34.56"), it is not
                # part of one
                if (m.start, m.end) not in seen and not_id(m.start, m.end) and not re.search(r"\s[–—]\s", m.raw_string):
                    seen.add((m.start, m.end))
                    out.append(("PHONE", m.start, m.end))
    # "Ley 34/2002": a law number and its year are not a phone ("030/2002" with its leading zero may be one)
    out = [(t, a, b) for t, a, b in out if not (t == "PHONE" and re.fullmatch(r"[1-9]\d{0,2}/(?:19|20)\d\d", text[a:b]))]
    # a full date is not a phone number: "03.04.2020", "09-10-2001"
    out = [(t, a, b) for t, a, b in out
           if not (t == "PHONE" and re.fullmatch(r"[0-3]?\d([./-])[01]?\d\1(?:19|20)\d\d", text[a:b]))]
    return [{"type": t, "start": a, "end": b, "score": 1.0, "source": "regex"} for t, a, b in out]


def zip_spans(text, entities):
    """Postcodes by country pattern. Plain numbers count only next to a detected street or
    location, after a US state abbreviation, or after a keyword such as 'PLZ' or 'ZIP'."""
    free = lambda a, b: all(b <= e["start"] or a >= e["end"] for e in entities)
    places = [e for e in entities if e["type"] in ("LOCATION", "STREET")]
    out = []
    for m in ZIP_SURE.finditer(text):
        if free(m.start(), m.end()):
            out.append((m.start(), m.end()))
    for m in ZIP_MAYBE.finditer(text):
        a, b = m.start(), m.end()
        if not free(a, b) or any(a < y and b > x for x, y in out):
            continue
        before, after = text[max(0, a - 24):a], text[b:b + 6]
        if after[:1] in ("-", "/", ".", ":") and after[1:2].isdigit() or before[-1:] in ("/", "-", ":", ".", "#", "€", "$"):
            continue                                  # part of a date, time, amount or id
        num = m.group()
        near_after = any(e["start"] >= b and GAP.match(text[b:e["start"]]) for e in places if e["type"] == "LOCATION")
        near_before = any(e["end"] <= a and GAP.match(text[e["end"]:a]) for e in places)
        after_city = any(e["end"] <= a and GAP_CODE.match(text[e["end"]:a]) for e in places if e["type"] == "LOCATION")
        # address blocks: the number alone on its line, with a street or city on a line next to it
        ls, le = text.rfind("\n", 0, a) + 1, text.find("\n", b)
        le = len(text) if le < 0 else le
        alone = text[ls:le].strip() == num
        block = alone and any(abs(e["start"] - a) < 120 and text.count("\n", min(e["end"], a), max(e["start"], b)) <= 2
                              for e in places)
        if re.fullmatch(r"\d{2}\.\d{3}", num):           # dotted: only right before a town ("12.500 habitantes" is not)
            if ZIP_KEYWORD.search(before) or near_after:
                out.append((a, b))
            continue
        four = len(num) == 4 and num.isdigit()
        three = len(num) == 3 and num.isdigit()
        keyword = bool(ZIP_KEYWORD.search(before))
        if three:
            ok = keyword or block
        else:
            ok = keyword or near_after or (near_before and not four) or block or \
                (after_city and not (four and YEAR.fullmatch(num))) or \
                (bool(US_STATE.search(before)) and len(num) == 5)
        if ok:
            out.append((a, b))
    return [{"type": "ZIP", "start": a, "end": b, "score": 1.0, "source": "regex"} for a, b in out]


class Detector:
    def __init__(self, model_dir=HERE, threads=1, model_file="tagger.int8.onnx", phone_regions=PHONE_REGIONS):
        self.phone_regions = phone_regions
        # per-type decision thresholds, tuned for recall by scripts/tune_thresholds.py
        self.thresholds = {t: 0.5 for t in TYPES}
        tp = os.path.join(model_dir, "thresholds.json")
        if os.path.exists(tp):
            self.thresholds.update(json.load(open(tp)))
        # named threshold sets for particular kinds of text, e.g. "pages" for scanned web pages
        pp = os.path.join(model_dir, "profiles.json")
        self.profiles = json.load(open(pp)) if os.path.exists(pp) else {}
        from .orgcheck import OrgCheck
        self.orgcheck = OrgCheck(model_dir)
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = 1
        self.sess = ort.InferenceSession(os.path.join(model_dir, model_file), so,
                                         providers=["CPUExecutionProvider"])
        self.vectors = Vectors(os.path.join(model_dir, "vectors.npz"))
        p = os.path.join(model_dir, "first_names.txt")
        self.first_names = set(open(p, encoding="utf-8").read().split("\n")) if os.path.exists(p) else set()

    # ---- model ----
    def _probs(self, text):
        """Tag probabilities for every token. Long texts are processed in windows of at most
        MAX_TOKENS tokens, cut at line or sentence ends, so that the model always sees inputs
        of the lengths it was trained on and memory use stays flat."""
        toks = tokenize(text)
        if not toks:
            return toks, None
        parts = []
        for a, b in self._windows(text, toks):
            strs = [t for t, _, _ in toks[a:b]]
            w, c = featurize(strs)
            v = self.vectors.dense(self.vectors.ids(strs))
            logits = self.sess.run(None, {"words": w[None], "chars": c[None], "vecs": v[None]})[0][0]
            e = np.exp(logits - logits.max(-1, keepdims=True))
            parts.append(e / e.sum(-1, keepdims=True))
        return toks, parts[0] if len(parts) == 1 else np.concatenate(parts)

    @staticmethod
    def _windows(text, toks, max_tokens=None):
        """Token index ranges [(start, end), ...] covering the text. A window ends at the last
        line break in its second half, else at the last sentence end there, else at max_tokens."""
        max_tokens = max_tokens or MAX_TOKENS
        out, start, n = [], 0, len(toks)
        while n - start > max_tokens:
            end, sentence = None, None
            for i in range(start + max_tokens, start + max_tokens // 2, -1):
                gap = text[toks[i - 1][2]:toks[i][1]]
                if toks[i - 1][0][0] == "\n":
                    end = i
                    break
                if sentence is None and toks[i - 1][0] in ".!?" and gap:
                    sentence = i
            end = end or sentence or start + max_tokens
            out.append((start, end))
            start = end
        out.append((start, n))
        return out

    @staticmethod
    def decode(toks, probs, thresholds):
        """A token is an entity when the probability that it is *some* entity reaches the
        threshold of its most likely type. Lower thresholds find more and flag more."""
        b, i = probs[:, 1::2], probs[:, 2::2]                # [T, n_types] begin / inside
        tp = b + i
        best = tp.argmax(-1)
        thr = np.array([thresholds[t] for t in TYPES])[best]
        is_ent = (1.0 - probs[:, 0]) >= thr
        is_ent &= np.array([t[0][0] != "\n" for t in toks])       # a line break always ends an entity
        rows = np.arange(len(best))
        begin = b[rows, best] >= i[rows, best]
        tags = np.where(is_ent, 1 + 2 * best + np.where(begin, 0, 1), 0)
        spans = tags_to_spans(toks, tags, tp[rows, best])
        for s in spans:
            s["source"] = "model"
        return spans

    def _model_spans(self, text, thresholds=None):
        toks, probs = self._probs(text)
        return [] if probs is None else self.decode(toks, probs, thresholds or self.thresholds)

    # ---- PERSON -> FIRST_NAME / LAST_NAME ----
    def _not_a_name(self, text, s):
        """A lone lower-case or all-capitals word ("compuccino", "JURAWERK") that is not a first name: a brand, not a
        person. Handled as a company candidate for the company check."""
        w = text[s["start"]:s["end"]]
        if not re.fullmatch(r"[^\W\d_][\w&.-]{3,}", w) or w.lower() in self.first_names:
            return False
        return w.islower() or (w.isupper() and len(w) >= 4)

    def _split_person(self, text, s):
        parts = [(m.group(), s["start"] + m.start(), s["start"] + m.end())
                 for m in re.finditer(r"[^\s,]+", text[s["start"]:s["end"]])]
        had_title = False
        while parts and (parts[0][0].rstrip(".").lower() in TITLES or parts[0][0] in ("don", "doña") and len(parts) > 1):
            parts.pop(0); had_title = True
        window = text[max(0, s["start"] - 24):s["start"]]
        before = re.search(r"(\w+)\.?\s*$", window)   # a title just before the name
        had_title = had_title or bool(before and before.group(1).lower() in TITLES) or bool(TITLE_MARK_BEFORE.search(window))
        if not parts:
            return []
        mk = lambda typ, a, b: {"type": typ, "start": a, "end": b, "score": s["score"], "source": "model"}
        comma = "," in text[parts[0][2]:parts[-1][1]] if len(parts) > 1 else False
        if len(parts) == 1:
            w = parts[0][0].lower()
            typ = "LAST_NAME" if had_title or w not in self.first_names else "FIRST_NAME"
            return [mk(typ, parts[0][1], parts[0][2])]
        if comma:                                   # "Last, First"
            return [mk("LAST_NAME", parts[0][1], parts[0][2]), mk("FIRST_NAME", parts[1][1], parts[-1][2])]
        # "DUPONT Marie": a surname of 3+ capital letters that is not itself a first name, then a written-out first name
        caps = [bool(p[0].isupper() and re.search(r"[^\W\d_]{2}", p[0])) for p in parts]
        last_word = parts[-1][0]
        if (caps[0] and not caps[-1] and (len(parts[0][0]) >= 3 or parts[0][0].lower() in PARTICLES)
                and parts[0][0].lower() not in self.first_names
                and re.fullmatch(r"[^\W\d_][^\W\d_'-]+(?:-[^\W\d_]+)*", last_word) and self._is_first_name(last_word)):
            k = caps.index(False) if False in caps else len(parts) - 1   # "DUPONT Marie", "DE LA FUENTE Ana": surname first
            return [mk("LAST_NAME", parts[0][1], parts[k - 1][2]), mk("FIRST_NAME", parts[k][1], parts[-1][2])]
        cut = None                                  # last name from a particle ("van der ...", "de la Fuente")
        for i in range(1, len(parts) - 1):
            if parts[i][0].lower() in PARTICLES:
                cut = i
                break
        if cut is None:
            # first name = the leading known first names and initials ("María José", "Jean-Pierre", "John F."), last name
            # = the rest: Spanish and Portuguese double surnames stay together ("García López"). At least one word each.
            run = 0
            while run < len(parts) - 1 and self._is_first_name(parts[run][0]):
                run += 1
            cut = run or len(parts) - 1               # no known first name: last name = final word, as before
        return [mk("FIRST_NAME", parts[0][1], parts[cut - 1][2]), mk("LAST_NAME", parts[cut][1], parts[-1][2])]

    def _is_first_name(self, w):
        if re.fullmatch(r"[A-ZÀ-ÖØ-Þ]\.?", w):        # an initial
            return True
        w = w.rstrip(".").lower()
        return w in self.first_names or ("-" in w and all(p in self.first_names for p in w.split("-") if p))

    # ---- public API ----
    def org_cut(self, profile):
        """The company check's cut-off for a profile (None: no check)."""
        return self.profiles.get(profile, {}).get("org_check") if profile and self.orgcheck.ready else None

    def check_orgs(self, text, entities, cut):
        """Drop company detections the second check (tarnkappe/orgcheck.py) rates below `cut`.
        Companies found by the legal-form rule are kept."""
        if cut is None:
            return entities
        from .scan import context_company_spans
        orgs = [e for e in entities if e["type"] == "ORGANIZATION" and e.get("source") not in ("rule", "list")]
        # a company right after "worked at", "joined", "bei", "Title @" has its own evidence: a lower bar
        others = [e for e in entities if e["type"] != "ORGANIZATION"]
        cued = context_company_spans(text, others, self.orgcheck.lex)
        backed = lambda e: e.get("source") == "context" or any(c["start"] < e["end"] and c["end"] > e["start"] for c in cued)
        drop = {id(e) for e, p in zip(orgs, self.orgcheck.probs(text, orgs)) if p < (cut - CONTEXT_BONUS if backed(e) else cut)}
        return [e for e in entities if id(e) not in drop]

    def detect(self, text, min_score=None, split_names=True, known_companies=(), profile=None, org_check=True):
        """min_score: one threshold for all model types (0..1); default: the tuned per-type values.
        profile: a named threshold set from profiles.json. The default thresholds favour finding
        everything, also in tweets and chat; "pages" flags fewer menu words and product names on
        web pages at the cost of names in informal text, and runs the second check on companies.
        known_companies: names to flag as ORGANIZATION wherever they appear (see tarnkappe/scan.py).
        org_check: False skips the company check (detect_scan runs it once at the end)."""
        thr = None if min_score is None else {t: min_score for t in TYPES}
        if profile and min_score is None:
            if profile not in self.profiles:
                raise ValueError(f"unknown profile {profile!r}; available: {sorted(self.profiles)}")
            thr = {**self.thresholds, **{k: v for k, v in self.profiles[profile].items() if k in TYPES}}
        from .scan import LEGAL, legal_form_spans
        rx = regex_spans(text, self.phone_regions)
        rx.sort(key=lambda s: s["start"] - s["end"])       # longer regex hit wins
        model = self._model_spans(text, thr)
        sure_zip = [(m.start(), m.end()) for m in ZIP_SURE.finditer(text)]
        model = [s for s in model if not (s["type"] == "ZIP" and any(s["start"] < b and s["end"] > a for a, b in sure_zip))]
        for a, b in sure_zip:                               # "CH-1204 Genève": the tagger may take "CH" as a place;
            for s in model:                                 # the postcode wins and the place keeps only what follows
                if s["type"] in ("LOCATION", "STREET") and s["start"] < b and s["end"] > a:
                    if s["start"] < a:                      # "Genève CH-1204" taken as one place
                        s["end"] = a
                    else:
                        s["start"] = b
                    while s["start"] < s["end"] and text[s["start"]] in " ,-–":
                        s["start"] += 1
                    while s["end"] > s["start"] and text[s["end"] - 1] in " ,-–":
                        s["end"] -= 1
        model = [s for s in model if re.search(r"[^\W\d_]{2}", text[s["start"]:s["end"]]) and not identifier_label(text, s)]
        for s in model:                                     # a street name is an address, not a company
            if s["type"] == "ORG" and (STREETISH.search(text[s["start"]:s["end"]]) or STREET_FIRST.match(text[s["start"]:s["end"]])):
                s["type"] = "STREET"
        model = [s for s in model
                 if re.search(r"[^\W\d_]{2}", text[s["start"]:s["end"]])                    # not just "&", "B" or an emoji
                 and not (s["type"] == "ORG" and re.fullmatch(LEGAL, text[s["start"]:s["end"]]))   # not "GmbH" alone
                 and not (s["type"] == "ORG" and not_a_company(text, s))]
        if self.org_cut(profile) is not None:              # "Porsche", "Lufthansa": a lone surname-like word that
            for s in model:                                 # mostly names a company is one
                if s["type"] == "PERSON" and (brand_not_person(text, s, self.orgcheck.lex) or employer_slot(text, s)
                                              or self._not_a_name(text, s)):
                    s["type"] = "ORG"
                    if not_a_company(text, s):                  # "@handle", a street: leave it as it was
                        s["type"] = "PERSON"
        # "<Name> GmbH" is a company by rule, unless the tagger already has a longer company span around it
        rules = [r for r in legal_form_spans(text)
                 if not any(m["type"] == "ORG" and m["start"] <= r["start"] and m["end"] >= r["end"] for m in model)]
        # company registration numbers hold their place so that no phone, postcode or name is found inside them;
        # they are dropped again below (not personal data)
        kept = [{"type": "_COMPANY_ID", "start": a, "end": b} for a, b in company_id_spans(text)]
        for s in rx + rules + model:
            if all(s["end"] <= k["start"] or s["start"] >= k["end"] for k in kept):
                kept.append(s)
        kept += zip_spans(text, kept)
        kept = [s for s in kept if s["type"] != "_COMPANY_ID"]
        out = []
        for s in kept:
            if s["type"] == "PERSON" and split_names:
                out += self._split_person(text, s)
            else:
                s["type"] = PUBLIC.get(s["type"], s["type"])
                out.append(s)
        out.sort(key=lambda s: s["start"])
        for s in out:
            s["text"] = text[s["start"]:s["end"]]
        if self.org_cut(profile) is not None:              # "worked at X", "bei X": proposals for the company check
            from .scan import context_company_spans
            out = sorted(out + context_company_spans(text, out, self.orgcheck.lex), key=lambda s: s["start"])
        if self.org_cut(profile) is not None:              # NDR, Bundesbank, GitHub: well-known organisations
            from .scan import apply_known, institution_spans
            out = apply_known(text, out, (), extra=institution_spans(text, out))
        if known_companies:
            from .scan import apply_known
            out = apply_known(text, out, known_companies)
        if org_check:
            out = self.check_orgs(text, out, self.org_cut(profile))
        return out

    def redact(self, text, entities=None):
        entities = self.detect(text) if entities is None else entities
        out, pos = [], 0
        for e in entities:
            out += [text[pos:e["start"]], f"[{e['type']}]"]
            pos = e["end"]
        return "".join(out) + text[pos:]
