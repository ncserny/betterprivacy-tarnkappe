//! Structured identifiers. Input offsets remain UTF-8 bytes until rendering.
use crate::{Entity, Result};
use regex::Regex;
pub struct Rules {
    patterns: Vec<(&'static str, Regex)>,
    belgian_cue: Regex,
    label_after: Regex,
    label: Regex,
    austrian_cue: Regex,
    tax_cue: Regex,
    cued: Vec<(&'static str, Regex)>,
    plate_year: Regex,
    zip: Regex,
    company: Regex,
    possible_zip: Regex,
    state: Regex,
    gap: Regex,
}

fn digits(s: &str) -> impl DoubleEndedIterator<Item = u32> + '_ {
    s.bytes()
        .filter(u8::is_ascii_digit)
        .map(|d| (d - b'0') as u32)
}
fn iban(s: &str) -> bool {
    let s = s.replace(' ', "");
    if !(15..=34).contains(&s.len()) {
        return false;
    }
    // Move the country and check digits to the end and reduce incrementally.
    s[4..].chars().chain(s[..4].chars()).fold(0, |r, c| {
        let d = c.to_digit(36).unwrap();
        (r * if d < 10 { 10 } else { 100 } + d) % 97
    }) == 1
}
fn card(s: &str) -> bool {
    digits(s)
        .rev()
        .enumerate()
        .map(|(i, d)| {
            if i % 2 == 0 {
                d
            } else {
                2 * d % 10 + 2 * d / 10
            }
        })
        .sum::<u32>()
        .is_multiple_of(10)
}
fn national(region: &str, s: &str) -> bool {
    let compact: String = s.chars().filter(char::is_ascii_alphanumeric).collect();
    let s = compact.as_str();
    match region {
        "ES" => {
            let (num, check) = s.split_at(8);
            let n = num.replace('X', "0").replace('Y', "1").replace('Z', "2");
            n.parse::<usize>()
                .is_ok_and(|v| b"TRWAGMYFPDXBNJZSQVHLCKE"[v % 23] == check.as_bytes()[0])
        }
        "CH" => digits(s)
            .enumerate()
            .map(|(i, d)| if i % 2 == 0 { d } else { d * 3 })
            .sum::<u32>()
            .is_multiple_of(10),
        "BE" => {
            if &s[2..4] > "12" || &s[4..6] > "31" {
                return false;
            }
            let n = s[..9].parse::<u64>().unwrap();
            let key = s[9..].parse::<u64>().unwrap();
            [n, 2_000_000_000 + n].iter().any(|b| 97 - b % 97 == key)
        }
        "FR" => {
            let n = s[..13].replace("2A", "19").replace("2B", "18");
            n.parse::<u64>()
                .is_ok_and(|v| 97 - v % 97 == s[13..].parse::<u64>().unwrap())
        }
        _ => false,
    }
}
// ISO 7064 MOD 11,10 check digit: German tax ID and VAT number.
fn mod11_10(s: &str) -> u32 {
    let p = digits(s).fold(10, |p, d| {
        let sum = (d + p) % 10;
        (if sum == 0 { 10 } else { sum }) * 2 % 11
    });
    (11 - p) % 10
}
fn date(day: &str, month: &str) -> bool {
    ("01"..="31").contains(&day) && ("01"..="12").contains(&month)
}
// German pension insurance number: area, birth date, initial, serial, check digit.
fn german_insurance(s: &str) -> bool {
    let s = s.replace(' ', "");
    if !date(&s[2..4], &s[4..6]) {
        return false;
    }
    let body = format!("{}{:02}{}", &s[..8], s.as_bytes()[8] - b'A' + 1, &s[9..11]);
    let sum: u32 = digits(&body)
        .zip([2, 1, 2, 5, 7, 1, 2, 1, 2, 1, 2, 1])
        .map(|(d, w)| d * w / 10 + d * w % 10)
        .sum();
    sum % 10 == (s.as_bytes()[11] - b'0') as u32
}
// Austrian social insurance number: serial, check digit, birth date.
fn austrian_insurance(s: &str) -> bool {
    let d: Vec<u32> = digits(s).collect();
    let compact: String = s.chars().filter(char::is_ascii_digit).collect();
    d.len() == 10
        && date(&compact[4..6], &compact[6..8])
        && d[..3]
            .iter()
            .chain(&d[4..])
            .zip([3, 7, 9, 5, 8, 4, 2, 1, 6])
            .map(|(d, w)| d * w)
            .sum::<u32>()
            % 11
            == d[3]
}
// German tax ID: one digit of the first ten occurs twice or three times, the others at most once.
fn german_tax(s: &str) -> bool {
    let d: String = s.chars().filter(char::is_ascii_digit).collect();
    let mut counts = [0; 10];
    for x in digits(&d[..10]) {
        counts[x as usize] += 1;
    }
    d.len() == 11
        && counts.iter().filter(|c| **c > 1).count() == 1
        && counts.iter().all(|c| *c <= 3)
        && mod11_10(&d[..10]) == digits(&d[10..]).next().unwrap()
}
fn vat(s: &str) -> bool {
    let s = s.replace(' ', "");
    if let Some(n) = s.strip_prefix("DE") {
        return !n.starts_with('0') && mod11_10(&n[..8]) == digits(&n[8..]).next().unwrap();
    }
    let d: Vec<u32> = digits(&s).collect(); // Austria: ATU and eight digits
    let odd: u32 = d[..7].iter().step_by(2).sum();
    let even: u32 = d[1..6].iter().step_by(2).map(|x| x / 5 + x * 2 % 10).sum();
    (10 - (odd + even + 4) % 10) % 10 == d[7]
}
// French VAT key and Swiss company number (mod 11).
fn vat2(s: &str) -> bool {
    let d: Vec<u64> = digits(s).map(u64::from).collect();
    if s.starts_with("FR") {
        let siren = d[2..].iter().fold(0, |n, x| n * 10 + x);
        return (12 + 3 * (siren % 97)) % 97 == d[0] * 10 + d[1];
    }
    let sum: u64 = d
        .iter()
        .zip([5, 4, 3, 2, 7, 6, 5, 4])
        .map(|(x, w)| x * w)
        .sum();
    let r = 11 - sum % 11;
    (if r == 11 { 0 } else { r }) == d[8]
}
// German identity card and passport number: weights 7, 3, 1 over nine characters.
fn id_card(s: &str) -> bool {
    let b = s.as_bytes();
    let value = |c: u8| (if c.is_ascii_digit() { c - b'0' } else { c - 55 }) as u32;
    let sum: u32 = b[..9]
        .iter()
        .zip([7, 3, 1].iter().cycle())
        .map(|(c, w)| value(*c) * w)
        .sum();
    sum % 10 == (b[9] - b'0') as u32 && b.iter().filter(|c| c.is_ascii_digit()).count() >= 3
}
// A field label, a legal abbreviation or a function word on its own is not a name.
const NOT_A_NAME: &str = " tva cif nif nie siren siret cnae naf rcs rpm rpr btw vat ust ustid uid hrb hra rgpd gdpr dsgvo lopd lopdgdd iso pme sme smes kmu null n/a iban bic swift tel fax email e-mail www http https pdf faq agb cgv cgu de la le el los las du des del su un une the der die das und and et ";
const NOT_A_DISTRICT: [&str; 18] = [
    "DIN", "ISO", "EN", "IEC", "VDE", "USB", "TÜV", "DVD", "LED", "CD", "PC", "TV", "IT", "ICE",
    "IC", "RE", "RB", "A",
];
const NOT_A_SECRET: [&str; 38] = [
    "vergessen",
    "vergessen?",
    "forgot",
    "forgotten",
    "forgotten?",
    "reset",
    "ändern",
    "change",
    "changed",
    "required",
    "erforderlich",
    "falsch",
    "wrong",
    "incorrect",
    "invalid",
    "ungültig",
    "null",
    "none",
    "true",
    "false",
    "oublié",
    "olvidada",
    "expired",
    "abgelaufen",
    "hidden",
    "redacted",
    "your",
    "ihr",
    "dein",
    "not",
    "nicht",
    "the",
    "das",
    "ein",
    "a",
    "and",
    "und",
    "oder",
];
// Is the value after "password", "PIN", "token", "username" a secret? sep: written with ":" or "=".
fn credential(key: &str, sep: bool, v: &str) -> bool {
    let lower = v.to_lowercase();
    if v.chars().count() < 3
        || NOT_A_SECRET.contains(&lower.as_str())
        || lower == "or"
        || !v.contains(|c: char| c.is_alphanumeric() || c == '_')
        || v.chars().all(|c| matches!(c, 'x' | 'X' | '*' | '•' | '.'))
        || v.contains("://")
    {
        return false;
    }
    let mut chars = v.chars();
    let first = chars.next().unwrap();
    let rest_lower = chars.all(char::is_lowercase);
    let plain = v.chars().all(char::is_alphabetic) && rest_lower;
    let key = key.to_lowercase();
    match key.as_str() {
        "pin" | "puk" | "tan" => {
            (4..=8).contains(&v.len()) && v.bytes().all(|b| b.is_ascii_digit())
        }
        "secret" | "token" | "zugangscode" | "access code" => {
            sep && v.chars().count() >= 8 && v.contains(|c: char| c.is_ascii_digit())
        }
        k if k.contains("key") || k.contains("client") => {
            sep && v.chars().count() >= 8 && v.contains(|c: char| c.is_ascii_digit())
        }
        "benutzername" | "username" | "userid" | "user id" | "login" | "identifiant"
        | "usuario" => sep && !first.is_uppercase(),
        _ => v.chars().count() >= 4 && (sep || !plain),
    }
}
fn vin(s: &str) -> bool {
    s[..3].contains(|c: char| c.is_ascii_uppercase())
        && s.chars().filter(char::is_ascii_alphabetic).count() >= 2
}
impl Rules {
    pub fn new() -> Result<Self> {
        let patterns = [
            ("EMAIL",r"(?i)[\w.+%-]+(?:@|%40)[\w-]+(?:\.[\w-]+)+"),
            ("IP_ADDRESS",r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b"),
            ("IBAN",r"\b(?-u:[a-zA-Z]{2}[0-9]{2}(?: ?[a-zA-Z0-9]{4}){2,7}(?: ?[a-zA-Z0-9]{1,3})?)\b"),
            ("ES",r"\b(?:[0-9]{8}|[XYZ][- ]?[0-9]{7})[- ]?[A-Z]\b"),
            ("FR",r"\b[12][ .]?[0-9]{2}[ .]?(?:0[1-9]|1[0-2]|[2-9][0-9])[ .]?(?:[0-9]{2}|2[AB])[ .]?[0-9]{3}[ .]?[0-9]{3}[ .]?[0-9]{2}\b"),
            ("BE",r"\b(?:[0-9]{6}|[0-9]{2}\.[0-9]{2}\.[0-9]{2})[- .]?[0-9]{3}\.?[0-9]{2}\b"),
            ("CH",r"\b756\.?[0-9]{4}\.?[0-9]{4}\.?[0-9]{2}\b"),
            ("DE",r"\b[0-9]{2} ?[0-9]{6} ?[A-Z] ?[0-9]{2} ?[0-9]\b"),
            ("AT",r"\b[1-9][0-9]{3}[ /-]?[0-9]{6}\b"),
            ("TAX_DE",r"\b[1-9][0-9](?: ?[0-9]{3}){3}\b"),
            ("VAT",r"\b(?:DE ?[0-9]{3} ?[0-9]{3} ?[0-9]{3}|ATU ?[0-9]{8})\b"),
            ("VIN",r"\b[A-HJ-NPR-Z0-9]{13}[0-9]{4}\b"),
            ("VAT2",r"\b(?:FR ?[0-9]{2} ?[0-9]{3} ?[0-9]{3} ?[0-9]{3}|CHE-?[0-9]{3}\.?[0-9]{3}\.?[0-9]{3})\b"),
            ("ID_CARD",r"\b[CFGHJKLMNPRTVWXYZ][CFGHJKLMNPRTVWXYZ0-9]{8}[0-9]\b"),
            ("PLATE_DE",r"\b[A-ZÄÖÜ]{1,3}-[A-Z]{1,2} [0-9]{2,4}[EH]?\b"),
            ("PLATE_FR",r"\b[A-HJ-NP-TV-Z]{2}-[0-9]{3}-[A-HJ-NP-TV-Z]{2}\b"),
            ("SECRET",r"-----BEGIN [A-Z ]{0,20}PRIVATE KEY-----[\x00-\x7f]{0,8000}?-----END [A-Z ]{0,20}PRIVATE KEY-----|\b(?:sk-[A-Za-z0-9_-]{20,}|[spr]k_(?:live|test)_[A-Za-z0-9]{16,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|glpat-[A-Za-z0-9_-]{20,}|hf_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|xox[abprs]-[A-Za-z0-9-]{10,}|eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,})"),
            ("IPV6",r"(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4}"),
            ("CREDIT_CARD",r"\b[1-9](?:[ -]?[0-9]){12,18}\b"),
            ("ZIP",r"\b(?:[A-Z]{1,2}[0-9][A-Z0-9]?\s?[0-9][A-Z]{2}|[A-Z][0-9][A-Z]\s?[0-9][A-Z][0-9]|(?:D|DE|A|AT|CH|F|FR|B|BE|E|ES|NL|PL|DK|L)-[0-9]{4,5}|[0-9]{5}-[0-9]{4})\b"),
            ("PHONE",r"(?:\([0-9]{2,5}\) ?[0-9]{3,4}|\b[0-9]{3}[-.][0-9]{3})[-. ][0-9]{4}\b"),
            ("PHONE",r"\b0[0-9]{1,4} [0-9]{3,5} [0-9]{3,4}\b"),
            ("PHONE",r"(?:\+|\b00)[0-9](?:[ ()/.-]?[0-9]){7,14}\b"),
            ("PHONE",r"\b(?:0[1-9](?:[ .][0-9]{2}){4}|[6789][0-9]{2} [0-9]{3} [0-9]{3}|0[0-9]{1,4}[/ -][0-9]{3,8}(?:[ .-][0-9]{2}){0,2})\b")
        ].into_iter().map(|(k,r)|Ok((k,Regex::new(r)?))).collect::<Result<_>>()?;
        // Rules that need a keyword in front; the last capture group is the value.
        let cued = [
                ("TAX_ID", r#"(?i)\b(?:steuernummer|steuer-nr|st\.?-?nr)\b\.?[\s:]{0,3}([0-9]{2,3} ?/ ?[0-9]{3,4} ?/ ?[0-9]{4,5}|[0-9]{10,13})\b"#),
                ("DATE_OF_BIRTH", r#"(?i)(?:\bgeb\.|\bgeboren(?:\s+am)?|\bgeburtsdatum|\bgeburtstag|\*|\bdate of birth|\bbirth ?date|\bd\.?o\.?b\b\.?|\bborn(?:\s+on)?|\bbirthday|\bn[ée]e?\s+le|\bdate de naissance|\bfecha de nacimiento|\bnacid[oa](?:\s+el)?)[\s:]{0,3}(?:(?:am|on|le|el|ist|is|est|es)\s+)?((?:[0-9]{1,2}[./-][0-9]{1,2}[./-](?:19|20)?[0-9]{2}|(?:19|20)[0-9]{2}-[0-9]{1,2}-[0-9]{1,2}|[0-9]{1,2}(?:\.|er|st|nd|rd|th)?\s+(?:de\s+)?(?:jan(?:uar|uary|vier)?|feb(?:ruar|ruary)?|f[ée]v(?:rier)?|m[äa]r(?:z|ch|s)?|apr(?:il)?|avr(?:il)?|ma[iy]|mayo|jun[ie]?|juin|jul[iy]?|juil(?:let)?|aug(?:ust)?|ao[uû]t|sep(?:t(?:ember|embre)?)?|o[ck]t(?:ober|obre)?|nov(?:ember|embre)?|de[zc](?:ember)?|d[ée]c(?:embre)?|enero|febrero|marzo|abril|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)\.?,?\s+(?:de\s+)?(?:19|20)[0-9]{2}|(?:jan(?:uar|uary|vier)?|feb(?:ruar|ruary)?|f[ée]v(?:rier)?|m[äa]r(?:z|ch|s)?|apr(?:il)?|avr(?:il)?|ma[iy]|mayo|jun[ie]?|juin|jul[iy]?|juil(?:let)?|aug(?:ust)?|ao[uû]t|sep(?:t(?:ember|embre)?)?|o[ck]t(?:ober|obre)?|nov(?:ember|embre)?|de[zc](?:ember)?|d[ée]c(?:embre)?|enero|febrero|marzo|abril|junio|julio|agosto|septiembre|setiembre|octubre|noviembre|diciembre)\.?\s+[0-9]{1,2}(?:st|nd|rd|th)?,?\s+(?:19|20)[0-9]{2}))\b"#),
                ("NATIONAL_ID", r#"(?i)\b(?:(?:personal)?ausweis(?:nummer|-?nr)?|reisepass(?:nummer|-?nr)?|pass-?(?:nr|nummer)|passport|id card|identity card|dokumentennummer|carte d'identit[ée]|passeport|pasaporte|f[üu]hrerschein(?:nummer|-?nr)?|driving licen[cs]e|driver'?s licen[cs]e|permis de conduire)\b\.?[\s:]{0,3}(?:(?:n[ro°º]|nummer|number|no|num[ée]ro|n[úu]mero)\b\.?[\s:]{0,3}|#\s?)?([A-Za-z0-9]{6,12})\b"#),
                ("LICENSE_PLATE", r#"(?i:\b(?:kennzeichen|nummernschild|kfz|license plate|licence plate|number plate|plate number|registration|immatriculation|immatricul[ée]e?|plaque|matr[íi]cula)\b\.?[\s:]{0,3}(?:(?:n[ro°º]|nummer|number|no|lautet|ist|is)\b\.?[\s:]{0,3})?)([A-ZÄÖÜ]{1,3}[- ][A-Z]{1,2}[ -]?[0-9]{1,4}[EH]?|[A-Z]{1,2}[- ][0-9]{1,5} ?[A-Z]{1,3}|[A-Z]{2}[- ]?[0-9]{3}[- ]?[A-Z]{2}|[0-9]{4}[ -]?[B-DF-HJ-NPR-TV-Z]{3}|[A-Z]{2}[0-9]{2} ?[A-Z]{3}|[A-Z]{2} ?[0-9]{1,6})\b"#),
                ("CREDENTIAL", r#"(?i)\b(passwor[dt]|kennwort|passwd|pwd|passphrase|mot de passe|contrase[ñn]a|pin|puk|tan|api[-_ ]?key|client[-_ ]?secret|secret|token|zugangscode|access code|benutzername|username|user ?id|login|identifiant|usuario)\b\s{0,2}(?:([:=])|(?:ist|is|lautet|est|es)\b:?)\s{0,2}[\"'“„«]?([^\s\"'“”„«»]{3,64})"#),
                ("CUSTOMER_ID", r#"(?i)(?:\b(?:kunden|kd|vertrags|mitglieds|personal|patienten|versicherungsschein|policen|debitoren|mandanten)[-. ]{0,2}(?:nummer|nr|id|no)\b|\b(?:customer|client|account|member|membership|policy|employee|patient|contract) (?:number|no|id)\b|\b(?:customer|client|account|member) ?#|\bnum[ée]ro (?:de )?(?:client|contrat|adh[ée]rent|dossier)\b|\bn[°º] ?(?:de )?(?:client|contrat|adh[ée]rent)\b|\bn[úu]mero de (?:cliente|contrato|socio|p[óo]liza)\b|\bn[ºo°]\.? de (?:cliente|contrato|socio|p[óo]liza)\b)\.?[\s:#]{0,3}(?:(?:lautet|ist|is|est|es)\s+)?([A-Za-z0-9][A-Za-z0-9/-]{2,23})\b"#),
        ]
        .into_iter()
        .map(|(k, r)| Ok((k, Regex::new(r)?)))
        .collect::<Result<_>>()?;
        Ok(Self {
            patterns,
            cued,
            plate_year: Regex::new(r" (?:19|20)[0-9]{2}$")?,
            zip: Regex::new(
                r"(?i)\b(?:plz|postleitzahl|zip(?: code)?|postcode|code postal|código postal|c\.p\.)[ :\t]*([0-9]{4,5})\b",
            )?,
            possible_zip: Regex::new(r"\b(?:[A-Z][0-9]{2} ?[A-Z0-9]{4}|[0-9]{4,5})\b")?,
            state: Regex::new(
                r"\b(?:A[LKZR]|C[AOT]|D[EC]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY])\s+$",
            )?,
            gap: Regex::new(r#"^[\s,;|·\-"'()]{0,4}$"#)?,
            company: Regex::new(
                r"\b(?:[\p{Lu}][\w’'&-]*[ \t]+(?:&[ \t]+)?){1,5}(?:GmbH & Co\. KG|GmbH|gGmbH|UG \(haftungsbeschränkt\)|UG|AG|KG|GbR|LLC|Ltd|Inc|SARL|Sàrl|SASU|SAS|EURL|SELARL|SLU|SL|S\.L\.U\.|S\.L\.|ASBL|SRL|e\.V\.)(?:\b|$|(?:[.,; \t]))",
            )?,
            belgian_cue: Regex::new(
                r"(?i)(?:registre national|n[°o]\s*national|NISS|INSZ|rijksregister|num[ée]ro national)\D{0,12}$",
            )?,
            label_after: Regex::new(r"^-(?:IDs?|Id|Id-?Nr|Nr|Nummer|Number|No|Code)(?:\P{L}|$)")?,
            label: Regex::new(r"(?i)^(?:id-?nr|ust-?id(?:-?nr)?|sv-?nr|vsnr)\.?$")?,
            austrian_cue: Regex::new(
                r"(?i)(?:SVNR|SV-?Nr|sozialversicherungs\w*|versicherungsnummer|VSNR)\D{0,15}$",
            )?,
            tax_cue: Regex::new(
                r"(?i)(?:steuer\W?id|identifikationsnummer|idnr|id-nr|\bTIN\b|tax\W?id)\D{0,15}$",
            )?,
        })
    }
    // A numeric model guess should not undo a checksum rejection. Restrict
    // this veto to whole, distinctive ID formats to preserve ordinary phones.
    pub fn invalid_identifier(&self, value: &str) -> bool {
        self.patterns.iter().any(|(kind, re)| {
            let distinct = match *kind {
                "ES" => true,
                "CH" | "BE" => value.contains('.'),
                "FR" => value.contains(' '),
                _ => false,
            };
            distinct
                && re.find(value).is_some_and(|m| m.as_str() == value)
                && !national(kind, value)
        })
    }
    // The label of an identifier is not a name: "Steuer" in "Steuer-ID", "SV" in "SV-Nr", or "IdNr" itself.
    pub fn identifier_label(&self, text: &str, e: &Entity) -> bool {
        let word = &text[e.start..e.end];
        self.label_after.is_match(&text[e.end..])
            || self.label.is_match(word)
            || (!word.contains(' ') && NOT_A_NAME.contains(&format!(" {} ", word.to_lowercase())))
    }
    pub fn add_postcodes(&self, text: &str, spans: &mut Vec<Entity>) {
        for m in self.possible_zip.find_iter(text) {
            let (start, end) = (m.start(), m.end());
            let before = &text[..start];
            if before.ends_with(['#', '€', '$', '/', '-', ':', '.']) {
                continue;
            }
            if spans.iter().any(|e| {
                e.start < end
                    && e.end > start
                    && !(e.kind == "ZIP"
                        || (m.as_str().starts_with(|c: char| c.is_ascii_uppercase())
                            && e.start >= start
                            && e.end <= end))
            }) {
                continue;
            }
            let is_four = m.len() == 4;
            let state = m.len() == 5
                && self.state.is_match(
                    &before[before.ceil_char_boundary(before.len().saturating_sub(24))..],
                );
            let adjacent = spans.iter().any(|e| {
                (e.kind == "LOCATION"
                    && e.start >= end
                    && e.start - end <= 16
                    && self.gap.is_match(&text[end..e.start]))
                    || (!is_four
                        && matches!(e.kind, "LOCATION" | "STREET")
                        && e.end <= start
                        && start - e.end <= 16
                        && self.gap.is_match(&text[e.end..start]))
            });
            if state || adjacent {
                spans.push(Entity {
                    kind: "ZIP",
                    start,
                    end,
                });
            }
        }
    }
    pub fn find(&self, text: &str) -> Vec<Entity> {
        let mut out: Vec<Entity> = Vec::new();
        for caps in self.zip.captures_iter(text) {
            let code = caps.get(1).unwrap();
            out.push(Entity {
                kind: "ZIP",
                start: code.start(),
                end: code.end(),
            });
        }
        for m in self.company.find_iter(text) {
            let name = m.as_str();
            let first = name.split_whitespace().next().unwrap();
            let mut start = m.start();
            if matches!(
                first,
                "Die" | "Der" | "Das" | "The" | "Bei" | "Von" | "At" | "From" | "Contact" | "Email"
            ) {
                start = text.len() - text[start + first.len()..].trim_start().len();
                if !text[start..m.end()].contains(char::is_whitespace) {
                    continue;
                }
            }
            out.push(Entity {
                kind: "ORG",
                start,
                end: m.start() + m.as_str().trim_end_matches([' ', '\t', ',', ';']).len(),
            });
        }
        for &(kind, ref pattern) in &self.patterns {
            for m in pattern.find_iter(text) {
                let s = m.as_str();
                let start = m.start();
                let mut end = m.end();
                let prefix = &text[..start];
                let suffix = &text[end..];
                let near = &prefix[prefix.ceil_char_boundary(prefix.len().saturating_sub(40))..];
                let plain = s.bytes().all(|b| b.is_ascii_digit());
                // The number continues: "+43 1237 010180", "1237 010180.55"
                let numeric_edge = prefix.ends_with(['+', '.'])
                    || (suffix.starts_with('.')
                        && suffix[1..].starts_with(|c: char| c.is_ascii_digit()));
                let kind = match kind {
                    "IBAN" if !iban(s) => {
                        // A greedy match may absorb the next short word. Only trim at spaces.
                        if let Some((i, _)) = s.rmatch_indices(' ').find(|(i, _)| iban(&s[..*i])) {
                            end = start + i;
                        } else {
                            continue;
                        }
                        "IBAN"
                    }
                    "IP_ADDRESS" if s.parse::<std::net::Ipv4Addr>().is_err() => continue,
                    "BE" if s.len() == 11
                        && !self.belgian_cue.is_match(
                            &prefix[prefix.ceil_char_boundary(prefix.len().saturating_sub(160))..],
                        ) =>
                    {
                        continue;
                    }
                    "ES" if prefix.ends_with('-') || text[end..].starts_with('-') => continue,
                    "FR" | "BE" if prefix.ends_with('+') => continue,
                    "ES" | "CH" | "BE" | "FR" => {
                        if national(kind, s) {
                            "NATIONAL_ID"
                        } else {
                            continue;
                        }
                    }
                    "DE" => {
                        if german_insurance(s) {
                            "NATIONAL_ID"
                        } else {
                            continue;
                        }
                    }
                    "AT" => {
                        if austrian_insurance(s)
                            && !numeric_edge
                            && (!plain || self.austrian_cue.is_match(near))
                        {
                            "NATIONAL_ID"
                        } else {
                            continue;
                        }
                    }
                    "TAX_DE" => {
                        if german_tax(s) && !numeric_edge && (!plain || self.tax_cue.is_match(near))
                        {
                            "TAX_ID"
                        } else {
                            continue;
                        }
                    }
                    "VAT" | "VIN" | "VAT2" | "ID_CARD" | "PLATE_DE" | "PLATE_FR"
                        if prefix.ends_with('-') || suffix.starts_with('-') =>
                    {
                        continue;
                    }
                    "VAT2" => {
                        if vat2(s) && !numeric_edge {
                            "TAX_ID"
                        } else {
                            continue;
                        }
                    }
                    "ID_CARD" => {
                        if id_card(s) {
                            "NATIONAL_ID"
                        } else {
                            continue;
                        }
                    }
                    "PLATE_DE" => {
                        // "DIN-EN 1090", "MPI-MF 1965": a standard, or four digits that read as a year
                        if NOT_A_DISTRICT.contains(&s.split('-').next().unwrap())
                            || self.plate_year.is_match(s)
                        {
                            continue;
                        }
                        "LICENSE_PLATE"
                    }
                    "PLATE_FR" => "LICENSE_PLATE",
                    "SECRET" => "CREDENTIAL",
                    "VAT" => {
                        if vat(s) {
                            "TAX_ID"
                        } else {
                            continue;
                        }
                    }
                    "VIN" => {
                        if vin(s) {
                            "VEHICLE_ID"
                        } else {
                            continue;
                        }
                    }
                    "IPV6" => {
                        let word = |c: char| c.is_alphanumeric() || c == '_' || c == ':';
                        if prefix.ends_with(|c: char| word(c) || c == '.')
                            || suffix.starts_with(word)
                            || !s.contains(|c: char| c.is_ascii_digit())
                            || s.parse::<std::net::Ipv6Addr>().is_err()
                        {
                            continue;
                        }
                        "IP_ADDRESS"
                    }
                    "CREDIT_CARD" if !card(s) || prefix.ends_with('.') => continue,
                    "PHONE" | "CREDIT_CARD"
                        if out.iter().any(|e| e.start < end && start < e.end) =>
                    {
                        continue;
                    }
                    _ => kind,
                };
                out.push(Entity { kind, start, end });
            }
        }
        for &(kind, ref pattern) in &self.cued {
            for caps in pattern.captures_iter(text) {
                let value = caps.get(caps.len() - 1).unwrap();
                let (start, mut end) = (value.start(), value.end());
                match kind {
                    "NATIONAL_ID" if !value.as_str().contains(|c: char| c.is_ascii_digit()) => {
                        continue;
                    }
                    "CREDENTIAL" => {
                        end = start + value.as_str().trim_end_matches(['.', ',', ';', ')']).len();
                        // "Identifiant : 12345678Z": a number that is already an ID keeps that type
                        let known = out.iter().any(|e| {
                            e.start < end
                                && start < e.end
                                && !matches!(e.kind, "PHONE" | "CREDIT_CARD" | "ZIP")
                        });
                        if known || !credential(&caps[1], caps.get(2).is_some(), &text[start..end])
                        {
                            continue;
                        }
                    }
                    // a number that is already something else keeps that type
                    "CUSTOMER_ID"
                        if !value.as_str().contains(|c: char| c.is_ascii_digit())
                            || out.iter().any(|e| {
                                e.start < end
                                    && start < e.end
                                    && !matches!(e.kind, "PHONE" | "CREDIT_CARD" | "ZIP")
                            }) =>
                    {
                        continue;
                    }
                    _ => {}
                }
                out.push(Entity { kind, start, end });
            }
        }
        // a full date is not a phone number: "03.04.2020"
        let taken: Vec<(usize, usize)> = out
            .iter()
            .filter(|e| {
                matches!(
                    e.kind,
                    "DATE_OF_BIRTH" | "CUSTOMER_ID" | "CREDENTIAL" | "NATIONAL_ID" | "TAX_ID"
                )
            })
            .map(|e| (e.start, e.end))
            .collect();
        out.retain(|e| {
            !matches!(e.kind, "PHONE" | "CREDIT_CARD" | "ZIP")
                || !taken.iter().any(|(a, b)| e.start < *b && *a < e.end)
        });
        out
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn address_context() {
        let rules = Rules::new().unwrap();
        let text = "01067 Dresden, order #12345";
        let mut items = vec![Entity {
            kind: "LOCATION",
            start: 6,
            end: 13,
        }];
        rules.add_postcodes(text, &mut items);
        assert_eq!(items.len(), 2);
        assert_eq!((items[1].kind, items[1].start, items[1].end), ("ZIP", 0, 5));
        for n in ["(415) 555-0132", "020 7946 0455", "305-555-0127"] {
            assert!(
                rules
                    .find(n)
                    .iter()
                    .any(|e| e.kind == "PHONE" && e.start == 0 && e.end == n.len())
            );
        }
    }

    #[test]
    fn structured() {
        let r = Rules::new().unwrap();
        for (kind, s) in [
            ("NATIONAL_ID", "12345678Z"),
            ("NATIONAL_ID", "X1234567L"),
            ("NATIONAL_ID", "1 84 12 76 451 089 46"),
            ("NATIONAL_ID", "85.07.30-033.28"),
            ("NATIONAL_ID", "756.1234.5678.97"),
            ("NATIONAL_ID", "15070649C103"),
            ("NATIONAL_ID", "15 070649 C 103"),
            ("NATIONAL_ID", "1237 010180"),
            ("TAX_ID", "86 095 742 719"),
            ("TAX_ID", "DE136695976"),
            ("TAX_ID", "DE 136 695 976"),
            ("TAX_ID", "ATU13585627"),
            ("VEHICLE_ID", "WVWZZZ1JZ3W386752"),
            ("VEHICLE_ID", "1HGCM82633A004352"),
            ("TAX_ID", "FR 40 303 265 045"),
            ("TAX_ID", "CHE-116.281.710"),
            ("NATIONAL_ID", "L01X00T471"),
            ("LICENSE_PLATE", "B-MW 507"),
            ("LICENSE_PLATE", "HH-XY 12E"),
            ("LICENSE_PLATE", "AB-123-CD"),
            ("CREDENTIAL", "AKIAIOSFODNN7EXAMPLE"),
            ("CREDENTIAL", "sk-abc123def456ghi789jkl012"),
            ("IP_ADDRESS", "2001:0db8:85a3:0000:0000:8a2e:0370:7334"),
            ("IP_ADDRESS", "2001:db8::8a2e:370:7334"),
            ("IP_ADDRESS", "fe80::1"),
            ("IBAN", "DE89 3704 0044 0532 0130 00"),
            ("IBAN", "GB82 WEST 1234 5698 7654 32"),
            ("CREDIT_CARD", "4111 1111 1111 1111"),
            ("EMAIL", "demo%40example.org"),
            ("PHONE", "01.42.68.53.00"),
            ("PHONE", "612 345 678"),
        ] {
            assert!(
                r.find(s)
                    .iter()
                    .any(|e| e.kind == kind && e.start == 0 && e.end == s.len()),
                "{s}"
            );
        }
        for s in [
            "12345678A",
            "756.1234.5678.98",
            "85.07.30-033.29",
            "1 84 12 76 451 089 45",
            "85073003328",
            "999.1.1.2",
            "4111 1111 1111 1112",
            "DE88 3704 0044 0532 0130 00",
        ] {
            assert!(r.find(s).iter().all(|e| e.kind == "PHONE"), "{s}");
        }
        assert_eq!(r.find("PLZ: 10115")[0].kind, "ZIP");
        assert_eq!(r.find("Lumière Éditions SARL")[0].kind, "ORG");
        assert_eq!(r.find("DE89370400440532013000 for")[0].end, 22);
        assert_eq!(r.find("NISS: 85073003328")[0].kind, "NATIONAL_ID");
        assert_eq!(r.find("SVNR: 1237010180")[0].kind, "NATIONAL_ID");
        let span = |start, end| Entity {
            kind: "PERSON",
            start,
            end,
        };
        assert!(r.identifier_label("Steuer-ID: 65929970489", &span(0, 6)));
        assert!(r.identifier_label("Steuer-IdNr. 65929970489", &span(7, 11)));
        assert!(r.identifier_label("SV-Nr", &span(0, 2)));
        assert!(!r.identifier_label("Herr Steuer hat die Steuer-ID", &span(5, 11)));
        assert!(!r.identifier_label("Müller-Noack rief an", &span(0, 7)));
        assert_eq!(r.find("Steuer-ID: 65929970489.")[0].kind, "TAX_ID");
        let cued = |text: &str, kind: &str, value: &str| {
            let at = text.find(value).unwrap();
            assert!(
                r.find(text)
                    .iter()
                    .any(|e| e.kind == kind && e.start == at && e.end == at + value.len()),
                "{text}"
            );
        };
        cued(
            "Max Mustermann, geb. 12.03.1985 in Köln",
            "DATE_OF_BIRTH",
            "12.03.1985",
        );
        cued("born on March 12, 1985", "DATE_OF_BIRTH", "March 12, 1985");
        cued("née le 3 mars 1990 à Lyon", "DATE_OF_BIRTH", "3 mars 1990");
        cued(
            "Fecha de nacimiento: 12 de marzo de 1985",
            "DATE_OF_BIRTH",
            "12 de marzo de 1985",
        );
        cued(
            "Erika Muster (* 25. Februar 1951 in Wien)",
            "DATE_OF_BIRTH",
            "25. Februar 1951",
        );
        cued("Reisepass Nr. C01X00T478", "NATIONAL_ID", "C01X00T478");
        cued("passport number 533401372", "NATIONAL_ID", "533401372");
        cued("Kennzeichen: M AB 1234", "LICENSE_PLATE", "M AB 1234");
        cued("matrícula 1234 BCD", "LICENSE_PLATE", "1234 BCD");
        cued("Kundennummer: 4711-2234", "CUSTOMER_ID", "4711-2234");
        cued("customer number is A-99812", "CUSTOMER_ID", "A-99812");
        cued("Passwort: Sommer2024!", "CREDENTIAL", "Sommer2024!");
        cued("password is hunter2", "CREDENTIAL", "hunter2");
        cued("PIN: 4821", "CREDENTIAL", "4821");
        cued("Benutzername: mmuster85", "CREDENTIAL", "mmuster85");
        cued("Steuernummer: 21/815/08150", "TAX_ID", "21/815/08150");
        let span2 = |start, end| Entity {
            kind: "ORG",
            start,
            end,
        };
        assert!(r.identifier_label("TVA : FR", &span2(0, 3)));
        assert!(!r.identifier_label("Charles de Gaulle", &span2(0, 17)));
        let new = [
            "NATIONAL_ID",
            "TAX_ID",
            "VEHICLE_ID",
            "IP_ADDRESS",
            "DATE_OF_BIRTH",
            "LICENSE_PLATE",
            "CUSTOMER_ID",
            "CREDENTIAL",
        ];
        for s in [
            "15070649C104",
            "15071349C103",
            "1238 010180",
            "Bestellung 1237010180 wurde versandt",
            "Bestellung 65929970489 wurde versandt",
            "Steuer-ID: 65929970488",
            "Steuer-ID: 11223344556",
            "DE136695977",
            "ATU13585628",
            "12345678901234567",
            "WVWZZZ1JZ3W38675X",
            "WVWZZZ1JO3W386752",
            "Treffen um 12:30:45 Uhr",
            "MAC 00:1A:2B:3C:4D:5E",
            "std::vector and dead::beef",
            "Das Meeting ist am 12.03.2025.",
            "FR 41 303 265 045",
            "CHE-116.281.711",
            "Die Seriennummer L01X00T472 steht hinten",
            "Reisepass beantragen und abholen",
            "DIN-EN 1090 gilt weiterhin",
            "das MPI-MF 1965 eine Kollegialleitung",
            "Ihre Kundennummer finden Sie oben rechts",
            "Passwort vergessen?",
            "Das Passwort ist falsch",
            "Password: ********",
            "my pin is broken",
            "The token is simple",
            "Login: Max Mustermann",
        ] {
            assert!(r.find(s).iter().all(|e| !new.contains(&e.kind)), "{s}");
        }
    }
}
