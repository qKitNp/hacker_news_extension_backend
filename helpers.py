from story_summarize import summarize_with_gemini
from story_summarize import summarize_with_llms
from story_model import Story
import requests
from bs4 import BeautifulSoup

HN_TOP_URL = "https://hacker-news.firebaseio.com/v0/topstories.json"
HN_ITEM_URL = "https://hacker-news.firebaseio.com/v0/item/{story_id}.json"
SCRAPE_TIMEOUT_SECONDS = 15
# Cap scraped text so LLM calls stay fast and within context limits
MAX_CONTENT_CHARS = 24_000
REQUEST_HEADERS = {
    "User-Agent": "HackerSpaceBot/1.0 (+https://hn.tinkerers.space; news summarizer)"
}


def get_top_stories(limit: int = 100):
    response = requests.get(HN_TOP_URL, timeout=30, headers=REQUEST_HEADERS)
    response.raise_for_status()
    return response.json()[:limit]


def get_story(story_id: int) -> Story:
    response = requests.get(
        HN_ITEM_URL.format(story_id=story_id),
        timeout=30,
        headers=REQUEST_HEADERS,
    )
    response.raise_for_status()
    return Story(**response.json())


def scrape_story_from_url(url: str) -> str:
    print(f"Scraping story from URL: {url}")
    response = requests.get(
        url,
        timeout=SCRAPE_TIMEOUT_SECONDS,
        headers=REQUEST_HEADERS,
        allow_redirects=True,
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "header"]):
        tag.decompose()

    text = " ".join(soup.get_text(separator=" ", strip=True).split())
    if len(text) > MAX_CONTENT_CHARS:
        text = text[:MAX_CONTENT_CHARS]
    return text


def summarize_story(story: Story) -> str:
    """Populate story.summary. Returns summary text or None on failure."""
    try:
        if story.url:
            try:
                print(f"Summarizing story with URL: {story.url}")
                content = scrape_story_from_url(story.url)
                if content and len(content.strip()) > 100:
                    story.summary = summarize_with_gemini(content)
                    return story.summary
                print("Scraped content too short; falling back to story text if any")
            except Exception as e:
                print(f"Error summarizing URL: {e}")

            if story.text:
                story.summary = summarize_with_gemini(story.text)
                return story.summary

        elif story.text:
            story.summary = summarize_with_llms(story.text)
            return story.summary

    except Exception as e:
        print(f"Summarization failed for story {story.id}: {e}")
        story.summary = None

    return story.summary


if __name__ == "__main__":
    # Test with a URL
    story_with_url = Story(
        id=1,
        title="Test Story",
        url="https://blog.brocas.org/2025/12/01/ACME-a-brief-history-of-one-of-the-protocols-which-has-changed-the-Internet-Security/",
        by="tester",
        time=1234567890,
        type="story",
    )
    print("Summarizing story with URL...")
    print(summarize_story(story_with_url))
