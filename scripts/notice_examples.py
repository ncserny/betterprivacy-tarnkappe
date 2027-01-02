"""Legal notices, register entries and team pages with invented names, as extra training text.

    python scripts/notice_examples.py data/notice_pages.jsonl --n 6000

On such pages the tagger takes field labels, legal forms, register words and job titles for names ("TVA", "CIF",
"Registro Mercantil", "Abogado Derecho Mercantil", "Notaire", "Einkaufsleiter"). Each example mixes those words,
unlabelled, with real entities (person, company, address, phone, e-mail), so the difference is taught where it matters.
Registration and tax numbers are left unlabelled: the pattern rules handle them. Names of courts and registers are
marked "?" (neither taught nor penalised). Names come from the same training pool as tarnkappe/data.py.
"""
import argparse
import json
import os
import random
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from tarnkappe.data import COARSE, Generator  # noqa: E402

ROLES = {
    "fr": ["Notaire", "Notaire associé", "Avocat", "Avocate", "Avocat au barreau", "Collaborateur", "Collaboratrice",
           "Clerc de notaire", "Gérant", "Gérante", "Directeur général", "Directrice générale", "Président", "Présidente",
           "Trésorier", "Trésorière", "Secrétaire générale", "Secrétaire", "Comptable", "Expert-comptable", "Architecte",
           "Photographe", "Charpentier", "Menuisier", "Dessinateur", "Responsable commercial", "Chargée de clientèle",
           "Gestionnaire financement PME", "Syndic", "Conseiller", "Conseillère", "Associé", "Associée", "Fondateur",
           "Fondatrice", "Stagiaire", "Apprenti", "Médecin", "Vétérinaire", "Kinésithérapeute", "Ancien bâtonnier",
           "Directeur de la publication", "Responsable de la rédaction", "Délégué à la protection des données"],
    "es": ["Abogado", "Abogada", "Economista", "Notario", "Procurador", "Gerente", "Administrador único", "Administradora",
           "Presidente", "Presidenta", "Vicepresidente", "Vicepresidenta", "Tesorero", "Tesorera", "Secretario", "Secretaria",
           "Vocal", "Director general", "Directora", "Socio", "Socia", "Socio fundador", "Contable", "Arquitecto",
           "Veterinario", "Veterinaria", "Fontanero", "Fisioterapeuta", "Colegiado", "Colegiada", "Asesor fiscal",
           "Responsable comercial", "Delegado de Protección de Datos", "Titular", "Fotógrafo", "Carpintero"],
    "de": ["Geschäftsführer", "Geschäftsführerin", "Inhaber", "Inhaberin", "Rechtsanwalt", "Rechtsanwältin", "Notar",
           "Steuerberater", "Steuerberaterin", "Einkaufsleiter", "Vertriebsleiter", "Prokurist", "Vorstand", "Vorsitzender",
           "Vorsitzende", "Schatzmeister", "Schriftführerin", "Kassenwart", "Architekt", "Zahnarzt", "Tierärztin",
           "Physiotherapeut", "Fotograf", "Tischlermeister", "Verantwortlich für den Inhalt", "Datenschutzbeauftragter",
           "Ansprechpartner", "Ansprechpartnerin", "Auszubildende", "Werkstudent", "Fachanwalt für Familienrecht"],
    "en": ["Director", "Managing Director", "Company Secretary", "Chair", "Treasurer", "Secretary", "Solicitor", "Partner",
           "Associate", "Accountant", "Chartered Surveyor", "Architect", "Dietitian", "Photographer", "Carpenter",
           "Councillor", "Cllr", "Founder", "Head of Sales", "Data Protection Officer", "Owner", "Trustee", "Clerk",
           "Practice Manager", "Office Manager", "Apprentice"],
}
AREAS = {
    "fr": ["Droit des sociétés", "Droit pénal", "Droit administratif", "Droit de la famille", "Droit immobilier",
           "Droit du travail", "Droit fiscal", "Notariat", "Immobilier", "Horlogerie", "Menuiserie", "Charpente",
           "Parquets", "Cuisines", "Agencement intérieur", "Maturité professionnelle technique", "Apprentissage menuisier",
           "Master en droit", "BTS Comptabilité", "Conseil stratégique", "Comité directeur", "Assemblée générale"],
    "es": ["Derecho Mercantil", "Derecho Civil", "Derecho Laboral", "Derecho Tributario", "Derecho Inmobiliario",
           "Derecho Constitucional", "Derecho Urbanístico", "Derechos Societarios", "Comercio Electrónico",
           "Industria Alimentaria", "Fontanería", "Oftalmología", "Traumatología", "Cardiología", "Cirugía General",
           "Tejidos Blandos", "Ecografía", "Junta Directiva", "Asamblea General", "Página Web", "Información general"],
    "de": ["Familienrecht", "Arbeitsrecht", "Mietrecht", "Erbrecht", "Steuerrecht", "Heizung, Sanitär", "Solar",
           "Innenausbau", "Küchen", "Parkett", "Hofladen", "Grundbuch", "Einfamilienhaus", "Mitgliederversammlung",
           "Vorstandssitzung", "Insolvenzbekanntmachung", "Telefonbuch", "Stadtlauf"],
    "en": ["Family Law", "Employment Law", "Conveyancing", "Probate", "Interior improvements", "Kitchens", "Furniture",
           "Parquet flooring", "Heating and Plumbing", "Minutes of the parish council", "Annual General Meeting",
           "Department of Chemistry", "Planning applications", "Obituary"],
}
FORMS = {
    "fr": ["Société à responsabilité limitée (SRL)", "Société anonyme (SA)", "SARL", "SAS", "SASU", "EURL",
           "Société par actions simplifiée", "Association loi 1901", "Société coopérative", "Entreprise individuelle",
           "Micro-entreprise", "PME"],
    "es": ["Sociedad Limitada", "Sociedad Anónima", "Sociedad Cooperativa", "Sociedad Limitada Unipersonal", "Autónomo",
           "Asociación", "Fundación", "Comunidad de bienes"],
    "de": ["Gesellschaft mit beschränkter Haftung", "Aktiengesellschaft", "Eingetragener Verein", "Einzelunternehmen",
           "Kommanditgesellschaft", "Gesellschaft bürgerlichen Rechts"],
    "en": ["Private limited company", "Limited liability partnership", "Registered charity", "Sole trader",
           "Public limited company"],
}
D = lambda r, n: "".join(str(r.randint(0, 9)) for _ in range(n))

# {org} {person} {street} {zip} {city} {email} {phone} are labelled; {role} {area} {form} {n..} are not; {court} is "?"
NOTICE = {
    "fr": ["Mentions légales\nRaison sociale : {org}\nForme juridique : {form}\nSiège social : {street}, {zip} {city}\n"
           "SIREN : {n9}\nTVA intracommunautaire : FR{n11}\nDirecteur de la publication : {person}",
           "Éditeur du site : {org}, {form} au capital de {n5} €, immatriculée au {court} sous le numéro {n9}. "
           "N° TVA : FR {n11}. Contact : {email}",
           "Propriétaire du site :\n{org}\n{street}\n{zip} {city}\nTél. {phone}\nAssujettissement TVA : oui\nRPM {city2}",
           "Numéro d'entreprise : BE {n10}\nTVA : BE{n10}\nForme juridique : {form}\nGérant : {person}\n{org}, {street}, {zip} {city}",
           "Le site est édité par {org}. Hébergement : {org2}, {street}, {zip} {city}. Conformément au RGPD et à la loi "
           "Informatique et Libertés, vous pouvez écrire à {email}.",
           "IDE : CHE-{n3}.{n3}.{n3}\nRegistre du commerce : {court}\n{org}\n{street}\nCH-{zip4} {city}\nTVA : CHE-{n3}.{n3}.{n3} TVA",
           "Code NAF : {n4}Z\nSIRET : {n9} {n5}\nCapital social : {n5} euros\nReprésentant légal : {person}, {role}\nSociété : {org}",
           "Certifiée ISO 9001, {org} accompagne les PME de la région depuis {year}. Contact : {person}, {role}, {phone}"],
    "es": ["Aviso legal\nTitular: {org}\nCIF: B{n8}\nDomicilio social: {street}, {zip} {city}\nCorreo electrónico: {email}\n"
           "Inscrita en el {court}, Tomo {n4}, Folio {n3}, Hoja M-{n5}",
           "Datos identificativos de {org}:\nTitular: {org}\nNIF: A{n8}\nCNAE: {n4}\nForma jurídica: {form}\nTeléfono: {phone}",
           "En cumplimiento de la Ley 34/2002, de Servicios de la Sociedad de la Información y de Comercio Electrónico, se "
           "informa de que {org}, con CIF B-{n8} y domicilio en {street}, {zip} {city}, es titular de esta página web.",
           "{org}\nMarcas y nombres comerciales\nCIF/NIF {n8}\nForma jurídica: {form}\nCNAE {n4}\nAdministrador: {person}\n{city}",
           "La sociedad está inscrita en el {court} como {form}. Objeto social: {area}. Cargo: {role} – {person}",
           "Responsable del tratamiento: {org}. Finalidad: gestión de clientes. Delegado de Protección de Datos: {email}. "
           "Normativa: RGPD y LOPDGDD.",
           "Tomo {n5}, Folio {n3}, Hoja V-{n5}, Inscripción 1ª. CIF: B{n8}. {org}, {street} – {zip} – {city}"],
    "de": ["Impressum\n{org}\n{street}\n{zip} {city}\nVertreten durch: {person} ({role})\nRegistergericht: {court}\n"
           "Registernummer: HRB {n5}\nUSt-IdNr.: DE{n9}",
           "Angaben gemäß § 5 TMG\n{org}\nRechtsform: {form}\nHandelsregister: HRB {n5}, {court}\nTelefon: {phone}\nE-Mail: {email}",
           "Vereinsregister: VR {n4}, {court}\n{org}\n1. Vorsitzender: {person}\nKassenwart: {person2}\n{street}, {zip} {city}",
           "Insolvenzbekanntmachung: {court}, Az. {n2} IN {n3}/{yy}. Über das Vermögen der {org}, {street}, {zip} {city}, "
           "wurde das Verfahren eröffnet. Insolvenzverwalter: {person}",
           "Verantwortlich für den Inhalt nach § 55 Abs. 2 RStV: {person}, {street}, {zip} {city}. Steuernummer: {n3}/{n4}/{n4}"],
    "en": ["Legal notice\n{org}\nCompany number: {n8}\nVAT number: GB {n9}\nRegistered office: {street}, {city} {zipgb}\n"
           "Directors: {person}, {person2}",
           "{org} is a {form} registered in England and Wales (no. {n8}). Registered office: {street}, {city}. "
           "Data Protection Officer: {email}",
           "Minutes of the parish council\nPresent: Cllr {person} (chair), Cllr {person2}, {person3} (clerk)\n"
           "Apologies: none\nPlanning applications: {street}",
           "Authorised and regulated by the Solicitors Regulation Authority (SRA no. {n6}). {org}, {street}, {city}. "
           "Tel: {phone}"],
}
TEAM = {
    "fr": ["{person}\n{role}\n{area}\n{email}", "{person}\n{role} – {area} et {area2}\nTél. {phone}",
           "Notre équipe\n{person}\n{role}\n{person2}\n{role2}\n{person3}\n{role3}",
           "{role} : {person}\n{role2} : {person2}\n{role3} : {person3}",
           "{person}, {role} chez {org} depuis {year}. Formation : {area}.",
           "{area}\n{area2}\n{area3}\nContact\n{org}\n{street}\n{zip} {city}",
           "Avocat du barreau de {city}\n{person}\n{area}{area2}\n{org}",
           "{person} ({role})\n{person2} ({role2})\nCabinet {org}, {city}"],
    "es": ["{person}\n{role} {area}, {area2} y {area3}\n{role2} nº {n3}.{n3}", "{person}\n{role}\n{area}\n{email}",
           "Junta Directiva\nPresidente: {person}\nVicepresidenta: {person2}\nTesorero: {person3}\nSecretaria: {person4}",
           "Nuestro equipo\n{person}\n{role} {area}\n{person2}\n{role2} {area2}",
           "Departamentos de {area}, {area2} y {area3}. Responsable: {person}. Llámanos: {phone}",
           "{person}, {role} de {org} en {city}.", "¿Quién es quién?\n{role}: {person}\n{role2}: {person2}"],
    "de": ["{person}\n{role}\n{area}\n{email}", "Unser Team\n{person}\n{role}\n{person2}\n{role2}",
           "{role}: {person}\n{role2}: {person2}\nLeistungen: {area}, {area2}",
           "{person} ({role}) · {org} · {street} · {zip} {city}", "{area}\n{area2}\n{org}\nInhaber {person}\n{phone}",
           "Familie {last}\n{street}\n{zip} {city}"],
    "en": ["{person}\n{role}\n{area}\n{email}", "Our team\n{person}\n{role}\n{person2}\n{role2}",
           "{person} MRICS, {role}, {org}", "{role}: {person}\n{role2}: {person2}\nServices: {area}, {area2}",
           "{area}\n{area2}\n{org}\n{street}, {city}\n{phone}", "{person} - {role} - {org} ({city})"],
}
COURTS = {"fr": ["RCS de {c}", "Registre du commerce et des sociétés de {c}", "Tribunal de commerce de {c}",
                 "Registre du commerce du canton de {c}"],
          "es": ["Registro Mercantil de {c}", "Registro Mercantil", "Registro de Asociaciones de {c}"],
          "de": ["Amtsgericht {c}", "Registergericht {c}", "Amtsgericht {c} (Registergericht)"],
          "en": ["Companies House", "the Charity Commission"]}


def example(g, rng, lang):
    f = rng.choice(g.fakers[lang])
    person = lambda: f"{g._pool(f.first_name)} {g._pool(f.last_name)}"
    org = lambda: g._pool(lambda: g.company(lang, f))
    city = g._pool(f.city)
    tpl = rng.choice(NOTICE[lang] if rng.random() < 0.5 else TEAM[lang])
    if lang == "fr" and rng.random() < 0.2:
        up = True
    else:
        up = False
    vals = {"org": (org, "ORG"), "org2": (org, "ORG"), "person": (person, "PERSON"), "person2": (person, "PERSON"),
            "person3": (person, "PERSON"), "person4": (person, "PERSON"), "last": (lambda: g._pool(f.last_name), "PERSON"),
            "street": (lambda: g._pool(f.street_address).strip(), "STREET"),
            "zip": (f.postcode, "ZIP"), "zip4": (lambda: D(rng, 4), "ZIP"), "zipgb": (f.postcode, "ZIP"),
            "city": (lambda: city.upper() if up else city, "LOCATION"), "city2": (lambda: g._pool(f.city), "LOCATION"),
            "email": (lambda: g.email(lang=lang if lang in ("fr", "es") else None), "EMAIL"),
            "phone": (lambda: g.phone(lang), "PHONE"),
            "court": (lambda: rng.choice(COURTS[lang]).format(c=g._pool(f.city)), "?"),
            "form": (lambda: rng.choice(FORMS[lang]), None),
            "year": (lambda: str(rng.randint(1985, 2025)), None), "yy": (lambda: D(rng, 2), None)}
    for k in ("role", "role2", "role3"):
        vals[k] = (lambda: rng.choice(ROLES[lang]), None)
    for k in ("area", "area2", "area3"):
        vals[k] = (lambda: rng.choice(AREAS[lang]), None)
    out, spans, pos = [], [], 0
    for part in re.split(r"(\{\w+\})", tpl):
        lab = None
        if part.startswith("{") and part.endswith("}"):
            key = part[1:-1]
            if re.fullmatch(r"n\d+", key):
                v = D(rng, int(key[1:]))
            else:
                fn, lab = vals[key]
                v = fn().replace("\n", ", ").strip()
            if lab == "ORG" and rng.random() < 0.15:
                v = v.upper()
            if lab:
                spans.append((pos, pos + len(v), lab))
        else:
            v = part
        out.append(v)
        pos += len(v)
    return "".join(out), spans


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--n", type=int, default=6000)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    langs = ("fr", "es", "de", "en")
    g = Generator("train", a.seed + 77, langs=langs)
    with open(a.out, "w", encoding="utf-8") as fh:
        for i in range(a.n):
            lang = rng.choice(("fr", "fr", "es", "es", "de", "en"))
            text, spans = example(g, rng, lang)
            fh.write(json.dumps({"text": text, "spans": spans}, ensure_ascii=False) + "\n")
    print(f"wrote {a.n} examples to {a.out}")


if __name__ == "__main__":
    main()
