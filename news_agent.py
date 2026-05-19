import os
import time
import calendar
import requests
import feedparser

from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

NOTION_TOKEN = os.getenv("NOTION_TOKEN")
DATABASE_ID = os.getenv("NOTION_DATABASE_ID")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

SEARCH_KEYWORD = "공공데이터 활용"
CATEGORY_NAME = "AI 공공데이터"
MAX_NEWS_COUNT = 10


def summarize_news_with_ai(title, link):
    prompt = f"""
당신은 체육 교육 및 데이터 분석 전문가입니다.
다음 기사 제목과 링크를 바탕으로, 이 기사가 '청소년 체력 평가(PAPS) 고도화' 또는 '공공데이터 활용 공모전' 기획에
어떤 아이디어를 줄 수 있는지 3줄로 핵심만 요약해 주세요.

기사 제목: {title}
기사 링크: {link}

반드시 1., 2., 3. 형태로 짧고 명확하게 출력하세요.
"""

    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_API_KEY,
    }

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt}
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.4,
            "maxOutputTokens": 500,
        },
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=60)

        if response.status_code != 200:
            print(f"AI 요약 오류: {response.status_code}")
            print(response.text)
            return None

        result = response.json()
        return result["candidates"][0]["content"]["parts"][0]["text"].strip()

    except Exception as e:
        print(f"AI 요약 오류: {e}")
        return None


def fallback_summary(title):
    return (
        "1. Gemini 요약이 실패했지만, 최근 24시간 내 관련 기사로 수집되었습니다.\n"
        "2. 기사 제목과 원문 링크를 기준으로 공공데이터 활용 아이디어 검토가 필요합니다.\n"
        "3. PAPS 고도화, 데이터 품질, 공모전 기획 관점에서 후속 확인이 필요합니다."
    )


def add_news_to_notion(title, category, summary, link):
    url = "https://api.notion.com/v1/pages"

    headers = {
        "Authorization": f"Bearer {NOTION_TOKEN}",
        "Content-Type": "application/json",
        "Notion-Version": "2022-06-28",
    }

    data = {
        "parent": {"database_id": DATABASE_ID},
        "properties": {
            "이름": {
                "title": [{"text": {"content": title[:1900]}}]
            },
            "분야": {
                "select": {"name": category}
            },
            "요약": {
                "rich_text": [{"text": {"content": summary[:1900]}}]
            },
            "링크": {
                "url": link
            },
        },
    }

    response = requests.post(url, headers=headers, json=data, timeout=60)

    if response.status_code in (200, 201):
        print(f"Notion 기록 완료: {title[:40]}")
        return True

    print(f"Notion 오류 발생: {response.status_code}")
    print(response.text)
    raise Exception("Notion 기록 실패")


def get_recent_news(keyword, hours=24):
    rss_url = (
        "https://news.google.com/rss/search"
        f"?q={quote_plus(keyword)}"
        "&hl=ko&gl=KR&ceid=KR:ko"
    )

    feed = feedparser.parse(rss_url)
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=hours)

    news_list = []

    for entry in feed.entries:
        if not hasattr(entry, "published_parsed") or entry.published_parsed is None:
            continue

        published_at = datetime.fromtimestamp(
            calendar.timegm(entry.published_parsed),
            tz=timezone.utc,
        )

        if published_at >= cutoff:
            news_list.append({
                "title": entry.title,
                "link": entry.link,
                "published_at": published_at,
            })

    return news_list


def main():
    if not NOTION_TOKEN:
        raise Exception("NOTION_TOKEN secret이 없습니다.")
    if not DATABASE_ID:
        raise Exception("NOTION_DATABASE_ID secret이 없습니다.")
    if not GEMINI_API_KEY:
        raise Exception("GEMINI_API_KEY secret이 없습니다.")

    print("최근 24시간 뉴스 수집 시작")

    news_list = get_recent_news(SEARCH_KEYWORD, hours=24)
    print(f"수집된 뉴스 수: {len(news_list)}")

    for news in news_list[:MAX_NEWS_COUNT]:
        title = news["title"]
        link = news["link"]

        print(f"AI 요약 중: {title}")
        summary = summarize_news_with_ai(title, link)

        if not summary:
            print("AI 요약 실패. 대체 요약으로 Notion에 기록합니다.")
            summary = fallback_summary(title)

        print(summary)

        add_news_to_notion(
            title=title,
            category=CATEGORY_NAME,
            summary=summary,
            link=link,
        )

        time.sleep(2)

    print("작업 완료")


if __name__ == "__main__":
    main()
