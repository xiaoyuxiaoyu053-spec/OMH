//! HTTP client for the self-hosted MyPlatform MVP API.
//! This crate deliberately knows nothing about Roblox account credentials.
use serde::{Deserialize, Serialize};
use std::{path::Path, time::Duration};

#[derive(Debug, Clone)]
pub struct PlatformClient { base: String, token: Option<String>, agent: ureq::Agent }
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct User { pub id: String, pub username: String }
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AuthResponse { pub token: String, pub token_type: String, pub expires_in: u64, pub user: User }
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Game { pub id: String, pub name: String, #[serde(default)] pub description: String, #[serde(default)] pub version: u64, #[serde(default)] pub size: u64, #[serde(default)] pub sha256: Option<String>, #[serde(default)] pub published: Option<bool> }
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GameList { pub games: Vec<Game> }
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct UploadResult { pub id: String, pub filename: String, pub size: u64, pub sha256: String, pub version: u64 }
#[derive(Debug, Clone, Serialize, Deserialize)]
struct ErrorBody { error: String }

impl PlatformClient {
    pub fn new(base_url: impl Into<String>) -> Result<Self, String> {
        let mut base = base_url.into().trim().trim_end_matches('/').to_string();
        if !(base.starts_with("https://") || base.starts_with("http://")) { return Err("Platform URL must start with https:// or http://".into()); }
        if base.len() > 2048 { return Err("Platform URL is too long".into()); }
        // Avoid accidentally sending credentials to an arbitrary non-HTTP scheme.
        base.shrink_to_fit();
        let agent = ureq::Agent::config_builder().timeout_global(Some(Duration::from_secs(120))).http_status_as_error(false).user_agent(concat!("rustudio-platform/", env!("CARGO_PKG_VERSION"))).build().into();
        Ok(Self { base, token: None, agent })
    }
    pub fn set_token(&mut self, token: impl Into<String>) { self.token = Some(token.into()); }
    pub fn clear_token(&mut self) { self.token = None; }
    pub fn base_url(&self) -> &str { &self.base }

    pub fn register(&mut self, username: &str, password: &str) -> Result<User, String> { self.authenticate("/api/register", username, password) }
    pub fn login(&mut self, username: &str, password: &str) -> Result<User, String> { self.authenticate("/api/login", username, password) }
    fn authenticate(&mut self, path: &str, username: &str, password: &str) -> Result<User, String> {
        let body = serde_json::to_vec(&serde_json::json!({"username":username,"password":password})).map_err(|e|e.to_string())?;
        let value: AuthResponse = self.json("POST", path, None, Some(body))?;
        self.token = Some(value.token);
        Ok(value.user)
    }
    pub fn create_game(&self, name: &str, description: &str) -> Result<Game, String> {
        let body = serde_json::to_vec(&serde_json::json!({"name":name,"description":description})).map_err(|e|e.to_string())?;
        self.json("POST", "/api/games", self.auth_header()?, Some(body))
    }
    pub fn list_games(&self) -> Result<Vec<Game>, String> {
        let r: GameList = self.json("GET", "/api/games", self.auth_header()?, None)?; Ok(r.games)
    }
    pub fn publish(&self, id: &str) -> Result<(), String> {
        let _: serde_json::Value = self.json("POST", &format!("/api/games/{}/publish", safe_id(id)?), self.auth_header()?, Some(b"{}".to_vec()))?; Ok(())
    }
    pub fn upload_place(&self, id: &str, path: &Path) -> Result<UploadResult, String> {
        let id = safe_id(id)?;
        let ext = path.extension().and_then(|x|x.to_str()).unwrap_or("").to_ascii_lowercase();
        if ext != "rbxl" && ext != "rbxlx" { return Err("Only .rbxl and .rbxlx files can be uploaded".into()); }
        let bytes = std::fs::read(path).map_err(|e|format!("Read place file: {e}"))?;
        if bytes.is_empty() || bytes.len() > 256 * 1024 * 1024 { return Err("Place file must be between 1 byte and 256 MiB".into()); }
        let filename = path.file_name().and_then(|x|x.to_str()).unwrap_or("place.rbxl");
        let encoded = percent_encode(filename.as_bytes());
        let url = format!("/api/games/{id}/file?filename={encoded}");
        let req = self.agent.put(format!("{}{url}", self.base)).header("Authorization", &format!("Bearer {}", self.token.as_deref().ok_or("Not logged in")?)).header("Content-Type", "application/octet-stream");
        let mut response = req.send(bytes).map_err(|e|format!("Upload failed: {e}"))?;
        let data = response.body_mut().read_to_vec().map_err(|e|e.to_string())?;
        decode_json(response.status().as_u16(), &data)
    }
    pub fn download_place(&self, id: &str, destination: &Path) -> Result<(), String> {
        let id = safe_id(id)?;
        let mut req = self.agent.get(format!("{}/api/games/{id}/download", self.base));
        if let Some(t) = &self.token { req = req.header("Authorization", &format!("Bearer {t}")); }
        let mut response = req.call().map_err(|e|format!("Download failed: {e}"))?;
        let bytes = response.body_mut().with_config().limit(256 * 1024 * 1024).read_to_vec().map_err(|e|e.to_string())?;
        if bytes.is_empty() { return Err("Server returned an empty place file".into()); }
        if let Some(parent) = destination.parent() { std::fs::create_dir_all(parent).map_err(|e|e.to_string())?; }
        let temp = destination.with_extension("download.tmp");
        std::fs::write(&temp, &bytes).map_err(|e|e.to_string())?;
        std::fs::rename(&temp, destination).map_err(|e|e.to_string())?;
        Ok(())
    }
    fn auth_header(&self) -> Result<Option<&str>, String> { self.token.as_deref().map(Some).ok_or_else(||"Not logged in".into()) }
    fn json<T: for<'de> Deserialize<'de>>(&self, method: &str, path: &str, token: Option<&str>, body: Option<Vec<u8>>) -> Result<T, String> {
        let url = format!("{}{}",self.base,path);
        // ureq 3 uses different RequestBuilder body states for POST and GET.
        // Keep each builder inside its own match arm so their types do not need
        // to unify. POST requests in this client always carry a JSON body.
        let mut response = match (method, body) {
            ("POST", Some(b)) => {
                let mut req = self.agent.post(&url);
                if let Some(t) = token {
                    req = req.header("Authorization", &format!("Bearer {t}"));
                }
                req.header("Content-Type", "application/json")
                    .send(b)
                    .map_err(|e| e.to_string())?
            }
            ("GET", None) => {
                let mut req = self.agent.get(&url);
                if let Some(t) = token {
                    req = req.header("Authorization", &format!("Bearer {t}"));
                }
                req.call().map_err(|e| e.to_string())?
            }
            ("POST", None) => return Err("POST request requires a JSON body".into()),
            ("GET", Some(_)) => return Err("GET request cannot contain a body".into()),
            _ => return Err("Unsupported HTTP method".into()),
        };
        let status=response.status().as_u16(); let data=response.body_mut().read_to_vec().map_err(|e|e.to_string())?;
        decode_json(status,&data)
    }
}
fn safe_id(id: &str) -> Result<&str,String> { if id.is_empty() || id.len()>64 || !id.bytes().all(|b|b.is_ascii_alphanumeric()) { Err("Invalid game ID".into()) } else { Ok(id) } }
fn decode_json<T: for<'de> Deserialize<'de>>(status:u16,data:&[u8])->Result<T,String>{
    if !(200..300).contains(&status) { let message=serde_json::from_slice::<ErrorBody>(data).map(|x|x.error).unwrap_or_else(|_|String::from_utf8_lossy(data).into_owned()); return Err(format!("Platform API HTTP {status}: {message}")); }
    serde_json::from_slice(data).map_err(|e|format!("Invalid platform API response: {e}"))
}

fn percent_encode(bytes: &[u8]) -> String {
    let mut out = String::with_capacity(bytes.len());
    for &b in bytes {
        if b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.' | b'~') { out.push(b as char); }
        else { out.push_str(&format!("%{b:02X}")); }
    }
    out
}
