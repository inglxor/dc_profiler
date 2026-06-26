import json
import os
import re
import time
from datetime import datetime
from typing import Dict, Iterable, List, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from .models import Author, Post


BASE_URL = "https://gall.dcinside.com"
LIST_URL = BASE_URL + "/mgallery/board/lists/"
VIEW_URL = BASE_URL + "/mgallery/board/view/"
INTEGER_PATTERN = re.compile(r"[^\d]")


class CoffeeGalleryCollector:
    def __init__(self, delay: float = 1.2, session: Optional[requests.Session] = None):
        self.delay = delay
        self.session = session or requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (compatible; dc-profiler-research/0.1; "
                    "+https://github.com/inglxor/dc_profiler)"
                ),
                "Referer": LIST_URL + "?id=coffee",
            }
        )

    def _get(self, url: str, params=None) -> str:
        response = self.session.get(url, params=params, timeout=20)
        response.raise_for_status()
        # DC 페이지는 UTF-8을 명시한다. apparent_encoding은 한국어를 종종
        # 잘못 추측하여 수집 결과 전체를 mojibake로 만들 수 있다.
        response.encoding = "utf-8"
        time.sleep(self.delay)
        return response.text

    @staticmethod
    def _integer(text: str) -> int:
        value = INTEGER_PATTERN.sub("", text or "")
        return int(value) if value else 0

    def list_posts(self, page: int = 1) -> List[Post]:
        html = self._get(LIST_URL, params={"id": "coffee", "page": page})
        soup = BeautifulSoup(html, "html.parser")
        posts: List[Post] = []

        for row in soup.select("tr.ub-content"):
            post_id = self._integer(row.get("data-no", ""))
            title_link = row.select_one("td.gall_tit a[href*='/board/view']")
            if not post_id or title_link is None:
                continue

            writer = row.select_one(".gall_writer")
            user_id = writer.get("data-uid") if writer else None
            nickname = writer.get("data-nick", "") if writer else ""
            ip = writer.get("data-ip") if writer else None
            href = urljoin(BASE_URL, title_link.get("href", ""))
            category_node = row.select_one(".gall_subject")
            date_node = row.select_one(".gall_date")
            view_node = row.select_one(".gall_count")
            recommend_node = row.select_one(".gall_recommend")
            comment_node = row.select_one(".reply_num")

            posts.append(
                Post(
                    post_id=post_id,
                    title=title_link.get_text(" ", strip=True),
                    url=href,
                    category=category_node.get_text(" ", strip=True) if category_node else "",
                    created_at=(
                        date_node.get("title") or date_node.get_text(" ", strip=True)
                        if date_node
                        else ""
                    ),
                    views=self._integer(view_node.get_text() if view_node else ""),
                    recommendations=self._integer(
                        recommend_node.get_text() if recommend_node else ""
                    ),
                    comment_count=self._integer(
                        comment_node.get_text() if comment_node else ""
                    ),
                    author=Author(
                        nickname=nickname,
                        user_id=user_id,
                        ip=ip,
                        is_fixed=bool(user_id),
                    ),
                )
            )
        return posts

    def hydrate_post(self, post: Post) -> Post:
        html = self._get(
            VIEW_URL,
            params={"id": "coffee", "no": post.post_id, "page": 1},
        )
        soup = BeautifulSoup(html, "html.parser")
        body = soup.select_one(".write_div")
        if body:
            post.body = body.get_text("\n", strip=True)
        post.content_status = "hydrated"

        writer = soup.select_one(".gall_writer")
        if writer:
            post.author.nickname = writer.get("data-nick", post.author.nickname)
            post.author.user_id = writer.get("data-uid") or post.author.user_id
            post.author.ip = writer.get("data-ip") or post.author.ip
            post.author.is_fixed = bool(post.author.user_id)
        return post

    def collect(
        self,
        pages: int = 1,
        limit: Optional[int] = None,
        include_notices: bool = False,
    ) -> Iterable[Post]:
        seen = set()
        count = 0
        for page in range(1, pages + 1):
            for post in self.list_posts(page):
                if post.post_id in seen:
                    continue
                seen.add(post.post_id)
                if not include_notices and "공지" in post.category:
                    continue
                yield self.hydrate_post(post)
                count += 1
                if limit is not None and count >= limit:
                    return

    def collect_since(
        self,
        since: datetime,
        max_pages: int = 200,
        limit: Optional[int] = None,
        include_notices: bool = False,
        known_ids: Optional[set] = None,
        hydrate: bool = True,
    ) -> Iterable[Post]:
        """Collect posts on or after ``since``, stopping once a full page is older."""
        seen = set()
        known_ids = known_ids or set()
        count = 0

        for page in range(1, max_pages + 1):
            page_posts = self.list_posts(page)
            dated_regular_posts = []

            for post in page_posts:
                if "공지" in post.category:
                    if include_notices and post.post_id not in seen:
                        seen.add(post.post_id)
                        if post.post_id not in known_ids:
                            yield self.hydrate_post(post) if hydrate else post
                            count += 1
                    continue

                created_at = parse_created_at(post.created_at)
                if created_at is not None:
                    dated_regular_posts.append(created_at)
                if created_at is not None and created_at < since:
                    continue
                if post.post_id in seen:
                    continue
                seen.add(post.post_id)
                if post.post_id in known_ids:
                    continue
                yield self.hydrate_post(post) if hydrate else post
                count += 1
                if limit is not None and count >= limit:
                    return

            if dated_regular_posts and max(dated_regular_posts) < since:
                return


def parse_created_at(value: str) -> Optional[datetime]:
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y.%m.%d %H:%M"):
        try:
            return datetime.strptime(value.strip(), fmt)
        except (TypeError, ValueError):
            continue
    return None


def write_jsonl(posts: Iterable[Post], path: str) -> int:
    count = 0
    with open(path, "w", encoding="utf-8") as output:
        for post in posts:
            output.write(json.dumps(post.to_dict(), ensure_ascii=False) + "\n")
            count += 1
    return count


def read_jsonl_map(path: str) -> Dict[int, Dict]:
    if not os.path.exists(path):
        return {}
    result = {}
    with open(path, encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            item = json.loads(line)
            result[int(item["post_id"])] = item
    return result


def merge_jsonl(posts: Iterable[Post], path: str) -> Dict[str, int]:
    existing = read_jsonl_map(path)
    before = len(existing)
    for post in posts:
        existing[post.post_id] = post.to_dict()

    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    temp_path = path + ".tmp"
    with open(temp_path, "w", encoding="utf-8", newline="\n") as output:
        for item in sorted(
            existing.values(),
            key=lambda value: (value.get("created_at", ""), value["post_id"]),
            reverse=True,
        ):
            output.write(json.dumps(item, ensure_ascii=False) + "\n")
    os.replace(temp_path, path)
    return {"new": len(existing) - before, "total": len(existing)}
