use serde_json::{Value, json};
pub fn schema(op: &str) -> Value {
    let (key, kind) = match op {
        "batch" => (
            "texts",
            json!({"type":"array","minItems":1,"maxItems":32,"items":{"type":"string"}}),
        ),
        "redact-json" => ("data", json!({"type":["object","array"]})),
        _ => ("text", json!({"type":"string"})),
    };
    let mut props = json!({(key):kind});
    if key != "text" {
        props["mode"] = json!({"enum":["redact","pseudonymize"],"default":"redact"})
    }
    json!({"type":"object","properties":props,"required":[key],"additionalProperties":false})
}
/// Entity types the detector reports. New types may be added in any release.
pub const TYPES: [&str; 17] = [
    "PERSON",
    "ORG",
    "LOCATION",
    "STREET",
    "ZIP",
    "EMAIL",
    "PHONE",
    "IBAN",
    "CREDIT_CARD",
    "IP_ADDRESS",
    "NATIONAL_ID",
    "TAX_ID",
    "VEHICLE_ID",
    "DATE_OF_BIRTH",
    "LICENSE_PLATE",
    "CUSTOMER_ID",
    "CREDENTIAL",
];
pub const OPS: [(&str, &str, &str); 5] = [
    (
        "detect",
        "detect_pii",
        "Find personal data in plain text. Offsets count Unicode characters.",
    ),
    (
        "redact",
        "redact_pii",
        "Mask detected personal data in plain text. Review for misses.",
    ),
    (
        "pseudonymize",
        "pseudonymize_pii",
        "Replace repeated exact matches of the same type with numbered labels within one request.",
    ),
    (
        "batch",
        "redact_batch",
        "Mask 1–32 texts in order. Optional pseudonymize mode shares labels across the batch.",
    ),
    (
        "redact-json",
        "redact_json",
        "Mask nested string values. Keys and non-string values remain visible.",
    ),
];
pub fn openapi() -> Value {
    let mut paths = json!({});
    for (op, _, desc) in OPS {
        let key = match op {
            "batch" => "texts",
            "redact-json" => "data",
            _ => "text",
        };
        let result = if op == "detect" {
            json!({"type":"object","required":["entities","has_pii"],"properties":{"has_pii":{"type":"boolean"},"entities":{"type":"array","items":{"type":"object","required":["type","start","end"],"properties":{"type":{"type":"string","examples":TYPES,"description":"Entity type. NATIONAL_ID covers national identity and social insurance numbers, TAX_ID tax and VAT numbers, VEHICLE_ID vehicle identification numbers, IP_ADDRESS IPv4 and IPv6. New types may be added, so accept unknown values."},"start":{"type":"integer"},"end":{"type":"integer"}}}}}})
        } else {
            json!({"type":"object","required":[key,"count"],"properties":{(key):schema(op)["properties"][key],"count":{"type":"integer","minimum":0}}})
        };
        paths[format!("/v1/pii/{op}")] = json!({"post":{"operationId":op,"summary":desc,
            "requestBody":{"required":true,"content":{"application/json":{"schema":schema(op)}}},
            "responses":{"200":{"description":"Processed","content":{"application/json":{"schema":result}}},
            "400":{"description":"Malformed JSON"},"401":{"description":"Invalid bearer key"},"413":{"description":"Body exceeds 64 KiB"},
            "422":{"description":"Invalid input or limit exceeded"},"503":{"description":"Busy. Retry later."}}}});
    }
    json!({"openapi":"3.1.0","info":{"title":"BetterPrivacy · Tarnkappe","version":env!("CARGO_PKG_VERSION"),"description":"Preview. Limit 16 KiB of text per request. Review results for missed data. A local loopback server without a key accepts unauthenticated requests."},
    "components":{"securitySchemes":{"bearer":{"type":"http","scheme":"bearer"}}},"security":[{"bearer":[]}],"paths":paths})
}
