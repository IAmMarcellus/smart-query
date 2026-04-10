pub mod corpus;
pub mod error;
pub mod query;
pub mod result;

pub use crate::corpus::{LineMap, TextDocument};
pub use crate::error::{Result, SmartQueryError};
pub use crate::query::{SearchMode, SearchRequest, MVP_COMMANDS};
pub use crate::result::{HitSource, RawHit, SourceRange};
