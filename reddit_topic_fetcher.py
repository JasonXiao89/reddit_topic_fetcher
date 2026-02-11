import argparse
import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
import praw
from dotenv import load_dotenv


@dataclass(frozen=True)
class PostRow:
    id: str
    title: str
    subreddit: str
    author: Optional[str]
    created_utc: int
    created_iso: str
    score: int
    num_comments: int
    upvote_ratio: Optional[float]
    url: str
    permalink: str
    selftext: str


def _utc_iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def _require_env(name: str) -> str:
    val = os.getenv(name)
    if not val:
        raise SystemExit(
            f"Missing env var: {name}. Create a .env file or set it in your shell."
        )
    return val


def make_reddit() -> praw.Reddit:
    load_dotenv()
    return praw.Reddit(
        client_id=_require_env("REDDIT_CLIENT_ID"),
        client_secret=_require_env("REDDIT_CLIENT_SECRET"),
        user_agent=_require_env("REDDIT_USER_AGENT"),
        check_for_async=False,
    )


def fetch_posts(
    reddit: praw.Reddit,
    query: str,
    subreddit: Optional[str],
    sort: str,
    time_filter: str,
    limit: int,
) -> List[PostRow]:
    if subreddit:
        search = reddit.subreddit(subreddit).search(
            query=query,
            sort=sort,
            time_filter=time_filter,
            limit=limit,
        )
    else:
        # Global search (across all subreddits)
        search = reddit.subreddit("all").search(
            query=query,
            sort=sort,
            time_filter=time_filter,
            limit=limit,
        )

    rows: List[PostRow] = []
    for s in search:
        author = None
        try:
            author = s.author.name if s.author else None
        except Exception:
            author = None

        rows.append(
            PostRow(
                id=str(s.id),
                title=str(s.title or ""),
                subreddit=str(s.subreddit.display_name),
                author=author,
                created_utc=int(s.created_utc),
                created_iso=_utc_iso(float(s.created_utc)),
                score=int(getattr(s, "score", 0) or 0),
                num_comments=int(getattr(s, "num_comments", 0) or 0),
                upvote_ratio=getattr(s, "upvote_ratio", None),
                url=str(getattr(s, "url", "") or ""),
                permalink=f"https://www.reddit.com{getattr(s, 'permalink', '')}",
                selftext=str(getattr(s, "selftext", "") or ""),
            )
        )
    return rows


def write_output(rows: List[PostRow], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    suffix = out_path.suffix.lower()

    if suffix == ".json":
        payload: List[Dict[str, Any]] = [asdict(r) for r in rows]
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return

    if suffix == ".csv":
        df = pd.DataFrame([asdict(r) for r in rows])
        df.to_csv(out_path, index=False, encoding="utf-8-sig")
        return

    raise SystemExit("Unsupported --out format. Use .json or .csv")


def _query_slug(query: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", query.lower()).strip("_")
    return slug[:80] or "query"


def resolve_out_path(query: str, out_arg: Optional[str]) -> Path:
    if out_arg:
        return Path(out_arg)
    return Path("output") / _query_slug(query) / "posts.json"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Fetch Reddit posts by topic keyword(s) via official API (PRAW)."
    )
    p.add_argument("--query", required=True, help='Search query, e.g. "machine learning"')
    p.add_argument(
        "--subreddit",
        default=None,
        help='Optional subreddit (without r/), e.g. "science". Default: all',
    )
    p.add_argument(
        "--sort",
        default="relevance",
        choices=["relevance", "hot", "top", "new", "comments"],
        help="Search sort method.",
    )
    p.add_argument(
        "--time",
        default="all",
        choices=["all", "day", "hour", "month", "week", "year"],
        help="Time filter (Reddit search).",
    )
    p.add_argument("--limit", type=int, default=50, help="Max number of posts to fetch.")
    p.add_argument(
        "--out",
        default=None,
        help="Optional output path (.json or .csv). Default: output/<query>/posts.json",
    )
    return p.parse_args()


def main() -> None:
    args = parse_args()
    reddit = make_reddit()
    rows = fetch_posts(
        reddit=reddit,
        query=args.query,
        subreddit=args.subreddit,
        sort=args.sort,
        time_filter=args.time,
        limit=args.limit,
    )
    out_path = resolve_out_path(query=args.query, out_arg=args.out)
    write_output(rows, out_path)
    print(f"Saved {len(rows)} posts to {out_path}")


if __name__ == "__main__":
    main()


