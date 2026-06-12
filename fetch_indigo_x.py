#!/usr/bin/env python3
"""Fetch recent posts from IndiGo's X profile.

Live fetch priority (no login):
  1. Nitter RSS — https://nitter.net/IndiGo6E/rss (real latest timeline)
  2. X_BEARER_TOKEN — official API v2
  3. X_AUTH_TOKEN + X_CT0 — browser session cookies
  4. guest GraphQL — pinned/highlight posts only
  5. demo sample JSON — offline fallback
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from typing import Any, Optional
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass

SCREEN_NAME = "IndiGo6E"
DEFAULT_NITTER_BASE = os.getenv("NITTER_BASE_URL", "https://nitter.net").rstrip("/")
PROFILE_URL = f"https://x.com/{SCREEN_NAME}"
API_BASE = "https://api.x.com"
GUEST_ACTIVATE_URL = f"{API_BASE}/1.1/guest/activate.json"
USER_BY_SCREEN_NAME = "https://x.com/i/api/graphql/NimuplG1OB7Fd2btCLdBOw/UserByScreenName"
USER_TWEETS = "https://x.com/i/api/graphql/QWF3SzpHmykQHsQMixG0cg/UserTweets"
SYNDICATION_URL = f"https://syndication.twitter.com/srv/timeline-profile/screen-name/{SCREEN_NAME}"
PUBLIC_BEARER = (
    "AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs%3D"
    "1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA"
)
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)

USER_FEATURES = {
    "hidden_profile_likes_enabled": True,
    "hidden_profile_subscriptions_enabled": True,
    "responsive_web_graphql_exclude_directive_enabled": True,
    "verified_phone_label_enabled": False,
    "subscriptions_verification_info_is_identity_verified_enabled": True,
    "subscriptions_verification_info_verified_since_enabled": True,
    "highlights_tweets_tab_ui_enabled": True,
    "responsive_web_twitter_article_notes_tab_enabled": False,
    "creator_subscriptions_tweet_preview_api_enabled": True,
    "responsive_web_graphql_skip_user_profile_image_extensions_enabled": False,
    "responsive_web_graphql_timeline_navigation_enabled": True,
}

TWEET_FEATURES = {
    "rweb_video_timestamps_enabled": True,
    "responsive_web_graphql_exclude_directive_enabled": True,
    "verified_phone_label_enabled": False,
    "creator_subscriptions_tweet_preview_api_enabled": True,
    "responsive_web_graphql_timeline_navigation_enabled": True,
    "responsive_web_graphql_skip_user_profile_image_extensions_enabled": False,
    "tweetypie_unmention_optimization_enabled": True,
    "responsive_web_edit_tweet_api_enabled": True,
    "graphql_is_translatable_rweb_tweet_is_translatable_enabled": True,
    "view_counts_everywhere_api_enabled": True,
    "longform_notetweets_consumption_enabled": True,
    "responsive_web_twitter_article_tweet_consumption_enabled": True,
    "tweet_awards_web_tipping_enabled": False,
    "freedom_of_speech_not_reach_fetch_enabled": True,
    "standardized_nudges_misinfo": True,
    "tweet_with_visibility_results_prefer_gql_limited_actions_policy_enabled": True,
    "longform_notetweets_rich_text_read_enabled": True,
    "longform_notetweets_inline_media_enabled": True,
    "responsive_web_enhance_cards_enabled": False,
}


def parse_twitter_date(value: str) -> datetime:
    return datetime.strptime(value, "%a %b %d %H:%M:%S %z %Y")


def clean_text(text: str) -> str:
    text = unescape(text or "")
    text = re.sub(r"https://t\.co/\S+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_post(
    *,
    tweet_id: str,
    posted_at: str,
    text: str,
    screen_name: str = SCREEN_NAME,
    likes: int = 0,
    retweets: int = 0,
    replies: int = 0,
    is_reply: bool = False,
) -> dict[str, Any]:
    return {
        "id": str(tweet_id),
        "url": f"https://x.com/{screen_name}/status/{tweet_id}",
        "posted_at": posted_at,
        "text": clean_text(text),
        "likes": likes,
        "retweets": retweets,
        "replies": replies,
        "is_reply": is_reply,
    }


def http_request(
    url: str,
    *,
    method: str = "GET",
    data: bytes | None = None,
    headers: Optional[dict[str, str]] = None,
    timeout: int = 30,
) -> bytes:
    request = Request(url, data=data, headers=headers or {}, method=method)
    with urlopen(request, timeout=timeout) as response:
        return response.read()


def http_json(url: str, *, method: str = "GET", data: bytes | None = None, headers: Optional[dict[str, str]] = None) -> Any:
    raw = http_request(url, method=method, data=data, headers=headers)
    return json.loads(raw.decode("utf-8"))


def build_session_headers() -> Optional[dict[str, str]]:
    auth_token = os.getenv("X_AUTH_TOKEN", "").strip()
    ct0 = os.getenv("X_CT0", "").strip()
    if not auth_token or not ct0:
        return None
    return {
        "Authorization": f"Bearer {PUBLIC_BEARER}",
        "User-Agent": USER_AGENT,
        "X-Twitter-Active-User": "yes",
        "X-Twitter-Auth-Type": "OAuth2Session",
        "X-Twitter-Client-Language": "en",
        "X-Csrf-Token": ct0,
        "Cookie": f"auth_token={auth_token}; ct0={ct0}",
        "Referer": PROFILE_URL,
    }


def build_guest_headers(guest_token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {PUBLIC_BEARER}",
        "User-Agent": USER_AGENT,
        "X-Twitter-Active-User": "yes",
        "X-Guest-Token": guest_token,
        "Referer": PROFILE_URL,
    }


def activate_guest_token() -> str:
    headers = {"Authorization": f"Bearer {PUBLIC_BEARER}", "User-Agent": USER_AGENT, "Content-Type": "application/json"}
    payload = http_json(GUEST_ACTIVATE_URL, method="POST", data=b"", headers=headers)
    token = payload.get("guest_token")
    if not token:
        raise RuntimeError("Failed to obtain X guest token")
    return str(token)


def gql_get(
    endpoint: str,
    variables: dict[str, Any],
    features: dict[str, Any],
    headers: dict[str, str],
) -> dict[str, Any]:
    params = urlencode(
        {
            "variables": json.dumps(variables, separators=(",", ":")),
            "features": json.dumps(features, separators=(",", ":")),
        }
    )
    extra = ""
    if endpoint.endswith("UserByScreenName"):
        extra = "&" + urlencode({"fieldToggles": json.dumps({"withAuxiliaryUserLabels": False})})
    return http_json(f"{endpoint}?{params}{extra}", headers=headers)


def walk_tweets(node: Any, seen: set[str], posts: list[dict[str, Any]]) -> None:
    if isinstance(node, dict):
        legacy = node.get("legacy")
        rest_id = node.get("rest_id")
        if legacy and rest_id and str(rest_id).isdigit() and str(rest_id) not in seen:
            seen.add(str(rest_id))
            created_at = legacy.get("created_at", "")
            try:
                posted_at = parse_twitter_date(created_at).astimezone(timezone.utc).isoformat()
            except ValueError:
                posted_at = created_at
            posts.append(
                normalize_post(
                    tweet_id=str(rest_id),
                    posted_at=posted_at,
                    text=legacy.get("full_text", ""),
                    likes=legacy.get("favorite_count", 0),
                    retweets=legacy.get("retweet_count", 0),
                    replies=legacy.get("reply_count", 0),
                    is_reply=bool(legacy.get("in_reply_to_status_id_str")),
                )
            )
        for value in node.values():
            walk_tweets(value, seen, posts)
    elif isinstance(node, list):
        for item in node:
            walk_tweets(item, seen, posts)


def _tweet_sort_key(post: dict[str, Any]) -> int:
    tweet_id = str(post.get("id", ""))
    if not tweet_id.isdigit():
        return 0
    return int(tweet_id)


def select_latest(posts: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    numeric = [post for post in posts if str(post.get("id", "")).isdigit()]
    top_level = [post for post in numeric if not post["is_reply"]]
    pool = top_level or numeric
    pool.sort(key=_tweet_sort_key, reverse=True)
    return pool[:limit]


def strip_html_tags(html: str) -> str:
    text = re.sub(r"(?is)<br\s*/?>", "\n", html or "")
    text = re.sub(r"(?is)<[^>]+>", " ", text)
    return clean_text(unescape(text))


def parse_rss_date(value: str) -> str:
    try:
        return parsedate_to_datetime(value).astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError, IndexError):
        return value


def fetch_via_nitter(limit: int, screen_name: str = SCREEN_NAME) -> dict[str, Any]:
    """Scrape latest posts via Nitter RSS (no X login required)."""
    rss_url = f"{DEFAULT_NITTER_BASE}/{screen_name}/rss"
    profile_url = f"{DEFAULT_NITTER_BASE}/{screen_name}"
    headers = {"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/xml, text/xml"}

    raw = http_request(rss_url, headers=headers)
    root = ET.fromstring(raw.decode("utf-8"))

    channel = root.find("channel")
    if channel is None:
        raise RuntimeError("Invalid Nitter RSS feed")

    channel_title = (channel.findtext("title") or screen_name).strip()
    account_name = channel_title.split("/")[0].strip() if "/" in channel_title else channel_title

    posts: list[dict[str, Any]] = []
    for item in channel.findall("item"):
        guid = (item.findtext("guid") or "").strip()
        link = (item.findtext("link") or "").strip()
        tweet_id = guid
        if not tweet_id.isdigit():
            match = re.search(r"/status/(\d+)", link)
            tweet_id = match.group(1) if match else guid or f"nitter-{len(posts)}"

        title = item.findtext("title") or ""
        description = item.findtext("description") or ""
        text = strip_html_tags(description) if description else clean_text(title)
        posted_at = parse_rss_date(item.findtext("pubDate") or "")

        x_url = f"https://x.com/{screen_name}/status/{tweet_id}" if tweet_id.isdigit() else f"https://x.com/{screen_name}"
        posts.append(
            normalize_post(
                tweet_id=tweet_id,
                posted_at=posted_at,
                text=text,
                screen_name=screen_name,
                is_reply=False,
            )
        )
        posts[-1]["url"] = x_url
        posts[-1]["nitter_url"] = link or f"{profile_url}/status/{tweet_id}"

    posts.sort(key=lambda item: item.get("posted_at", ""), reverse=True)
    selected = posts[:limit]

    return {
        "source": profile_url,
        "x_profile": f"https://x.com/{screen_name}",
        "fetch_method": "nitter_rss",
        "nitter_base": DEFAULT_NITTER_BASE,
        "account": {
            "screen_name": screen_name,
            "name": account_name,
            "user_id": None,
        },
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "count": len(selected),
        "posts": selected,
    }


def resolve_nitter_user(query: str) -> str:
    """Resolve a search query to @screen_name via Nitter user search HTML."""
    search_url = f"{DEFAULT_NITTER_BASE}/search?f=users&q={quote(query)}"
    html = http_request(search_url, headers={"User-Agent": USER_AGENT}).decode("utf-8", errors="replace")
    match = re.search(r'timeline-item[^>]*>.*?href="/([A-Za-z0-9_]+)"', html, re.DOTALL)
    if not match:
        match = re.search(r'class="username"[^>]*>@?([A-Za-z0-9_]+)', html)
    if not match:
        raise RuntimeError(f"Nitter user search found no results for: {query}")
    return match.group(1)


def account_meta(user_id: str, legacy: dict[str, Any]) -> dict[str, Any]:
    return {
        "screen_name": legacy.get("screen_name", SCREEN_NAME),
        "name": legacy.get("name", "IndiGo"),
        "followers": legacy.get("followers_count"),
        "user_id": user_id,
    }


def fetch_via_official_api(limit: int) -> dict[str, Any]:
    bearer = os.getenv("X_BEARER_TOKEN", "").strip()
    if not bearer:
        raise RuntimeError("X_BEARER_TOKEN not set")

    headers = {"Authorization": f"Bearer {bearer}", "User-Agent": USER_AGENT}
    user_payload = http_json(f"{API_BASE}/2/users/by/username/{SCREEN_NAME}", headers=headers)
    user = user_payload.get("data") or {}
    user_id = user.get("id")
    if not user_id:
        raise RuntimeError(f"Official API: could not resolve @{SCREEN_NAME}")

    params = urlencode(
        {
            "max_results": str(min(max(limit, 5), 100)),
            "tweet.fields": "created_at,public_metrics,text,author_id,in_reply_to_user_id",
            "exclude": "retweets,replies",
        }
    )
    tweets_payload = http_json(f"{API_BASE}/2/users/{user_id}/tweets?{params}", headers=headers)
    posts: list[dict[str, Any]] = []
    for tweet in tweets_payload.get("data") or []:
        metrics = tweet.get("public_metrics") or {}
        posts.append(
            normalize_post(
                tweet_id=str(tweet["id"]),
                posted_at=tweet.get("created_at", ""),
                text=tweet.get("text", ""),
                likes=metrics.get("like_count", 0),
                retweets=metrics.get("retweet_count", 0),
                replies=metrics.get("reply_count", 0),
                is_reply=bool(tweet.get("in_reply_to_user_id")),
            )
        )

    return {
        "source": PROFILE_URL,
        "fetch_method": "official_api_v2",
        "account": {
            "screen_name": user.get("username", SCREEN_NAME),
            "name": user.get("name", "IndiGo"),
            "followers": user.get("public_metrics", {}).get("followers_count"),
            "user_id": user_id,
        },
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "count": len(posts[:limit]),
        "posts": posts[:limit],
    }


def fetch_via_session_graphql(limit: int) -> dict[str, Any]:
    headers = build_session_headers()
    if not headers:
        raise RuntimeError("X_AUTH_TOKEN and X_CT0 not set")

    user_response = gql_get(
        USER_BY_SCREEN_NAME,
        {"screen_name": SCREEN_NAME, "withSafetyModeUserFields": False},
        USER_FEATURES,
        headers,
    )
    user = user_response.get("data", {}).get("user", {}).get("result", {})
    user_id = user.get("rest_id")
    legacy = user.get("legacy", {})
    if not user_id:
        raise RuntimeError("Session GraphQL: could not resolve profile")

    tweets_response = gql_get(
        USER_TWEETS,
        {
            "userId": user_id,
            "count": max(limit * 3, 40),
            "includePromotedContent": True,
            "withQuickPromoteEligibilityTweetFields": True,
            "withVoice": True,
            "withV2Timeline": True,
        },
        TWEET_FEATURES,
        headers,
    )

    seen: set[str] = set()
    posts: list[dict[str, Any]] = []
    walk_tweets(tweets_response, seen, posts)
    selected = select_latest(posts, limit)

    return {
        "source": PROFILE_URL,
        "fetch_method": "session_cookies",
        "account": account_meta(str(user_id), legacy),
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "count": len(selected),
        "posts": selected,
    }


def fetch_via_guest_graphql(limit: int) -> dict[str, Any]:
    guest_token = activate_guest_token()
    headers = build_guest_headers(guest_token)

    user_response = gql_get(
        USER_BY_SCREEN_NAME,
        {"screen_name": SCREEN_NAME, "withSafetyModeUserFields": False},
        USER_FEATURES,
        headers,
    )
    user = user_response.get("data", {}).get("user", {}).get("result", {})
    user_id = user.get("rest_id")
    legacy = user.get("legacy", {})
    if not user_id:
        raise RuntimeError("Guest GraphQL: could not resolve profile")

    tweets_response = gql_get(
        USER_TWEETS,
        {
            "userId": user_id,
            "count": max(limit * 3, 40),
            "includePromotedContent": True,
            "withQuickPromoteEligibilityTweetFields": True,
            "withVoice": True,
            "withV2Timeline": True,
        },
        TWEET_FEATURES,
        headers,
    )

    seen: set[str] = set()
    posts: list[dict[str, Any]] = []
    walk_tweets(tweets_response, seen, posts)
    selected = select_latest(posts, limit)

    return {
        "source": PROFILE_URL,
        "fetch_method": "guest_graphql",
        "note": "Guest API may return pinned/highlight posts, not the true latest timeline.",
        "account": account_meta(str(user_id), legacy),
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "count": len(selected),
        "posts": selected,
    }


DEMO_DATA_PATH = Path(__file__).resolve().parent / "data" / "indigo_x_demo_posts.json"


def fetch_demo_posts(limit: int = 10) -> dict[str, Any]:
    with open(DEMO_DATA_PATH, encoding="utf-8") as handle:
        payload = json.load(handle)
    posts = payload.get("posts") or []
    posts.sort(key=lambda item: item.get("posted_at", ""), reverse=True)
    selected = posts[:limit]
    return {
        "source": payload.get("source", PROFILE_URL),
        "fetch_method": "demo",
        "note": payload.get("note", "Demo sample data for presentations."),
        "account": payload.get("account", {}),
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "count": len(selected),
        "posts": selected,
    }


def fetch_indigo_posts(
    limit: int = 10,
    *,
    demo: bool = False,
    screen_name: str = SCREEN_NAME,
) -> dict[str, Any]:
    if demo:
        return fetch_demo_posts(limit)

    errors: list[str] = []

    try:
        return fetch_via_nitter(limit, screen_name=screen_name)
    except Exception as exc:
        errors.append(f"nitter: {exc}")

    if os.getenv("X_BEARER_TOKEN", "").strip():
        try:
            return fetch_via_official_api(limit)
        except Exception as exc:
            errors.append(f"official_api: {exc}")

    if build_session_headers():
        try:
            return fetch_via_session_graphql(limit)
        except Exception as exc:
            errors.append(f"session_cookies: {exc}")

    try:
        result = fetch_via_guest_graphql(limit)
        if errors:
            result["auth_warnings"] = errors
        return result
    except Exception as exc:
        errors.append(f"guest_graphql: {exc}")

    # Demo fallback — no API keys, no login, good for presentations.
    result = fetch_demo_posts(limit)
    result["live_fetch_failed"] = errors
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=f"Fetch recent posts from @{SCREEN_NAME} on X")
    parser.add_argument("--limit", type=int, default=10, help="Number of posts (default: 10)")
    parser.add_argument("-o", "--output", default="indigo_x_posts.json", help="Output JSON file")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Offline demo JSON only (no network)",
    )
    parser.add_argument(
        "--screen-name",
        default=SCREEN_NAME,
        help=f"X handle without @ (default: {SCREEN_NAME})",
    )
    parser.add_argument(
        "--search",
        help="Resolve user via Nitter search (e.g. IndiGo) instead of --screen-name",
    )
    args = parser.parse_args()

    screen_name = args.screen_name
    if args.search:
        print(f"Searching Nitter for user: {args.search!r} ...", file=sys.stderr)
        screen_name = resolve_nitter_user(args.search)

    try:
        if args.demo:
            print(f"Loading demo posts for @{screen_name} ...", file=sys.stderr)
            result = fetch_demo_posts(limit=args.limit)
        else:
            print(f"Fetching via Nitter ({DEFAULT_NITTER_BASE}) for @{screen_name} ...", file=sys.stderr)
            result = fetch_indigo_posts(limit=args.limit, demo=False, screen_name=screen_name)
        print(f"Method: {result.get('fetch_method', 'unknown')}", file=sys.stderr)
        if result.get("note"):
            print(f"Note: {result['note']}", file=sys.stderr)
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:500]
        print(f"HTTP {exc.code}: {body}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        print(
            "\nTips:\n"
            f"  Nitter RSS: {DEFAULT_NITTER_BASE}/{screen_name}/rss\n"
            "  Offline: python3 fetch_indigo_x.py --demo\n",
            file=sys.stderr,
        )
        return 1

    with open(args.output, "w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    print(f"Saved {result['count']} posts to {args.output}", file=sys.stderr)
    for index, post in enumerate(result["posts"], start=1):
        print(f"\n{index}. {post['posted_at']}", file=sys.stderr)
        print(post["text"][:220], file=sys.stderr)

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
