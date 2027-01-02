//! One processor per request. Never retain identifiers between clients.
use crate::{MAX, structured};
use serde::Deserialize;
use serde_json::{Value, json};
use std::collections::HashMap;
use tarnkappe::{Detector, Result};

#[derive(Default, Deserialize, Clone, Copy)]
#[serde(rename_all = "lowercase")]
enum Mode {
    #[default]
    Redact,
    Pseudonymize,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Batch {
    texts: Vec<String>,
    #[serde(default)]
    mode: Mode,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Document {
    data: Value,
    #[serde(default)]
    mode: Mode,
}

#[derive(Default)]
struct Labels {
    by_kind: HashMap<&'static str, HashMap<String, usize>>,
    count: usize,
}
impl Labels {
    fn label(&mut self, mode: Mode, kind: &'static str, original: &str) -> String {
        self.count += 1;
        match mode {
            Mode::Redact => format!("[{kind}]"),
            Mode::Pseudonymize => {
                let entries = self.by_kind.entry(kind).or_default();
                let next = entries.len() + 1;
                let id = *entries.entry(original.into()).or_insert(next);
                format!("[{kind}_{id}]")
            }
        }
    }
}
#[derive(Default)]
struct Request {
    labels: Labels,
    bytes: usize,
    fields: usize,
}
impl Request {
    fn text(
        &mut self,
        detector: &mut Detector,
        text: &str,
        mode: Mode,
        field: &str,
    ) -> Result<String> {
        self.bytes += text.len();
        self.fields += 1;
        if self.bytes > MAX || self.fields > 128 || structured(text) {
            return Err("unsupported input".into());
        }
        if text.trim().is_empty() {
            return Ok(text.to_owned());
        }
        let kind = match field.to_ascii_lowercase().as_str() {
            "first_name" | "firstname" => Some("FIRST_NAME"),
            "last_name" | "lastname" => Some("LAST_NAME"),
            "full_name" | "fullname" | "customer_name" => Some("PERSON"),
            "email" | "email_address" => Some("EMAIL"),
            "phone" | "phone_number" | "mobile" => Some("PHONE"),
            "iban" => Some("IBAN"),
            "tax_id" | "vat_id" | "vat_number" => Some("TAX_ID"),
            "vin" => Some("VEHICLE_ID"),
            "date_of_birth" | "birth_date" | "birthdate" | "dob" | "birthday" => {
                Some("DATE_OF_BIRTH")
            }
            "license_plate" | "licence_plate" | "number_plate" => Some("LICENSE_PLATE"),
            "customer_id" | "customer_number" | "account_number" | "member_id" => {
                Some("CUSTOMER_ID")
            }
            "password" | "passwd" | "api_key" | "secret" | "token" | "pin" => Some("CREDENTIAL"),
            "postal_code" | "postcode" | "zip" | "zip_code" => Some("ZIP"),
            "address" | "street" | "street_address" => Some("STREET"),
            _ => None,
        };
        if let Some(kind) = kind {
            return Ok(self.labels.label(mode, kind, text));
        }
        let report = detector.analyze(text)?;
        if matches!(mode, Mode::Redact) {
            self.labels.count += report.entities.len();
            return Ok(report.redacted);
        }
        let mut offsets: Vec<_> = text.char_indices().map(|(i, _)| i).collect();
        offsets.push(text.len());
        let mut masked = String::new();
        let mut cursor = 0;
        for entity in report.entities {
            let start = offsets[entity.start];
            let end = offsets[entity.end];
            masked.push_str(&text[cursor..start]);
            masked.push_str(&self.labels.label(mode, entity.kind, &text[start..end]));
            cursor = end;
        }
        masked.push_str(&text[cursor..]);
        Ok(masked)
    }
    fn visit(
        &mut self,
        d: &mut Detector,
        value: &mut Value,
        mode: Mode,
        key: &str,
        depth: usize,
    ) -> Result<()> {
        if depth > 16 {
            return Err("too deep".into());
        }
        match value {
            Value::String(s) => *s = self.text(d, s, mode, key)?,
            Value::Array(values) => {
                for v in values {
                    self.visit(d, v, mode, key, depth + 1)?
                }
            }
            Value::Object(map) => {
                for (k, v) in map {
                    self.visit(d, v, mode, k, depth + 1)?
                }
            }
            _ => {}
        }
        Ok(())
    }
}
pub fn run(d: &mut Detector, op: &str, v: &Value) -> Result<Value> {
    let mut req = Request::default();
    match op {
        "pseudonymize" if v.as_object().is_some_and(|o| o.len() == 1) => {
            let result = req.text(
                d,
                v["text"].as_str().ok_or("missing text")?,
                Mode::Pseudonymize,
                "",
            )?;
            Ok(json!({"text":result,"count":req.labels.count}))
        }
        "batch" => {
            let batch: Batch = serde_json::from_value(v.clone())?;
            if !(1..=32).contains(&batch.texts.len()) {
                return Err("invalid size".into());
            }
            let results = batch
                .texts
                .iter()
                .map(|s| req.text(d, s, batch.mode, ""))
                .collect::<Result<Vec<_>>>()?;
            Ok(json!({"texts":results,"count":req.labels.count}))
        }
        "redact-json" => {
            let mut doc: Document = serde_json::from_value(v.clone())?;
            if !(doc.data.is_object() || doc.data.is_array()) {
                return Err("invalid root".into());
            }
            req.visit(d, &mut doc.data, doc.mode, "", 0)?;
            Ok(json!({"data":doc.data,"count":req.labels.count}))
        }
        _ => Err("invalid operation".into()),
    }
}
