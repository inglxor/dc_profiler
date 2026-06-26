from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional


@dataclass
class Author:
    nickname: str
    user_id: Optional[str] = None
    ip: Optional[str] = None
    is_fixed: bool = False


@dataclass
class Comment:
    comment_id: int
    post_id: int
    body: str
    created_at: str = ""
    parent_id: Optional[int] = None
    depth: int = 0
    author: Author = field(default_factory=lambda: Author(nickname=""))
    is_deleted: bool = False

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class Post:
    post_id: int
    title: str
    url: str
    category: str = ""
    body: str = ""
    created_at: str = ""
    views: int = 0
    recommendations: int = 0
    comment_count: int = 0
    comments: List[Comment] = field(default_factory=list)
    is_recommended: bool = False
    content_status: str = "metadata"
    author: Author = field(default_factory=lambda: Author(nickname=""))

    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class Analysis:
    post_id: int
    cleaned_text: str
    normalized_text: str
    concepts: List[str]
    topics: List[str]
    information_score: float
    reasons: List[str]
    is_information: bool

    def to_dict(self) -> Dict:
        return asdict(self)
