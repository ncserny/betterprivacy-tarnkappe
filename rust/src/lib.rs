//! CPU inference for the four-language Tarnkappe 0.8.2 tagger.
mod rules;
use ort::{session::Session, value::Tensor};
use regex::Regex;
use serde::Serialize;
use std::{collections::HashMap, fs, path::Path};
pub type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;
const TYPES: [&str; 7] = [
    "PERSON", "ORG", "LOCATION", "STREET", "ZIP", "EMAIL", "PHONE",
];

struct Vocabulary {
    words: Vec<u8>,
    index: Vec<(u32, u32)>,
    table: Vec<f32>,
}
impl Vocabulary {
    fn load(dir: &Path, lang: &str) -> Result<Self> {
        let words = fs::read(dir.join(format!("{lang}.lex")))?;
        let bytes = fs::read(dir.join(format!("{lang}.idx")))?;
        let (records, remainder) = bytes.as_chunks::<8>();
        let mut index = Vec::with_capacity(records.len());
        let mut offset = 0;
        for pair in records {
            let end = u32::from_le_bytes(pair[..4].try_into()?);
            let row = u32::from_le_bytes(pair[4..].try_into()?);
            if row > 20000 || end < offset {
                return Err("invalid vector index".into());
            }
            index.push((end, row));
            offset = end;
        }
        if offset as usize != words.len() || !remainder.is_empty() {
            return Err("vocabulary size mismatch".into());
        }
        let data = fs::read(dir.join(format!("{lang}.f32")))?;
        if data.len() != 20001 * 300 * 4 {
            return Err("vector size mismatch".into());
        }
        let table = data
            .as_chunks::<4>()
            .0
            .iter()
            .map(|x| f32::from_le_bytes(*x))
            .collect();
        Ok(Self {
            words,
            index,
            table,
        })
    }
    fn lookup(&self, word: &str) -> usize {
        let at = |i: usize| {
            let start = if i == 0 {
                0
            } else {
                self.index[i - 1].0 as usize
            };
            &self.words[start..self.index[i].0 as usize]
        };
        let mut lo = 0;
        let mut hi = self.index.len();
        while lo < hi {
            let mid = lo + (hi - lo) / 2;
            match at(mid).cmp(word.as_bytes()) {
                std::cmp::Ordering::Less => lo = mid + 1,
                std::cmp::Ordering::Greater => hi = mid,
                std::cmp::Ordering::Equal => return self.index[mid].1 as usize,
            }
        }
        0
    }
}
#[derive(Serialize, Debug)]
pub struct Entity {
    #[serde(rename = "type")]
    pub kind: &'static str,
    pub start: usize,
    pub end: usize,
}
#[derive(Serialize, Debug)]
pub struct Report {
    pub entities: Vec<Entity>,
    pub redacted: String,
}
pub struct Detector {
    session: Session,
    vocab: Vec<Vocabulary>,
    token: Regex,
    rules: rules::Rules,
    thresholds: [f32; 7],
}
impl Detector {
    pub fn load(dir: &Path) -> Result<Self> {
        let session = Session::builder()?
            .with_intra_threads(1)?
            .with_inter_threads(1)?
            .commit_from_file(dir.join("tagger.int8.onnx"))?;
        let vocab = ["en", "de", "fr", "es"]
            .into_iter()
            .map(|l| Vocabulary::load(dir, l))
            .collect::<Result<_>>()?;
        let t: HashMap<String, f32> =
            serde_json::from_slice(&fs::read(dir.join("thresholds.json"))?)?;
        let mut thresholds = [0.; 7];
        for (i, key) in TYPES.iter().enumerate() {
            thresholds[i] = *t.get(*key).ok_or("missing threshold")?;
        }
        Ok(Self {
            session,
            vocab,
            thresholds,
            token: Regex::new(r"[\p{L}\p{N}_]+|[^\p{L}\p{N}_\s]|\n+")?,
            rules: rules::Rules::new()?,
        })
    }
    pub fn analyze(&mut self, text: &str) -> Result<Report> {
        let mut spans = self.model(text)?;
        spans
            .retain(|e| e.kind != "PHONE" || !self.rules.invalid_identifier(&text[e.start..e.end]));
        // A name, company or place has letters: "88123" is none of them.
        spans.retain(|e| {
            let letters = |w: &[char]| w.iter().all(|c| c.is_alphabetic());
            let chars: Vec<char> = text[e.start..e.end].chars().collect();
            !self.rules.identifier_label(text, e)
                && (!matches!(e.kind, "PERSON" | "ORG" | "LOCATION")
                    || chars.windows(2).any(letters))
        });
        spans.extend(self.rules.find(text));
        self.rules.add_postcodes(text, &mut spans);
        Ok(render(text, spans))
    }
    // Internal offsets are UTF-8 bytes. Expose Unicode scalar offsets at the API boundary.
    pub fn model(&mut self, text: &str) -> Result<Vec<Entity>> {
        let tokens: Vec<_> = self.token.find_iter(text).collect();
        let mut spans: Vec<Entity> = Vec::new();
        // Only store row indices for the duration of this call.
        let mut cache: HashMap<&str, [usize; 4]> = HashMap::new();
        let mut start = 0;
        while start < tokens.len() {
            let mut end = (start + 320).min(tokens.len());
            if end < tokens.len() {
                let range = (start + 161..=end).rev();
                end = range
                    .clone()
                    .find(|&i| tokens[i - 1].as_str().starts_with('\n'))
                    .or_else(|| {
                        range.into_iter().find(|&i| {
                            matches!(tokens[i - 1].as_str(), "." | "!" | "?")
                                && tokens[i - 1].end() < tokens[i].start()
                        })
                    })
                    .unwrap_or(end);
            }
            let window = &tokens[start..end];
            let n = window.len();
            let mut words = Vec::with_capacity(n);
            let mut chars = vec![0i64; n * 20];
            let mut vectors = Vec::with_capacity(n * 1200);
            for (i, m) in window.iter().enumerate() {
                let raw = m.as_str();
                let token = if raw.starts_with('\n') { "\n" } else { raw };
                words.push((crc32fast::hash(token.to_lowercase().as_bytes()) % 29999 + 1) as i64);
                for (j, c) in token.chars().take(20).enumerate() {
                    let v = c as i64;
                    chars[i * 20 + j] = if (1..256).contains(&v) {
                        v
                    } else {
                        256 + v % 64
                    };
                }
                let rows = cache.entry(raw).or_insert_with(|| {
                    let lower = raw.to_lowercase();
                    let mut it = raw.chars();
                    let title =
                        it.next().unwrap().to_uppercase().to_string() + &it.as_str().to_lowercase();
                    std::array::from_fn(|k| {
                        [raw, &lower, &title]
                            .into_iter()
                            .map(|w| self.vocab[k].lookup(w))
                            .find(|&r| r != 0)
                            .unwrap_or(0)
                    })
                });
                for (v, &row) in self.vocab.iter().zip(rows.iter()) {
                    vectors.extend_from_slice(&v.table[row * 300..row * 300 + 300]);
                }
            }
            let out = self.session.run(ort::inputs![
 "words"=>Tensor::from_array(([1,n],words))?,
 "chars"=>Tensor::from_array(([1,n,20],chars))?,
 "vecs"=>Tensor::from_array(([1,n,1200],vectors))?])?;
            let (_, logits) = out[0].try_extract_tensor::<f32>()?;
            if logits.len() != n * 15 {
                return Err("unexpected model output".into());
            }
            let mut previous = None;
            for (m, l) in window.iter().zip(logits.as_chunks::<15>().0) {
                let max = l.iter().copied().fold(f32::NEG_INFINITY, f32::max);
                let mut p = [0f32; 15];
                for (dest, x) in p.iter_mut().zip(l) {
                    *dest = (x - max).exp();
                }
                let sum = p.iter().sum::<f32>();
                if !sum.is_finite() {
                    return Err("invalid logits".into());
                }
                let weight = |i: usize| p[1 + 2 * i] + p[2 + 2 * i];
                let best = (1..7).fold(0, |a, b| if weight(b) > weight(a) { b } else { a });
                if m.as_str().starts_with('\n') || 1. - p[0] / sum < self.thresholds[best] {
                    previous = None;
                    continue;
                }
                if previous == Some(best) && p[1 + 2 * best] < p[2 + 2 * best] {
                    spans.last_mut().unwrap().end = m.end();
                } else {
                    spans.push(Entity {
                        kind: TYPES[best],
                        start: m.start(),
                        end: m.end(),
                    });
                }
                previous = Some(best);
            }
            start = end;
        }
        Ok(spans)
    }
}
// Union overlapping matches so a partial model match never exposes a rule's suffix.
fn render(text: &str, mut spans: Vec<Entity>) -> Report {
    spans.sort_by_key(|s| (s.start, std::cmp::Reverse(s.end)));
    let mut entities: Vec<Entity> = Vec::new();
    for s in spans {
        if let Some(last) = entities.last_mut()
            && s.start < last.end
        {
            if s.end - s.start >= last.end - last.start {
                last.kind = s.kind;
            }
            last.end = last.end.max(s.end);
        } else {
            entities.push(s);
        }
    }
    let mut redacted = String::new();
    let (mut pos, mut count) = (0, 0);
    for e in &mut entities {
        redacted.push_str(&text[pos..e.start]);
        redacted.push_str(&format!("[{}]", e.kind));
        count += text[pos..e.start].chars().count();
        let len = text[e.start..e.end].chars().count();
        pos = e.end;
        e.start = count;
        count += len;
        e.end = count;
    }
    redacted.push_str(&text[pos..]);
    Report { entities, redacted }
}
