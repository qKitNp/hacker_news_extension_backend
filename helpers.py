from story_summarize import summarize_with_gemini
from story_summarize import summarize_with_llms, summarize
from database import engine, Base
from story_model import Story
import requests
from bs4 import BeautifulSoup


def get_top_stories(limit: int =100):
    response = requests.get("https://hacker-news.firebaseio.com/v0/topstories.json?print=pretty")
    return response.json()[:limit]


def get_story(story_id: int)-> Story:
    response = requests.get(f"https://hacker-news.firebaseio.com/v0/item/{story_id}.json?print=pretty")
    return Story(**response.json())


def scrape_story_from_url(url: str)-> str:
    print(f"Scraping story from URL")
    response = requests.get(url, timeout=120)
    soup = BeautifulSoup(response.text, 'html.parser')
    return soup.get_text()

def summarize_story(story: Story)-> str:
    if story.url:
        try:
            print(f"Summarizing story with URL: {story.url}")
            content = scrape_story_from_url(story.url)
            story.summary = summarize_with_gemini(content)
        except Exception as e:
            print(f"Error summarizing URL: {e}")
            if story.text:
                 story.summary = summarize_with_gemini(story.text)
    elif story.text:
        story.summary = summarize_with_llms(story.text)
    return story.summary


if __name__ == "__main__":
    # Test with a URL
    story_with_url = Story(
        id=1,
        title="Test Story",
        url="https://blog.brocas.org/2025/12/01/ACME-a-brief-history-of-one-of-the-protocols-which-has-changed-the-Internet-Security/",
        by="tester",
        time=1234567890,
        type="story"
    )
    print("Summarizing story with URL...")
    print(summarize_story(story_with_url))

    