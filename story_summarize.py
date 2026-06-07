import os
import time
import re
from huggingface_hub import InferenceClient
from dotenv import load_dotenv
from openai import OpenAI
from rate_limiter import gemini_limiter

load_dotenv()

def summarize(text: str)-> str:
    # Adding a sleep to respect API rate limits
    time.sleep(2)
    client = InferenceClient(
        provider="hf-inference",
        api_key=os.environ["HF_TOKEN"],
    )

    result = client.summarization(
        text,
        model="Falconsai/text_summarization",
    )
    return result.summary_text





def summarize_with_llms(text: str)-> str:
    # Adding a sleep to respect API rate limits
    time.sleep(2)
    client = OpenAI(
    base_url="https://router.huggingface.co/v1",
    api_key=os.environ["HF_TOKEN"],
)

    response = client.responses.create(
    model="openai/gpt-oss-20b",
    instructions="You will get an HTML page which contains the text of a hacker news item read it and write a 70 words or less version of it.",
    input=text,
    reasoning={
        "effort": "low",
    },
)
    for item in response.output:
        if item.type == "message":
            for content_item in item.content:
                if content_item.type == "output_text":
                    return content_item.text
    return None


def summarize_with_gemini(text: str)-> str:
    # Rate-limit to max 12 RPM (Gemini free tier allows 15)
    gemini_limiter.acquire()
    client = OpenAI(
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        api_key=os.environ["GEMINI_API_KEY"],
    )

    response = client.chat.completions.create(
        model="gemma-4-31b-it",
        messages=[
            {"role": "system", "content": "You will get an HTML page which contains the text of a hacker news item read it and write a 70 words or less version of it."},
            {
                "role": "user",
                "content": text
            }
        ]
    )
    content = response.choices[0].message.content
    # Strip <thought>...</thought> reasoning blocks
    content = re.sub(r'<thought>.*?</thought>', '', content, flags=re.DOTALL).strip()
    return content
        
