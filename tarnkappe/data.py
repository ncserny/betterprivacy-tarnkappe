"""Synthetic training data for the PII tagger (English and German; French and Spanish on request).

Every example is (text, [(start, end, label), ...]) with character offsets.
Entity values and templates are split into disjoint train / test pools so the
evaluation measures generalisation to unseen names, companies, streets and
unseen sentence patterns, not memorisation.

French and Spanish are opt-in (langs=ALL_LANGS) so that the shipped English/German model's
training data stays reproducible until the tagger is retrained with French and Spanish vectors.
"""
import os
import random
import re
import unicodedata
import zlib

from faker import Faker

# fine-grained labels produced by the generator
LABELS = ["FIRST_NAME", "LAST_NAME", "EMAIL", "PHONE", "COMPANY", "STREET", "ZIP", "CITY", "COUNTRY"]
# what the model is trained to predict (first/last name is split afterwards by rule)
COARSE = {"FIRST_NAME": "PERSON", "LAST_NAME": "PERSON", "COMPANY": "ORG", "CITY": "LOCATION",
          "COUNTRY": "LOCATION", "STREET": "STREET", "ZIP": "ZIP", "EMAIL": "EMAIL", "PHONE": "PHONE"}
# extra locales used only as a source of more varied personal names
NAME_LOCALES = ["fr_FR", "es_ES", "it_IT", "tr_TR", "pl_PL", "nl_NL", "pt_BR", "sv_SE", "en_IN",
                "cs_CZ", "da_DK", "fi_FI", "hr_HR", "ro_RO", "en_NG"]


def coarsen(text, spans):
    """Fine spans -> model spans; 'First Last' separated by one space becomes one PERSON."""
    out = []
    for a, b, lab in sorted(spans):
        c = COARSE[lab]
        if (out and c == "PERSON" and out[-1][2] == "PERSON" and lab == "LAST_NAME"
                and out[-1][3] == "FIRST_NAME" and text[out[-1][1]:a] == " "):
            out[-1] = (out[-1][0], b, "PERSON", lab)
        elif (out and c == "PERSON" and out[-1][2] == "PERSON" and lab == "FIRST_NAME" and out[-1][3] == "LAST_NAME"
              and text[out[-1][1]:a] == " " and text[out[-1][0]:out[-1][1]].isupper()):
            out[-1] = (out[-1][0], b, "PERSON", lab)        # "DUPONT Marie": surname first, in capitals
        elif out and c == "STREET" and out[-1][2] == "STREET" and text[out[-1][1]:a] in (" ", ", "):
            out[-1] = (out[-1][0], b, "STREET", lab)
        else:
            out.append((a, b, c, lab))
    return [(a, b, c) for a, b, c, _ in out]

# Common French and Spanish (incl. Catalan, Basque, Galician) first names that Faker's lists lack, for the runtime's
# first-name list (model/first_names.txt, built by train.py). Accent-free spellings are added by first_names_extra().
FIRST_NAMES_EXTRA = """
raphaël maël sacha mathis clément maxime romain quentin baptiste kévin jérémy mickaël hervé didier lucien ambre léna léa
sandrine mélanie maëlys lou solène héloïse timothée gaspard augustin côme églantine anaïs laëtitia gaëlle maëlle gwenaëlle
noémie apolline clémence ophélie séverine ghislaine yann loïc gaël erwan ewen killian dylan anthony jordan loane lilou
louna nolan kylian evan esteban matéo timéo noé eliott aurélien cédric jérôme grégory ludovic régis josiane ginette
jean-pierre jean-paul jean-marc jean-luc jean-claude jean-françois jean-baptiste jean-michel jean-louis marie-claire
marie-christine marie-france marie-hélène marie-laure marie-pierre anne-marie anne-sophie pierre-yves
unai pau oriol ainhoa aitana ander asier eneko gorka iñaki joseba koldo mikel xabier ibai oier nahia uxue amaia irati
garazi leire nerea idoia arantxa edurne itziar maialen jordi arnau biel nil pol roger quim xavi montse neus mireia
meritxell núria roser laia aina júlia berta queralt xoán brais uxía antía iria noelia rocío consuelo amparo
encarnación milagros soledad trinidad asunción paloma estíbaliz yolanda vanesa ismael óscar rodrigo nacho chema
paco pepe lola charo maite marisa marisol maribel josé-luis josé-antonio josé-manuel juan-carlos maría-josé maría-jesús
""".split()


def first_names_extra():
    plain = lambda w: unicodedata.normalize("NFKD", w).encode("ascii", "ignore").decode()
    return set(FIRST_NAMES_EXTRA) | {plain(w) for w in FIRST_NAMES_EXTRA}


# French covers France, French-speaking Switzerland and Belgium ("fr_BE" is our own BelgianFaker below: Faker's fr_BE
# writes English street names and US phone numbers).
LOCALES = {"en": ["en_US", "en_GB"], "de": ["de_DE", "de_AT"], "fr": ["fr_FR", "fr_CH", "fr_BE"], "es": ["es_ES"]}


class BelgianFaker:
    """French-speaking Belgium: towns, postcodes and surnames from Faker's nl_BE (which has real Belgian towns,
    Walloon ones included), first names from fr_FR, French street names with Belgian box numbers ("bte 3"),
    Belgian company forms and phone numbers."""
    STREET_TYPES = ["Rue", "Rue", "Rue", "Avenue", "Avenue", "Chaussée", "Boulevard", "Place", "Drève", "Clos", "Square",
                    "Allée", "Chemin", "Quai", "Galerie"]
    FORMS = ["SRL", "SRL", "SA", "SPRL", "SC", "SCRL", "ASBL", "SNC", "SComm"]

    def __init__(self):
        self.fr, self.nl = Faker("fr_FR"), Faker("nl_BE")

    def seed_instance(self, seed):
        self.fr.seed_instance(seed)
        self.nl.seed_instance(seed + 1)
        self.rng = random.Random(seed + 2)

    def first_name(self):
        return self.fr.first_name() if self.rng.random() < 0.8 else self.nl.first_name()

    def last_name(self):
        return self.fr.last_name() if self.rng.random() < 0.45 else self.nl.last_name()

    def city(self):
        return self.nl.city()

    def postcode(self):
        return self.nl.postcode()

    def street_name(self):
        r = self.rng
        typ = r.choice(self.STREET_TYPES)
        k = r.random()
        if k < 0.45:                                    # a person: "Rue Charles Dupont", "Avenue Dupont"
            name = self.fr.last_name() if r.random() < 0.5 else self.fr.first_name() + " " + self.fr.last_name()
            return f"{typ} {name}"
        if k < 0.75:                                    # a town: "Chaussée de Namur"
            town = self.nl.city() if r.random() < 0.6 else r.choice(["Namur", "Mons", "Bruxelles", "Liège", "Waterloo",
                                                                     "Louvain", "Charleroi", "Wavre", "Tervuren"])
            return f"{typ} de {town}"
        return f"{typ} {r.choice(['de la Loi', 'de la Station', 'de l’Église', 'de la Gare', 'de la Croix', 'du Fer', 'de l’Industrie', 'de la Chapelle', 'des Combattants', 'du Moulin', 'des Champs', 'du Parc', 'des Alliés'])}"

    def street_address(self):
        r = self.rng
        addr = f"{self.street_name()} {r.randint(1, 250)}{r.choice(['', '', '', 'A', 'B'])}"
        if r.random() < 0.25:
            addr += r.choice([" bte ", " boîte ", "/", " bt "]) + str(r.randint(1, 40))
        return addr

    def company(self):
        r = self.rng
        base = r.choice([self.last_name(), f"{self.last_name()}-{self.last_name()}", self.nl.company().split()[0]])
        return f"{base} {r.choice(self.FORMS)}"

    def phone_number(self):
        r = self.rng
        d = lambda n: "".join(str(r.randint(0, 9)) for _ in range(n))
        return r.choice([f"02 {d(3)} {d(2)} {d(2)}", f"0{r.choice('4567')}{d(1)} {d(2)} {d(2)} {d(2)}",
                         f"04{r.choice('6789')}{d(1)} {d(2)} {d(2)} {d(2)}", f"+32 {d(1)} {d(3)} {d(2)} {d(2)}",
                         f"+32 4{r.choice('6789')}{d(1)} {d(2)} {d(2)} {d(2)}", f"0{d(1)}/{d(3)}.{d(2)}.{d(2)}",
                         f"04{d(2)}/{d(2)}.{d(2)}.{d(2)}", f"0032 {d(1)} {d(3)} {d(2)} {d(2)}"])


def _faker(loc):
    return BelgianFaker() if loc == "fr_BE" else Faker(loc)
DEFAULT_LANGS = ("en", "de")              # what the shipped model was trained on
ALL_LANGS = ("en", "de", "fr", "es")


def _is_test(value: str) -> bool:
    """Deterministic 80/20 split of entity values by hash."""
    return zlib.crc32(value.lower().encode()) % 5 == 0


# --------------------------------------------------------------------------
# Templates. {slot} placeholders; PII slots are labelled, the rest are not.
# --------------------------------------------------------------------------
EN = [
    "Hi {first}, thanks for your message.",
    "Hello {first} {last}, your order {num} has shipped.",
    "Dear Mr. {last}, we received your request on {weekday}.",
    "Dear Ms {last},",
    "My name is {first} {last} and I work at {company}.",
    "I'm {first} from {company}, nice to meet you.",
    "Please contact {first} {last} at {email} or call {phone}.",
    "You can reach me at {email}.",
    "My email is {email} and my phone number is {phone}.",
    "Call me on {phone} after 5pm.",
    "Phone: {phone}",
    "Email: {email}",
    "Tel. {phone} | {email}",
    "Ship it to {street}, {city} {zip}.",
    "Our office is located at {street}, {zip} {city}.",
    "I live at {street} in {city}.",
    "Billing address: {first} {last}, {street}, {city}, {zip}",
    "{first} {last}\n{company}\n{street}\n{city} {zip}",
    "Best regards,\n{first} {last}\n{company}",
    "Kind regards, {first}",
    "Thanks,\n{first} {last} | {company} | {phone}",
    "{first} {last} ({email}) joined the call.",
    "The invoice from {company} is overdue by {num} days.",
    "{company} announced a partnership with {company2} on {weekday}.",
    "We signed the contract with {company} last {weekday}.",
    "I spoke to {first} yesterday about the {product} rollout.",
    "{last}, {first} - employee id {num}",
    "Customer {first} {last} from {city} complained about {product}.",
    "Can you forward this to {first} {last}? Her address is {email}.",
    "Name: {first} {last}\nCompany: {company}\nPhone: {phone}\nEmail: {email}",
    "Name: {first}\nSurname: {last}\nCity: {city}\nZip: {zip}",
    "{first} moved from {city} to {city2} last year.",
    "hey its {first}, new number is {phone}",
    "Send the documents to {company}, {street}, {zip} {city}.",
    "According to {first} {last}, CEO of {company}, revenue grew {num} percent.",
    "Dr. {last} will see you on {weekday} at {num} o'clock.",
    "cc {first} {last} <{email}>",
    "From: {first} {last} <{email}>\nTo: {email2}",
    "{first}'s flight to {city} lands at {num}.",
    "I am writing on behalf of my client, {first} {last}, residing at {street}, {city}.",
    "Meeting with {last} and {last2} from {company} moved to {weekday}.",
    "If you have questions, contact our support team at {company}: {phone}.",
    "{first} {last}, {city}",
    "Please update my surname to {last}.",
    "The package for {first} {last} was returned to {company}.",
    "user {email} reset their password {num} times",
    "Mrs. {last} called from {phone} regarding her {product}.",
    "Our mailing address is {company}, {street}, {city}, {zip}.",
    # negatives: no PII at all
    "The {product} update will be released on {weekday}.",
    "Please restart the {product} server and check the logs.",
    "Total amount due: {amount}. Payment is due within {num} days.",
    "The meeting is on {weekday} in {month}.",
    "Thank you for your patience. We will get back to you shortly.",
    "Error {num}: connection timed out after {num} seconds.",
    "I love the new {product}, it works great with {product2}.",
    "Order {num} contains {num} items worth {amount}.",
    "Version {num}.{num} fixes the login bug.",
    "We ship to {country} and {country2} within {num} business days.",
    "Open the Settings page, then click Save.",
    "The quarterly report is attached. Let me know what you think.",
]

DE = [
    "Hallo {first}, danke für deine Nachricht.",
    "Guten Tag Herr {last}, Ihre Bestellung {num} wurde versendet.",
    "Sehr geehrte Frau {last},",
    "Sehr geehrter Herr Dr. {last}, wir haben Ihre Anfrage am {weekday} erhalten.",
    "Mein Name ist {first} {last} und ich arbeite bei {company}.",
    "Ich bin {first} von der {company}.",
    "Bitte kontaktieren Sie {first} {last} unter {email} oder telefonisch unter {phone}.",
    "Sie erreichen mich unter {email}.",
    "Meine E-Mail-Adresse lautet {email}, meine Telefonnummer ist {phone}.",
    "Rufen Sie mich bitte unter {phone} zurück.",
    "Tel.: {phone}",
    "E-Mail: {email}",
    "Telefon {phone} | {email}",
    "Bitte liefern Sie an {street}, {zip} {city}.",
    "Unser Büro befindet sich in der {street} in {zip} {city}.",
    "Ich wohne in der {street} in {city}.",
    "Rechnungsadresse: {first} {last}, {street}, {zip} {city}",
    "{first} {last}\n{company}\n{street}\n{zip} {city}",
    "Mit freundlichen Grüßen\n{first} {last}\n{company}",
    "Viele Grüße, {first}",
    "LG {first}",
    "Danke,\n{first} {last} | {company} | {phone}",
    "{first} {last} ({email}) hat am Termin teilgenommen.",
    "Die Rechnung der {company} ist seit {num} Tagen überfällig.",
    "Die {company} hat am {weekday} eine Partnerschaft mit {company2} bekannt gegeben.",
    "Wir haben den Vertrag mit {company} letzten {weekday} unterschrieben.",
    "Ich habe gestern mit {first} über die Einführung von {product} gesprochen.",
    "{last}, {first} - Personalnummer {num}",
    "Der Kunde {first} {last} aus {city} hat sich über {product} beschwert.",
    "Kannst du das an {first} {last} weiterleiten? Ihre Adresse ist {email}.",
    "Name: {first} {last}\nFirma: {company}\nTelefon: {phone}\nE-Mail: {email}",
    "Vorname: {first}\nNachname: {last}\nOrt: {city}\nPLZ: {zip}",
    "{first} ist letztes Jahr von {city} nach {city2} gezogen.",
    "hi hier ist {first}, meine neue nummer ist {phone}",
    "Senden Sie die Unterlagen an {company}, {street}, {zip} {city}.",
    "Laut {first} {last}, Geschäftsführer der {company}, stieg der Umsatz um {num} Prozent.",
    "Frau Dr. {last} erwartet Sie am {weekday} um {num} Uhr.",
    "Von: {first} {last} <{email}>\nAn: {email2}",
    "Ich schreibe im Namen meines Mandanten {first} {last}, wohnhaft in der {street}, {city}.",
    "Der Termin mit Herrn {last} und Frau {last2} von {company} wurde auf {weekday} verschoben.",
    "Bei Fragen wenden Sie sich an unseren Support bei {company}: {phone}.",
    "Bitte ändern Sie meinen Nachnamen in {last}.",
    "Das Paket für {first} {last} ging an {company} zurück.",
    "Benutzer {email} hat das Passwort {num} Mal zurückgesetzt",
    "Frau {last} hat von {phone} aus wegen ihres {product} angerufen.",
    "Unsere Postanschrift lautet {company}, {street}, {zip} {city}.",
    "Herr {last} wohnt jetzt in {city}.",
    # negatives
    "Das Update für {product} erscheint am {weekday}.",
    "Bitte starten Sie den {product} Server neu und prüfen Sie die Logs.",
    "Gesamtbetrag: {amount}. Zahlbar innerhalb von {num} Tagen.",
    "Die Besprechung findet am {weekday} im {month} statt.",
    "Vielen Dank für Ihre Geduld. Wir melden uns in Kürze bei Ihnen.",
    "Fehler {num}: Zeitüberschreitung nach {num} Sekunden.",
    "Die Bestellung {num} enthält {num} Artikel im Wert von {amount}.",
    "Version {num}.{num} behebt den Fehler bei der Anmeldung.",
    "Wir liefern innerhalb von {num} Werktagen nach {country} und {country2}.",
    "Öffnen Sie die Einstellungen und klicken Sie auf Speichern.",
    "Der Quartalsbericht ist angehängt. Sag mir, was du davon hältst.",
    "Die Rechnung und der Lieferschein liegen dem Paket bei.",
]

# short, varied frames: the same entity in many different contexts
EN += [
    "Regards, {first}", "Cheers, {first}", "Thanks {first}!", "Thank you, {first} {last}.", "Sincerely,\n{first} {last}",
    "{first} here.", "This is {first} {last} speaking.", "{first} said the {product} build is broken.",
    "Did {first} reply yet?", "Ask {first} or {first2}.", "{first} and {first2} are on vacation until {weekday}.",
    "I met {first} {last} at the conference in {city}.", "{first} {last} wrote:", "Posted by {first} {last} on {weekday}",
    "@{first} can you check this?", "Written by {first} {last}", "Author: {first} {last}", "Contact person: {first} {last}",
    "Owner: {last}", "Signed, {first} {last}, {company}", "Mr {last} is not available.", "Prof. {last} teaches in {city}.",
    "{first} works for {company}.", "She joined {company} in {month}.", "He left {company} after {num} years.",
    "{company} is hiring.", "{company} was founded in {city}.", "Our supplier, {company}, raised prices.",
    "I ordered it from {company}.", "Employer: {company}", "Vendor: {company}", "Thanks for choosing {company}!",
    "The team at {company} will contact you.", "{company} and {company2} merged.", "A spokesperson for {company} declined to comment.",
    "{first} {last} of {company} said so.", "Reviewed by {last} ({company}).",
    "Address: {street}, {city}", "Delivery to {street}.", "He lives in {city}.", "Greetings from {city}!",
    "They opened a store at {street} in {city}.", "{zip} {city}", "Postcode {zip}", "The event takes place in {city} on {weekday}.",
    "Mobile: {phone}", "Fax {phone}", "WhatsApp me at {phone}", "My number: {phone}", "text {phone} if you are late",
    "Write to {email}", "Contact: {email}", "{email} is my new address", "Reply to {email} by {weekday}.",
    "I bought {num} licenses of {product} for {amount}.", "See you on {weekday}!", "Happy to help.", "Sounds good, thanks.",
    "The {product} team shipped version {num}.", "Is {product} down again?", "No worries, take your time.",
    "Great news about the launch in {country}.", "Let's talk on {weekday} morning.", "Invoice {num} attached.",
]

DE += [
    "Gruß, {first}", "Beste Grüße\n{first} {last}", "Danke {first}!", "Vielen Dank, {first} {last}.", "Herzliche Grüße\n{first}",
    "Hier ist {first}.", "{first} {last} am Apparat.", "{first} sagt, der {product} Build ist kaputt.",
    "Hat {first} schon geantwortet?", "Frag {first} oder {first2}.", "{first} und {first2} sind bis {weekday} im Urlaub.",
    "Ich habe {first} {last} auf der Messe in {city} getroffen.", "{first} {last} schrieb:", "Verfasst von {first} {last} am {weekday}",
    "@{first} kannst du das prüfen?", "Autor: {first} {last}", "Ansprechpartner: {first} {last}", "Ansprechpartnerin: Frau {last}",
    "Inhaber: {first} {last}", "Geschäftsführer: {first} {last}", "Herr {last} ist nicht erreichbar.", "Prof. {last} lehrt in {city}.",
    "{first} arbeitet bei {company}.", "Sie ist seit {month} bei {company}.", "Er hat {company} nach {num} Jahren verlassen.",
    "{company} stellt ein.", "{company} wurde in {city} gegründet.", "Unser Lieferant, die {company}, hat die Preise erhöht.",
    "Ich habe es bei {company} bestellt.", "Arbeitgeber: {company}", "Lieferant: {company}", "Danke, dass Sie sich für {company} entschieden haben!",
    "Das Team von {company} meldet sich bei Ihnen.", "{company} und {company2} haben fusioniert.", "Ein Sprecher der {company} wollte sich nicht äußern.",
    "{first} {last} von {company} hat das bestätigt.", "Geprüft von {last} ({company}).", "Impressum\n{company}\n{street}\n{zip} {city}",
    "Adresse: {street}, {city}", "Lieferung an {street}.", "Er wohnt in {city}.", "Grüße aus {city}!",
    "Sie haben ein Geschäft in der {street} in {city} eröffnet.", "{zip} {city}", "PLZ {zip}", "Die Veranstaltung findet am {weekday} in {city} statt.",
    "Mobil: {phone}", "Fax {phone}", "Schreib mir per WhatsApp an {phone}", "Meine Nummer: {phone}", "ruf {phone} an wenn du später kommst",
    "Schreiben Sie an {email}", "Kontakt: {email}", "{email} ist meine neue Adresse", "Antwort bitte bis {weekday} an {email}.",
    "Ich habe {num} Lizenzen von {product} für {amount} gekauft.", "Bis {weekday}!", "Gerne.", "Klingt gut, danke.",
    "Das {product} Team hat Version {num} veröffentlicht.", "Ist {product} schon wieder down?", "Kein Problem, lass dir Zeit.",
    "Gute Nachrichten zum Start in {country}.", "Lass uns {weekday} früh telefonieren.", "Rechnung {num} im Anhang.",
]

FR = [
    "Bonjour {first}, merci pour votre message.",
    "Bonjour Monsieur {last}, votre commande {num} a été expédiée.",
    "Madame {last},",
    "Chère Madame {last}, nous avons bien reçu votre demande {weekday}.",
    "Je m'appelle {first} {last} et je travaille chez {company}.",
    "Je suis {first}, de la société {company}.",
    "Merci de contacter {first} {last} à l'adresse {email} ou au {phone}.",
    "Vous pouvez me joindre à {email}.",
    "Mon adresse e-mail est {email} et mon numéro de téléphone est le {phone}.",
    "Rappelez-moi au {phone} après 17 h.",
    "Tél. : {phone}",
    "Courriel : {email}",
    "Tél. {phone} | {email}",
    "Merci de livrer au {street}, {zip} {city}.",
    "Nos bureaux se trouvent au {street}, {zip} {city}.",
    "J'habite {street} à {city}.",
    "Adresse de facturation : {first} {last}, {street}, {zip} {city}",
    "{first} {last}\n{company}\n{street}\n{zip} {city}",
    "Cordialement,\n{first} {last}\n{company}",
    "Bien à vous, {first}",
    "Bises, {first}",
    "Merci,\n{first} {last} | {company} | {phone}",
    "{first} {last} ({email}) a rejoint la réunion.",
    "La facture de {company} est en retard de {num} jours.",
    "{company} a annoncé un partenariat avec {company2} {weekday}.",
    "Nous avons signé le contrat avec {company} {weekday} dernier.",
    "J'ai parlé hier avec {first} du déploiement de {product}.",
    "{last}, {first} - matricule {num}",
    "Le client {first} {last}, de {city}, s'est plaint de {product}.",
    "Tu peux transférer ça à {first} {last} ? Son adresse est {email}.",
    "Nom : {last}\nPrénom : {first}\nSociété : {company}\nTéléphone : {phone}\nE-mail : {email}",
    "Prénom : {first}\nNom : {last}\nVille : {city}\nCode postal : {zip}",
    "{first} a déménagé de {city} à {city2} l'année dernière.",
    "salut c'est {first}, mon nouveau numéro c'est le {phone}",
    "Envoyez les documents à {company}, {street}, {zip} {city}.",
    "Selon {first} {last}, directeur général de {company}, le chiffre d'affaires a progressé de {num} %.",
    "Le docteur {last} vous recevra {weekday} à {num} h.",
    "De : {first} {last} <{email}>\nÀ : {email2}",
    "J'écris au nom de mon client, M. {first} {last}, demeurant {street}, {city}.",
    "La réunion avec M. {last} et Mme {last2} de {company} est reportée à {weekday}.",
    "Pour toute question, contactez le service client de {company} au {phone}.",
    "Merci de changer mon nom de famille en {last}.",
    "Le colis de {first} {last} a été retourné à {company}.",
    "L'utilisateur {email} a réinitialisé son mot de passe {num} fois",
    "Mme {last} a appelé du {phone} au sujet de son {product}.",
    "Mentions légales\n{company}\n{street}\n{zip} {city}\nDirecteur de la publication : {first} {last}",
    "M. {last} habite maintenant à {city}.",
    # negatives
    "La mise à jour de {product} sortira {weekday}.",
    "Merci de redémarrer le serveur {product} et de vérifier les logs.",
    "Montant total : {amount}. Paiement sous {num} jours.",
    "La réunion a lieu {weekday} en {month}.",
    "Merci de votre patience. Nous revenons vers vous rapidement.",
    "Erreur {num} : délai de connexion dépassé après {num} secondes.",
    "La commande {num} contient {num} articles pour {amount}.",
    "La version {num}.{num} corrige le problème de connexion.",
    "Nous livrons en {country} et en {country2} sous {num} jours ouvrés.",
    "Ouvrez les Paramètres, puis cliquez sur Enregistrer.",
    "Le rapport trimestriel est en pièce jointe. Dites-moi ce que vous en pensez.",
]
FR += [
    "Merci {first} !", "Bonne journée, {first}", "Merci beaucoup, {first} {last}.", "Salutations distinguées,\n{first} {last}",
    "C'est {first}.", "{first} dit que le build de {product} est cassé.", "{first} a déjà répondu ?",
    "Demande à {first} ou à {first2}.", "{first} et {first2} sont en congés jusqu'à {weekday}.",
    "J'ai rencontré {first} {last} au salon de {city}.", "{first} {last} a écrit :", "Publié par {first} {last} le {weekday}",
    "@{first} tu peux vérifier ?", "Auteur : {first} {last}", "Contact : {first} {last}", "Interlocutrice : Mme {last}",
    "Gérant : {first} {last}", "Président : {first} {last}", "M. {last} n'est pas disponible.", "Le professeur {last} enseigne à {city}.",
    "{first} travaille chez {company}.", "Elle a rejoint {company} en {month}.", "Il a quitté {company} après {num} ans.",
    "{company} recrute.", "{company} a été fondée à {city}.", "Notre fournisseur, {company}, a augmenté ses prix.",
    "Je l'ai commandé chez {company}.", "Employeur : {company}", "Fournisseur : {company}", "Merci d'avoir choisi {company} !",
    "L'équipe de {company} vous contactera.", "{company} et {company2} ont fusionné.", "Un porte-parole de {company} n'a pas souhaité commenter.",
    "{first} {last}, fondateur de {company}, l'a confirmé.", "Relu par {last} ({company}).",
    "Adresse : {street}, {city}", "Livraison au {street}.", "Il habite à {city}.", "Bons baisers de {city} !",
    "Ils ont ouvert une boutique au {street} à {city}.", "{zip} {city}", "Code postal {zip}", "L'événement a lieu à {city} {weekday}.",
    "Portable : {phone}", "Fax {phone}", "Écris-moi sur WhatsApp au {phone}", "Mon numéro : {phone}", "appelle le {phone} si tu es en retard",
    "Écrivez à {email}", "Contact : {email}", "{email} est ma nouvelle adresse", "Répondez à {email} avant {weekday}.",
    "J'ai acheté {num} licences {product} pour {amount}.", "À {weekday} !", "Avec plaisir.", "Ça marche, merci.",
    "L'équipe {product} a publié la version {num}.", "{product} est encore en panne ?", "Pas de souci, prends ton temps.",
    "Bonne nouvelle pour le lancement en {country}.", "On s'appelle {weekday} matin.", "Facture {num} en pièce jointe.",
]
# legal notices and professional pages: France, Switzerland (IDE/UID), Belgium (numéro d'entreprise / BCE)
FR += [
    "Siège social : {street}, {zip} {city}",
    "Éditeur du site : {company}, {street}, {zip} {city}. Directeur de la publication : {first} {last}.",
    "Responsable de la publication : M. {first} {last}",
    "{company}, société au capital de {num} €, RCS {city} {num}",
    "Numéro d'entreprise : BE 0{num}.{num}.{num}\n{company}\n{street}\n{zip} {city}",
    "IDE : CHE-{num}.{num}.{num}\n{company}\n{street}\n{zip} {city}",
    "{first} {last}, avocat au barreau de {city}\n{street}, {zip} {city}\nTél. {phone}",
    "Associé gérant : {first} {last}",
    "Me {last} vous reçoit sur rendez-vous au {street}, {zip} {city}.",
    "{first} {last}\nAdministratrice déléguée\n{company}",
    "Contact presse : {first} {last} – {phone} – {email}",
    "Hébergeur : {company}, {street}, {zip} {city}",
    "Notre équipe\n{first} {last}\nFondateur\n{first2} {last2}\nResponsable commerciale",
    "Conseil d'administration\n{LAST} {first}, président\n{first2} {last2}, trésorière",
    "{LAST} {first}\nAdministratrice\n{company}",
    "Maître {first} {LAST}\nAvocat\n{street}\n{zip} {city}",
]

ES = [
    "Hola {first}, gracias por tu mensaje.",
    "Estimado Sr. {last}, su pedido {num} ha sido enviado.",
    "Estimada Sra. {last}:",
    "Estimado señor {last}, hemos recibido su solicitud el {weekday}.",
    "Me llamo {first} {last} y trabajo en {company}.",
    "Soy {first}, de {company}, encantada de conocerte.",
    "Por favor, contacte con {first} {last} en {email} o llame al {phone}.",
    "Puede escribirme a {email}.",
    "Mi correo es {email} y mi teléfono es el {phone}.",
    "Llámame al {phone} después de las cinco.",
    "Tel.: {phone}",
    "Correo electrónico: {email}",
    "Tlf. {phone} | {email}",
    "Envíelo a {street}, {zip} {city}.",
    "Nuestra oficina está en {street}, {zip} {city}.",
    "Vivo en {street}, en {city}.",
    "Dirección de facturación: {first} {last}, {street}, {zip} {city}",
    "{first} {last}\n{company}\n{street}\n{zip} {city}",
    "Saludos cordiales,\n{first} {last}\n{company}",
    "Un saludo, {first}",
    "Besos, {first}",
    "Gracias,\n{first} {last} | {company} | {phone}",
    "{first} {last} ({email}) se ha unido a la llamada.",
    "La factura de {company} lleva {num} días vencida.",
    "{company} anunció el {weekday} una alianza con {company2}.",
    "Firmamos el contrato con {company} el {weekday} pasado.",
    "Ayer hablé con {first} sobre el despliegue de {product}.",
    "{last}, {first} - n.º de empleado {num}",
    "El cliente {first} {last}, de {city}, se quejó de {product}.",
    "¿Puedes reenviarle esto a {first} {last}? Su dirección es {email}.",
    "Nombre: {first}\nApellidos: {last}\nEmpresa: {company}\nTeléfono: {phone}\nEmail: {email}",
    "Nombre: {first}\nApellidos: {last}\nLocalidad: {city}\nC.P.: {zip}",
    "{first} se mudó de {city} a {city2} el año pasado.",
    "hola soy {first}, mi nuevo número es {phone}",
    "Envíe la documentación a {company}, {street}, {zip} {city}.",
    "Según {first} {last}, consejero delegado de {company}, la facturación creció un {num} %.",
    "La doctora {last} le atenderá el {weekday} a las {num}.",
    "De: {first} {last} <{email}>\nPara: {email2}",
    "Le escribo en nombre de mi cliente, D. {first} {last}, con domicilio en {street}, {city}.",
    "La reunión con el Sr. {last} y la Sra. {last2} de {company} se ha movido al {weekday}.",
    "Si tiene dudas, llame al servicio de atención al cliente de {company}: {phone}.",
    "Por favor, cambien mi apellido a {last}.",
    "El paquete de {first} {last} fue devuelto a {company}.",
    "El usuario {email} restableció su contraseña {num} veces",
    "La Sra. {last} llamó desde el {phone} por su {product}.",
    "Aviso legal\n{company}\nCIF: B{num}\n{street}\n{zip} {city}",
    "Doña {first} {last} reside ahora en {city}.",
    # negatives
    "La actualización de {product} sale el {weekday}.",
    "Reinicie el servidor de {product} y revise los logs.",
    "Importe total: {amount}. Pago en {num} días.",
    "La reunión es el {weekday} de {month}.",
    "Gracias por su paciencia. Le responderemos en breve.",
    "Error {num}: se agotó el tiempo de conexión tras {num} segundos.",
    "El pedido {num} contiene {num} artículos por {amount}.",
    "La versión {num}.{num} corrige el fallo de inicio de sesión.",
    "Enviamos a {country} y {country2} en {num} días laborables.",
    "Abra Ajustes y pulse Guardar.",
    "Adjunto el informe trimestral. Dime qué te parece.",
]
ES += [
    "¡Gracias, {first}!", "Saludos, {first}", "Muchas gracias, {first} {last}.", "Atentamente,\n{first} {last}",
    "Soy {first}.", "{first} dice que el build de {product} está roto.", "¿Ha contestado ya {first}?",
    "Pregúntale a {first} o a {first2}.", "{first} y {first2} están de vacaciones hasta el {weekday}.",
    "Conocí a {first} {last} en la feria de {city}.", "{first} {last} escribió:", "Publicado por {first} {last} el {weekday}",
    "@{first} ¿puedes revisarlo?", "Autor: {first} {last}", "Persona de contacto: {first} {last}", "Contacto: Sra. {last}",
    "Administrador único: {first} {last}", "Fundadora: {first} {last}", "El Sr. {last} no está disponible.", "El profesor {last} da clase en {city}.",
    "{first} trabaja en {company}.", "Entró en {company} en {month}.", "Dejó {company} después de {num} años.",
    "{company} está contratando.", "{company} se fundó en {city}.", "Nuestro proveedor, {company}, ha subido los precios.",
    "Lo pedí a {company}.", "Empresa: {company}", "Proveedor: {company}", "¡Gracias por elegir {company}!",
    "El equipo de {company} se pondrá en contacto con usted.", "{company} y {company2} se han fusionado.", "Un portavoz de {company} declinó hacer comentarios.",
    "{first} {last}, fundador de {company}, lo confirmó.", "Revisado por {last} ({company}).",
    "Dirección: {street}, {city}", "Entrega en {street}.", "Vive en {city}.", "¡Saludos desde {city}!",
    "Abrieron una tienda en {street}, en {city}.", "{zip} {city}", "Código postal {zip}", "El evento es en {city} el {weekday}.",
    "Móvil: {phone}", "Fax {phone}", "Escríbeme por WhatsApp al {phone}", "Mi número: {phone}", "llama al {phone} si llegas tarde",
    "Escriba a {email}", "Contacto: {email}", "{email} es mi nueva dirección", "Responda a {email} antes del {weekday}.",
    "Compré {num} licencias de {product} por {amount}.", "¡Hasta el {weekday}!", "Con mucho gusto.", "Perfecto, gracias.",
    "El equipo de {product} publicó la versión {num}.", "¿Otra vez está caído {product}?", "Tranquilo, tómate tu tiempo.",
    "Buenas noticias sobre el lanzamiento en {country}.", "Hablamos el {weekday} por la mañana.", "Adjunto la factura {num}.",
]
# legal notices and professional pages
ES += [
    "Titular: {first} {last}\nDomicilio: {street}, {zip} {city}\nCorreo electrónico: {email}",
    "En cumplimiento de la LSSI, le informamos de que {company}, con domicilio en {street}, {zip} {city}, es titular de este sitio web.",
    "Inscrita en el Registro Mercantil de {city}, tomo {num}, folio {num}, hoja {num}.",
    "Responsable del tratamiento: {company}. Contacto: {email}",
    "Administrador único: D. {first} {last}",
    "{first} {last}, abogada colegiada en {city}\n{street}, {zip} {city}\nTel. {phone}",
    "Nuestro equipo\n{first} {last}\nSocio fundador\n{first2} {last2}\nDirectora comercial",
    "Contacto de prensa: {first} {last} | {phone} | {email}",
    "Oficina central: {street} (planta {num}), {zip} {city}",
]
TEMPLATES = {"en": EN, "de": DE, "fr": FR, "es": ES}

PRODUCTS = ["Windows", "Excel", "Slack", "Outlook", "Photoshop", "Android", "Chrome", "Firefox",
            "Linux", "Kubernetes", "Postgres", "Jira", "Notion", "Teams", "Zoom", "Docker",
            "Python", "Salesforce", "WordPress", "iPhone", "Premium Plan", "Dashboard", "Router"]
WEEKDAYS = {"en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
            "de": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
            "fr": ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"],
            "es": ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]}
MONTHS = {"en": ["January", "February", "March", "April", "May", "June", "July", "August",
                 "September", "October", "November", "December"],
          "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
                 "September", "Oktober", "November", "Dezember"],
          "fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
                 "septembre", "octobre", "novembre", "décembre"],
          "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                 "septiembre", "octubre", "noviembre", "diciembre"]}
COUNTRIES = {"en": ["Germany", "France", "Spain", "Canada", "Japan", "Brazil", "Italy", "Austria", "Poland",
                    "Turkey", "India", "Mexico", "Norway", "Ireland", "Australia", "Switzerland"],
             "de": ["Deutschland", "Frankreich", "Spanien", "Kanada", "Japan", "Italien",
                    "Österreich", "Schweden", "Polen", "Türkei", "Indien", "Schweiz",
                    "Norwegen", "Irland", "Belgien", "Dänemark"],
             "fr": ["Allemagne", "Espagne", "Belgique", "Suisse", "Italie", "Canada", "Japon", "Brésil",
                    "Maroc", "Portugal", "Pologne", "Luxembourg", "Irlande", "Autriche", "Sénégal", "Tunisie"],
             "es": ["Alemania", "Francia", "Portugal", "Italia", "México", "Argentina", "Colombia", "Chile",
                    "Perú", "Japón", "Brasil", "Marruecos", "Reino Unido", "Suiza", "Austria", "Irlanda"]}
CO_SUFFIX = {"en": ["Inc.", "Inc", "LLC", "Ltd", "Ltd.", "Corp.", "Group", "Holdings", "Solutions",
                    "Technologies", "Labs", "Consulting", "Partners", "& Co."],
             "de": ["GmbH", "AG", "GmbH & Co. KG", "KG", "UG", "SE", "e.V.", "OHG", "Gruppe",
                    "Systeme", "Technik", "Consulting", "Holding"],
             "fr": ["SARL", "SAS", "SA", "EURL", "SASU", "SNC", "SCI", "S.A.S.", "Sàrl", "Sàrl", "SRL", "SPRL", "ASBL",
                    "SCRL", "Groupe",
                    "Conseil", "Industries", "et Associés", "& Fils"],
             "es": ["S.L.", "S.A.", "SL", "SA", "S.L.U.", "S.Coop.", "SLL", "Grupo", "Consultores",
                    "Servicios", "Asociados", "e Hijos", "y Cía."]}
SYL = ["no", "va", "tec", "ri", "lo", "da", "ta", "flex", "ex", "on", "ix", "sol", "ar", "ve", "ko",
       "mi", "nex", "zen", "qua", "lum", "cor", "bit", "sys", "net", "op", "ti", "al", "pha", "be",
       "ra", "med", "fin", "log", "en", "er", "gy", "tra", "ns", "port", "data", "soft", "hub"]
MAIL_DOMAINS = ["gmail.com", "yahoo.com", "outlook.com", "gmx.de", "web.de", "t-online.de",
                "hotmail.com", "icloud.com", "proton.me", "posteo.de", "mail.com", "aol.com"]
# extra providers per language, mixed in only for that language
MAIL_DOMAINS_LANG = {"fr": ["orange.fr", "free.fr", "laposte.net", "sfr.fr", "wanadoo.fr", "hotmail.fr", "yahoo.fr",
                            "bluewin.ch", "gmail.com", "outlook.fr"],
                     "es": ["hotmail.es", "yahoo.es", "telefonica.net", "movistar.es", "gmail.com", "outlook.es",
                            "orange.es", "ono.com"]}
# company website endings and generic mailbox names for French and Spanish
TLDS = {"fr": [".fr", ".com", ".ch", ".net", ".org"], "es": [".es", ".com", ".net", ".org", ".cat"]}
MAILBOXES = {"fr": ["contact", "info", "bonjour", "accueil", "commercial", "support"],
             "es": ["info", "contacto", "hola", "ventas", "administracion", "soporte"]}


def _tpl_is_test(t: str) -> bool:
    return zlib.crc32(t.encode()) % 6 == 0


class Generator:
    def __init__(self, split: str, seed: int = 0, templates: str = None, langs=DEFAULT_LANGS):
        """split: which entity pool. templates: which template pool (defaults to split).
        langs: languages to draw examples from, equally often (ALL_LANGS adds French and Spanish)."""
        assert split in ("train", "test")
        assert set(langs) <= set(LOCALES), f"unknown language in {langs}"
        self.langs = list(langs)
        self.test = split == "test"
        tpl_test = (templates or split) == "test"
        self.rng = random.Random(seed + (1000 if self.test else 0))
        self.fakers = {}
        for lang in self.langs:
            locs = LOCALES[lang]
            self.fakers[lang] = []
            for loc in locs:
                f = _faker(loc)
                f.seed_instance(seed + (1000 if self.test else 0))
                self.fakers[lang].append(f)
        self.name_fakers = []
        for loc in NAME_LOCALES:
            f = Faker(loc)
            f.seed_instance(seed + (1000 if self.test else 0))
            self.name_fakers.append(f)
        self.templates = {lang: [t for t in TEMPLATES[lang] if _tpl_is_test(t) == tpl_test] for lang in self.langs}

    # ---- value generators (rejection-sample into the right pool) ----
    def _pool(self, fn):
        for _ in range(200):
            v = fn()
            if _is_test(v) == self.test:
                return v
        return v

    def _brand(self):
        r = self.rng
        return "".join(r.choice(SYL) for _ in range(r.randint(2, 3))).capitalize()

    def company(self, lang, f):
        r = self.rng
        k = r.random()
        if k < 0.35:
            base = f.last_name() if r.random() < 0.6 else f.last_name() + " & " + f.last_name()
            name = f"{base} {r.choice(CO_SUFFIX[lang])}"
        elif k < 0.75:
            name = self._brand()
            if r.random() < 0.6:
                name += " " + r.choice(CO_SUFFIX[lang])
        else:
            name = f.company()
        return name

    def phone(self, lang):
        r = self.rng
        d = lambda n: "".join(str(r.randint(0, 9)) for _ in range(n))
        if lang == "de":
            fmts = [f"+49 {d(2)} {d(7)}", f"+49 {d(3)} {d(3)} {d(4)}", f"0{d(3)} {d(7)}",
                    f"0{d(3)}/{d(6)}", f"0{d(2)}-{d(8)}", f"+49{d(10)}", f"01{d(2)} {d(8)}",
                    f"(0{d(2)}) {d(4)}-{d(4)}", f"0049 {d(3)} {d(7)}", f"+43 {d(1)} {d(7)}"]
        elif lang == "fr":
            n = lambda: str(r.randint(1, 9))         # 0 + area/mobile digit + 8 digits, written in pairs
            fmts = [f"0{n()} {d(2)} {d(2)} {d(2)} {d(2)}", f"0{n()}.{d(2)}.{d(2)}.{d(2)}.{d(2)}", f"0{n()}{d(8)}",
                    f"+33 {n()} {d(2)} {d(2)} {d(2)} {d(2)}", f"+33 (0){n()} {d(2)} {d(2)} {d(2)} {d(2)}",
                    f"+33{n()}{d(8)}", f"0{n()}-{d(2)}-{d(2)}-{d(2)}-{d(2)}", f"0033 {n()} {d(2)} {d(2)} {d(2)} {d(2)}",
                    f"+41 {d(2)} {d(3)} {d(2)} {d(2)}", f"0{d(2)} {d(3)} {d(2)} {d(2)}",         # Swiss Romandy
                    f"+41 (0){d(2)} {d(3)} {d(2)} {d(2)}", f"07{r.choice('6789')} {d(3)} {d(2)} {d(2)}",
                    f"02 {d(3)} {d(2)} {d(2)}", f"04{r.choice('6789')}{d(1)} {d(2)} {d(2)} {d(2)}",        # Belgium
                    f"+32 {d(1)} {d(3)} {d(2)} {d(2)}", f"+32 4{r.choice('6789')}{d(1)} {d(2)} {d(2)} {d(2)}",
                    f"0{d(1)}/{d(3)}.{d(2)}.{d(2)}", f"0032 {d(2)} {d(2)} {d(2)} {d(2)}"]
        elif lang == "es":
            m = lambda: r.choice("6789")              # 9 digits, mobiles 6/7, landlines 8/9
            fmts = [f"{m()}{d(2)} {d(3)} {d(3)}", f"+34 {m()}{d(2)} {d(3)} {d(3)}", f"+34 {m()}{d(8)}",
                    f"{m()}{d(1)} {d(3)} {d(2)} {d(2)}", f"{m()}{d(2)} {d(2)} {d(2)} {d(2)}", f"{m()}{d(8)}",
                    f"0034 {m()}{d(2)} {d(3)} {d(3)}", f"+34 {m()}{d(1)} {d(3)} {d(2)} {d(2)}",
                    f"(+34) {m()}{d(2)} {d(3)} {d(3)}", f"{m()}{d(2)}-{d(3)}-{d(3)}"]
        else:
            fmts = [f"({d(3)}) {d(3)}-{d(4)}", f"{d(3)}-{d(3)}-{d(4)}", f"+1 {d(3)} {d(3)} {d(4)}",
                    f"+1-{d(3)}-{d(3)}-{d(4)}", f"{d(3)}.{d(3)}.{d(4)}", f"+44 {d(2)} {d(4)} {d(4)}",
                    f"0{d(4)} {d(6)}", f"+44{d(10)}", f"{d(10)}", f"1-800-{d(3)}-{d(4)}"]
        if r.random() < 0.25:                       # other countries' formats
            return r.choice(self.name_fakers + self.fakers[lang]).phone_number()
        p = r.choice(fmts)
        if lang == "en" and r.random() < 0.08:
            p += r.choice(["x", " x", " ext. ", " ext "]) + d(r.randint(2, 5))
        return p

    def email(self, first=None, last=None, company=None, lang=None):
        """lang None (English/German, as the shipped model was trained) or "fr" / "es" for local providers."""
        r = self.rng
        local_lang = lang in MAILBOXES

        def asc(s):
            s = s.lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
            if local_lang:                            # "José Muñoz" -> "jose.munoz", not "jos.muoz"
                s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
            return re.sub(r"[^a-z0-9]", "", s)
        f_, l_ = asc(first or self._brand()), asc(last or self._brand())
        boxes = MAILBOXES[lang] if local_lang else ["info", "kontakt", "hello", "support", "office", "sales"]
        local = r.choice([f"{f_}.{l_}", f"{f_}{l_}", f"{f_[:1]}.{l_}", f"{f_}_{l_}{r.randint(1, 99)}",
                          f"{l_}{r.randint(1, 999)}", f_, r.choice(boxes)])
        if company and r.random() < 0.4:
            tlds = TLDS[lang] if local_lang else [".com", ".de", ".io", ".net", ".co.uk", ".org"]
            dom = (asc(company.split()[0]) or "firma") + r.choice(tlds)
        else:
            dom = r.choice(MAIL_DOMAINS + MAIL_DOMAINS_LANG[lang] if local_lang else MAIL_DOMAINS)
        return f"{local}@{dom}"

    # ---- one example ----
    def _fill(self, tpl, lang):
        r = self.rng
        f = r.choice(self.fakers[lang])
        nf = r.choice(self.name_fakers) if r.random() < 0.3 else f
        af = r.choice(self.name_fakers) if r.random() < 0.25 else f     # addresses from other countries
        first = self._pool(nf.first_name)
        last = self._pool(nf.last_name)
        if lang == "fr" and r.random() < 0.15:          # "Jean DUPONT": French pages often write the surname in capitals
            last = last.upper()
        company = self._pool(lambda: self.company(lang, f))
        vals = {
            "first": (first, "FIRST_NAME"), "last": (last, "LAST_NAME"), "LAST": (last.upper(), "LAST_NAME"),
            "last2": (self._pool(nf.last_name), "LAST_NAME"),
            "first2": (self._pool(nf.first_name), "FIRST_NAME"),
            "company": (company, "COMPANY"),
            "company2": (self._pool(lambda: self.company(lang, f)), "COMPANY"),
            "email": (self.email(first, last, company, lang=lang) if r.random() < 0.6 else self.email(lang=lang), "EMAIL"),
            "email2": (self.email(lang=lang), "EMAIL"),
            "phone": (self.phone(lang), "PHONE"),
            "street": (self._pool(af.street_address).strip(), "STREET"),   # es_ES ends some with a space
            "city": (self._pool(af.city), "CITY"), "city2": (self._pool(af.city), "CITY"),
            "zip": (af.postcode(), "ZIP"),
            "product": (r.choice(PRODUCTS), None), "product2": (r.choice(PRODUCTS), None),
            "weekday": (r.choice(WEEKDAYS[lang]), None), "month": (r.choice(MONTHS[lang]), None),
            "country": (r.choice(COUNTRIES[lang]), "COUNTRY"), "country2": (r.choice(COUNTRIES[lang]), "COUNTRY"),
            "amount": (r.choice(["€", "$", "EUR ", "USD "]) + f"{r.randint(1, 9999)}.{r.randint(0, 99):02d}", None),
        }
        out, spans, pos = [], [], 0
        for part in re.split(r"(\{\w+\})", tpl):
            if part.startswith("{") and part.endswith("}"):
                key = part[1:-1]
                if key == "num":
                    v, lab = str(r.randint(1, 99999) if r.random() < 0.5 else r.randint(1, 30)), None
                else:
                    v, lab = vals[key]
                v = v.replace("\n", ", ").strip()          # some Faker values ("Khora ") end in a space
                if lab:
                    spans.append((pos, pos + len(v), lab))
            else:
                v = part
            out.append(v)
            pos += len(v)
        return "".join(out), spans

    def example(self):
        r = self.rng
        lang = r.choice(self.langs)
        text, spans = "", []
        for i in range(r.choice([1, 1, 2, 2, 3])):
            t, s = self._fill(r.choice(self.templates[lang]), lang)
            if i:
                text += r.choice([" ", " ", "\n", "\n\n"])
            off = len(text)
            text += t
            spans += [(a + off, b + off, l) for a, b, l in s]
        k = r.random()
        # "ß".upper() is "SS" and "İ".lower() is "i̇": a change of length would shift every label after it
        if k < 0.08 and len(text.lower()) == len(text):      # sloppy chat style
            text = text.lower()
        elif 0.08 <= k < 0.10 and len(text.upper()) == len(text):
            text = text.upper()
        return text, spans


NATIONS = ["German", "French", "Italian", "Polish", "Turkish", "Indian", "Brazilian", "Swedish", "Dutch", "Irish"]
PRESIDIO_TPL = os.path.join(os.path.dirname(__file__), "..", "data", "presidio-research", "templates.txt")


def make_presidio(n, seed=0, parity=0):
    """Render Microsoft Presidio's sentence templates (MIT licence) with our own values.
    Only templates whose index % 2 == parity are used; the others stay unseen for testing."""
    g = Generator("train", seed + 77)
    r = g.rng
    tpls = [t.rstrip("\n") for i, t in enumerate(open(PRESIDIO_TPL, encoding="utf-8")) if i % 2 == parity and t.strip()]
    en = g.fakers["en"][0]

    def value(key):
        f = r.choice(g.fakers["en"])
        nf = r.choice(g.name_fakers) if r.random() < 0.4 else f
        if key in ("person", "name", "name_female", "name_male"):
            return [(g._pool(nf.first_name), "FIRST_NAME"), (" ", None), (g._pool(nf.last_name), "LAST_NAME")]
        if key.startswith("first_name"):
            return [(g._pool(nf.first_name), "FIRST_NAME")]
        if key.startswith("last_name"):
            return [(g._pool(nf.last_name), "LAST_NAME")]
        if key == "organization":
            return [(g._pool(lambda: g.company("en", f)), "COMPANY")]
        if key == "city":
            return [(g._pool(nf.city), "CITY")]
        if key == "country":
            return [(r.choice(COUNTRIES["en"]), "COUNTRY")]
        if key == "address":
            sep = r.choice([", ", "\n", ", ", " "])
            parts = [(g._pool(nf.street_address).replace("\n", ", "), "STREET"), (sep, None)]
            city, z = (g._pool(nf.city), "CITY"), (nf.postcode(), "ZIP")
            parts += [z, (" ", None), city] if r.random() < 0.5 else [city, (r.choice([" ", ", "]), None), z]
            if r.random() < 0.3:
                parts += [(sep, None), (r.choice(COUNTRIES["en"]), "COUNTRY")]
            return parts
        if key == "street_name":
            return [(g._pool(nf.street_name), "STREET")]
        if key == "building_number":
            return [(en.building_number(), "STREET")]
        if key == "secondary_address":
            return [(en.secondary_address(), "STREET")]
        if key in ("postcode", "zipcode"):
            return [(nf.postcode(), "ZIP")]
        if key == "phone_number":
            return [(g.phone("en"), "PHONE")]
        if key == "email":
            return [(g.email(), "EMAIL")]
        if key == "age":
            return [(str(r.randint(18, 90)), None)]
        if key in ("nationality", "nation_woman", "nation_plural"):
            return [(r.choice(NATIONS), None)]
        if key == "ip_address":
            return [(en.ipv4(), None)]
        if key == "us_driver_license":
            return [(en.bothify("?#######").upper(), None)]
        if key in ("date_time", "date_of_birth"):
            return [(str(en.date()), None)]
        try:
            return [(str(en.format(key)), None)]
        except Exception:
            return [(key, None)]

    out = []
    for _ in range(n):
        text, spans = "", []
        for part in re.split(r"(\{\{\w+\}\})", r.choice(tpls)):
            pieces = value(part[2:-2]) if part.startswith("{{") else [(part, None)]
            for v, lab in pieces:
                if lab:
                    spans.append((len(text), len(text) + len(v), lab))
                text += v
        if r.random() < 0.06:
            text = text.lower()
        out.append((text, coarsen(text, spans)))
    return out


def make(split, n, seed=0, templates=None, fine=False, langs=DEFAULT_LANGS):
    """fine=True keeps FIRST_NAME / LAST_NAME / COMPANY / CITY labels (for scoring the API output).
    langs: e.g. ALL_LANGS to add French and Spanish."""
    g = Generator(split, seed, templates, langs)
    ex = [g.example() for _ in range(n)]
    return ex if fine else [(t, coarsen(t, s)) for t, s in ex]


if __name__ == "__main__":
    for t, s in make("train", 5):
        print(repr(t), [(t[a:b], l) for a, b, l in s])
