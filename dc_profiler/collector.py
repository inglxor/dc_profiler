import json
import re
import time
from typing import Iterable, List, Optional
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
        response.encoding = response.apparent_encoding or "utf-8"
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


def write_jsonl(posts: Iterable[Post], path: str) -> int:
    count = 0
    with open(path, "w", encoding="utf-8") as output:
        for post in posts:
            output.write(json.dumps(post.to_dict(), ensure_ascii=False) + "\n")
            count += 1
    return count
