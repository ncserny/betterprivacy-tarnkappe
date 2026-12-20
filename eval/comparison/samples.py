"""Small parallel, fictional regression set. Labels are exact Unicode offsets."""
import re

LANGS = ("en", "de", "fr", "es")
ROWS = [
    ("Send the receipt to", "Sende die Quittung an", "Envoyez le reçu à", "Envía el recibo a"),
    ("Book a train to", "Buche einen Zug nach", "Réservez un train pour", "Reserva un tren a"),
    ("Write a reply to", "Schreibe eine Antwort an", "Répondez à", "Responde a"),
]
TARGETS = ["[EMAIL|demo@example.org]", "[LOCATION|Berlin]", "[PERSON|Laura Becker]"]
OTHERS = [
    ("[PERSON|Lea Martin] lives in [LOCATION|London].", "[PERSON|Lea Martin] wohnt in [LOCATION|London].", "[PERSON|Lea Martin] habite à [LOCATION|Londres].", "[PERSON|Lea Martin] vive en [LOCATION|Londres]."),
    ("The meeting in [LOCATION|Madrid] is cancelled.", "Das Treffen in [LOCATION|Madrid] fällt aus.", "La réunion à [LOCATION|Madrid] est annulée.", "La reunión en [LOCATION|Madrid] se cancela."),
    ("Signed by [PERSON|Tom Keller].", "Unterschrieben von [PERSON|Tom Keller].", "Signé par [PERSON|Tom Keller].", "Firmado por [PERSON|Tom Keller]."),
    ("[PERSON|Ana López] works at [ORG|Nordwind GmbH].", "[PERSON|Ana López] arbeitet bei [ORG|Nordwind GmbH].", "[PERSON|Ana López] travaille chez [ORG|Nordwind GmbH].", "[PERSON|Ana López] trabaja en [ORG|Nordwind GmbH]."),
    ("Contact [PERSON|Marie Dupont] at [EMAIL|m@example.org].", "Kontaktieren Sie [PERSON|Marie Dupont] unter [EMAIL|m@example.org].", "Contactez [PERSON|Marie Dupont] à [EMAIL|m@example.org].", "Contacta con [PERSON|Marie Dupont] en [EMAIL|m@example.org]."),
    ("📧 From [EMAIL|a@example.org] to [EMAIL|b@example.org]", "📧 Von [EMAIL|a@example.org] an [EMAIL|b@example.org]", "📧 De [EMAIL|a@example.org] à [EMAIL|b@example.org]", "📧 De [EMAIL|a@example.org] a [EMAIL|b@example.org]"),
    ("[ORG|Microsoft] released an update.", "[ORG|Microsoft] hat ein Update veröffentlicht.", "[ORG|Microsoft] a publié une mise à jour.", "[ORG|Microsoft] publicó una actualización."),
    ("Please cancel my order.", "Bitte storniere meine Bestellung.", "Annulez ma commande.", "Cancela mi pedido."),
    ("The blue door is open.", "Die blaue Tür ist offen.", "La porte bleue est ouverte.", "La puerta azul está abierta."),
]


def samples(lang):
    index = LANGS.index(lang)
    rows = [r[index] + " " + t for r, t in zip(ROWS, TARGETS)] + [r[index] for r in OTHERS]
    for row in rows:
        gold, text, cursor = set(), "", 0
        for match in re.finditer(r"\[(\w+)\|([^\]]+)\]", row):
            text += row[cursor:match.start()]
            gold.add((match[1], len(text), len(text) + len(match[2])))
            text += match[2]
            cursor = match.end()
        yield text + row[cursor:], gold
