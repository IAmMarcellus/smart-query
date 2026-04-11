use std::{collections::BTreeMap, time::SystemTime};

use smart_query_core::{DocumentSlice, TextDocument};
use time::macros::format_description;
use time::{OffsetDateTime, UtcOffset};

pub(crate) fn human_size(size_bytes: u64) -> String {
    const UNITS: &[(&str, u64)] = &[("GB", 1_073_741_824), ("MB", 1_048_576), ("KB", 1024)];

    for (unit, divisor) in UNITS {
        if size_bytes >= *divisor {
            let value = size_bytes as f64 / *divisor as f64;
            return format!("{value:.1} {unit}");
        }
    }

    format!("{size_bytes} B")
}

pub(crate) fn format_timestamp_iso(timestamp: SystemTime) -> Result<String, String> {
    let timestamp = OffsetDateTime::from(timestamp).to_offset(UtcOffset::UTC);
    let format = format_description!(
        "[year]-[month repr:numerical padding:zero]-[day padding:zero]T[hour]:[minute]:[second]Z"
    );

    timestamp
        .format(&format)
        .map_err(|error| format!("failed to format timestamp: {error}"))
}

pub(crate) fn format_timestamp_for_ls(timestamp: SystemTime) -> Result<String, String> {
    let format = format_description!("[month repr:short] [day padding:space] [hour]:[minute]");
    let local_offset = UtcOffset::current_local_offset().unwrap_or(UtcOffset::UTC);
    let timestamp = OffsetDateTime::from(timestamp).to_offset(local_offset);

    timestamp
        .format(&format)
        .map_err(|error| format!("failed to format timestamp: {error}"))
}

pub(crate) fn format_timestamp_for_status(timestamp: SystemTime) -> Result<String, String> {
    let format = format_description!(
        "[year]-[month repr:numerical padding:zero]-[day padding:zero] [hour]:[minute] UTC"
    );
    let timestamp = OffsetDateTime::from(timestamp).to_offset(UtcOffset::UTC);

    timestamp
        .format(&format)
        .map_err(|error| format!("failed to format timestamp: {error}"))
}

fn system_time_from_unix_seconds(timestamp: u64) -> Result<SystemTime, String> {
    let timestamp = i64::try_from(timestamp)
        .map_err(|_| format!("timestamp `{timestamp}` is too large to format"))?;
    let timestamp = OffsetDateTime::from_unix_timestamp(timestamp)
        .map_err(|error| format!("failed to parse timestamp `{timestamp}`: {error}"))?;

    Ok(SystemTime::from(timestamp))
}

pub(crate) fn format_unix_seconds_iso(timestamp: u64) -> Result<String, String> {
    format_timestamp_iso(system_time_from_unix_seconds(timestamp)?)
}

pub(crate) fn format_unix_seconds_for_ls(timestamp: u64) -> Result<String, String> {
    format_timestamp_for_ls(system_time_from_unix_seconds(timestamp)?)
}

pub(crate) fn format_unix_seconds_for_status(timestamp: u64) -> Result<String, String> {
    format_timestamp_for_status(system_time_from_unix_seconds(timestamp)?)
}

pub(crate) struct PathFormatter {
    collection_name: Option<String>,
    collection_paths_by_repo: BTreeMap<String, String>,
}

impl PathFormatter {
    pub(crate) fn new(documents: &[TextDocument], collection_name: Option<&str>) -> Self {
        let collection_paths_by_repo = documents
            .iter()
            .filter_map(|document| {
                Some((
                    document.path().to_str()?.to_owned(),
                    document.collection_path().to_str()?.to_owned(),
                ))
            })
            .collect();

        Self {
            collection_name: collection_name.map(str::to_owned),
            collection_paths_by_repo,
        }
    }

    pub(crate) fn display_document_path(&self, document: &TextDocument) -> String {
        match (
            self.collection_name.as_deref(),
            document.collection_path().to_str(),
            document.path().to_str(),
        ) {
            (Some(collection), Some(collection_path), _) => {
                format!("qmd://{collection}/{collection_path}")
            }
            (None, _, Some(path)) => path.to_owned(),
            _ => document.path().display().to_string(),
        }
    }

    pub(crate) fn display_path(&self, repo_path: &str) -> String {
        match (
            self.collection_name.as_deref(),
            self.collection_paths_by_repo.get(repo_path),
        ) {
            (Some(collection), Some(collection_path)) => {
                format!("qmd://{collection}/{collection_path}")
            }
            _ => repo_path.to_owned(),
        }
    }

    pub(crate) fn rewrite_slice(&self, mut slice: DocumentSlice) -> DocumentSlice {
        slice.source.path = self.display_path(&slice.source.path);
        slice
    }
}
