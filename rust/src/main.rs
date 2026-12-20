mod spec;
mod transform;
use axum::{
    Json, Router,
    extract::{DefaultBodyLimit, State},
    http::{HeaderMap, StatusCode},
    routing::{get, post},
};
use serde_json::{Value, json};
use std::{
    env,
    io::{self, BufRead, Read, Write},
    path::Path,
    sync::{Arc, Mutex},
};
use tarnkappe::{Detector, Result};
use tokio::sync::Semaphore;

const MAX: usize = 16384;
const GUARD: &str = "/beta/litellm_basic_guardrail_api";
fn process(d: &mut Detector, op: &str, v: &Value) -> Result<Value> {
    if matches!(op, "pseudonymize" | "batch" | "redact-json") {
        return transform::run(d, op, v);
    }
    if op == GUARD {
        let Some(texts) = v["texts"].as_array() else {
            return Err("missing texts".into());
        };
        if texts.is_empty()
            || texts.len() > 32
            || ["images", "tools", "tool_calls", "files", "audio"]
                .iter()
                .any(|k| !v[k].is_null() && v[k] != json!([]))
        {
            return Ok(json!({"action":"BLOCKED","blocked_reason":"Only plain text is supported"}));
        }
        let mut out = Vec::new();
        let mut changed = false;
        let mut total = 0;
        for item in texts {
            let text = item.as_str().ok_or("invalid text")?;
            total += text.len();
            if total > MAX {
                return Err("too large".into());
            }
            if structured(text) {
                return Ok(
                    json!({"action":"BLOCKED","blocked_reason":"Structured input is unsupported"}),
                );
            }
            let report = d.analyze(text)?;
            changed |= text != report.redacted;
            out.push(report.redacted);
        }
        return Ok(if changed {
            json!({"action":"GUARDRAIL_INTERVENED","texts":out})
        } else {
            json!({"action":"NONE"})
        });
    }
    let text = v["text"].as_str().ok_or("missing text")?;
    if text.len() > MAX || structured(text) || v.as_object().is_none_or(|o| o.len() != 1) {
        return Err("expected plain text".into());
    }
    let r = d.analyze(text)?;
    match op {
        "detect" => Ok(json!({"entities":r.entities,"has_pii":!r.entities.is_empty()})),
        "redact" => Ok(json!({"text":r.redacted,"count":r.entities.len()})),
        _ => Err("unknown operation".into()),
    }
}
fn structured(s: &str) -> bool {
    s.trim_start().starts_with(['{', '['])
        && matches!(
            serde_json::from_str::<Value>(s),
            Ok(Value::Object(_) | Value::Array(_))
        )
}
#[derive(Clone)]
struct App {
    model: Arc<Mutex<Detector>>,
    capacity: Arc<Semaphore>,
    turn: Arc<Semaphore>,
    auth: Option<String>,
}
async fn endpoint(
    State(app): State<App>,
    uri: axum::http::Uri,
    headers: HeaderMap,
    body: axum::body::Bytes,
) -> std::result::Result<Json<Value>, StatusCode> {
    if let Some(key) = app.auth {
        let bearer = headers
            .get("authorization")
            .and_then(|v| v.as_bytes().strip_prefix(b"Bearer "));
        // LiteLLM's generic guardrail sends x-api-key. Restrict it to that route.
        let supplied = bearer.or_else(|| {
            if uri.path() == GUARD {
                headers.get("x-api-key").map(|v| v.as_bytes())
            } else {
                None
            }
        });
        if supplied != Some(key.as_bytes()) {
            return Err(StatusCode::UNAUTHORIZED);
        }
    }
    let v: Value = serde_json::from_slice(&body).map_err(|_| StatusCode::BAD_REQUEST)?;
    // Bound the queue after input validation. Wait asynchronously so bursts don't occupy
    // blocking threads. One detector per process, with at most 15 waiters.
    let slot = app
        .capacity
        .try_acquire_owned()
        .map_err(|_| StatusCode::SERVICE_UNAVAILABLE)?;
    let turn = tokio::time::timeout(
        std::time::Duration::from_secs(8),
        app.turn.acquire_owned(),
    )
    .await
    .map_err(|_| StatusCode::SERVICE_UNAVAILABLE)?
    .map_err(|_| StatusCode::SERVICE_UNAVAILABLE)?;
    tokio::task::spawn_blocking(move || {
        // Cancellation of a caller must not release an in-flight detector.
        let _permits = (slot, turn);
        let mut d = app
            .model
            .try_lock()
            .map_err(|_| StatusCode::SERVICE_UNAVAILABLE)?;
        let op = uri
            .path()
            .strip_prefix("/v1/pii/")
            .or_else(|| uri.path().strip_prefix("/v1/"))
            .unwrap_or(uri.path());
        process(&mut d, op, &v)
            .map(Json)
            .map_err(|_| StatusCode::UNPROCESSABLE_ENTITY)
    })
    .await
    .map_err(|_| StatusCode::INTERNAL_SERVER_ERROR)?
}
async fn serve(d: Detector) -> Result<()> {
    let host = env::var("BIND").unwrap_or_else(|_| "127.0.0.1".into());
    let port = env::var("PORT")
        .unwrap_or_else(|_| "8080".into())
        .parse::<u16>()?;
    let auth = env::var("TARNKAPPE_API_KEY").ok();
    if auth.as_ref().is_some_and(|s| s.trim().len() < 32) || (host != "127.0.0.1" && auth.is_none())
    {
        return Err("set a 32+ character TARNKAPPE_API_KEY".into());
    }
    let mut app = Router::new();
    for (op, _, _) in spec::OPS {
        app = app.route(&format!("/v1/pii/{op}"), post(endpoint));
    }
    let app = app
        .route("/openapi.json", get(|| async { Json(spec::openapi()) }))
        .route(
            "/docs",
            get(|| async { axum::response::Html(include_str!("../docs.html")) }),
        )
        .route("/healthz", get(|| async { Json(json!({"status":"ok"})) }))
        .route("/v1/detect", post(endpoint))
        .route("/v1/redact", post(endpoint))
        .route(GUARD, post(endpoint))
        .layer(DefaultBodyLimit::max(65536))
        .with_state(App {
            model: Arc::new(Mutex::new(d)),
            capacity: Arc::new(Semaphore::new(16)),
            turn: Arc::new(Semaphore::new(1)),
            auth,
        });
    axum::serve(
        tokio::net::TcpListener::bind((host.as_str(), port)).await?,
        app,
    )
    .await?;
    Ok(())
}
fn rpc(d: &mut Detector, v: Value) -> Option<Value> {
    let id = v["id"].clone();
    if id.is_null() {
        return None;
    }
    let result = match v["method"].as_str()? {
        "initialize" => {
            json!({"protocolVersion":"2025-06-18","capabilities":{"tools":{}},"serverInfo":{"name":"tarnkappe","version":env!("CARGO_PKG_VERSION")}})
        }
        "ping" => json!({}),
        "tools/list" => {
            let tools=spec::OPS.map(|(op,name,desc)|json!({"name":name,"description":desc,"inputSchema":spec::schema(op)}));
            json!({"tools":tools})
        }
        "tools/call" => {
            let p = &v["params"];
            let Some((op, _, _)) = spec::OPS
                .iter()
                .find(|(_, name, _)| Some(*name) == p["name"].as_str())
            else {
                return Some(
                    json!({"jsonrpc":"2.0","id":id,"error":{"code":-32602,"message":"Unknown tool"}}),
                );
            };
            match process(d, op, &p["arguments"]) {
                Ok(x) => json!({"content":[{"type":"text","text":x.to_string()}]}),
                Err(_) => {
                    json!({"isError":true,"content":[{"type":"text","text":"Cannot process input"}]})
                }
            }
        }
        _ => {
            return Some(
                json!({"jsonrpc":"2.0","id":id,"error":{"code":-32601,"message":"Method not found"}}),
            );
        }
    };
    Some(json!({"jsonrpc":"2.0","id":id,"result":result}))
}
#[tokio::main]
async fn main() -> Result<()> {
    let op = env::args().nth(1).unwrap_or_default();
    if !matches!(
        op.as_str(),
        "detect" | "redact" | "pseudonymize" | "serve" | "mcp"
    ) {
        return Err("usage: tarnkappe detect|redact|pseudonymize|serve|mcp".into());
    }
    let path = env::var("TARNKAPPE_MODEL").unwrap_or_else(|_| "target/model".into());
    let mut d = Detector::load(Path::new(&path))?;
    d.analyze("ready")?;
    match op.as_str() {
        "serve" => serve(d).await?,
        "mcp" => {
            for line in io::stdin().lock().lines() {
                let reply = match serde_json::from_str(&line?) {
                    Ok(v) => rpc(&mut d, v),
                    Err(_) => Some(
                        json!({"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"Parse error"}}),
                    ),
                };
                if let Some(r) = reply {
                    println!("{r}");
                    io::stdout().flush()?
                }
            }
        }
        _ => {
            let mut text = String::new();
            io::stdin().take(MAX as u64 + 1).read_to_string(&mut text)?;
            println!("{}", process(&mut d, &op, &json!({"text":text}))?);
        }
    }
    Ok(())
}
